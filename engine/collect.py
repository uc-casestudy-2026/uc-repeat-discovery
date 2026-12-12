"""Collect public conversations about booking home services in India.

Official or public endpoints only, no logins, no Urban Company app or logged-in pages.
Each record: {id, source, sub_source, date, text, url, thread_id, rating, kind}
Run:  python -m engine.collect all
"""
import hashlib, json, sys, time, re
from datetime import datetime, timezone
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "uc-repeat-research/0.1 (product case study; contact via GitHub)"}

PLAY_ID = "com.urbanclap.urbanclap"
IOS_ID = "1032480595"


def rid(*parts):
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:16]


def save(name, rows):
    seen, out = set(), []
    for r in rows:
        key = re.sub(r"\W+", "", (r.get("text") or "").lower())[:300]
        if len(key) < 20 or key in seen:
            continue
        seen.add(key)
        out.append(r)
    p = RAW / f"{name}.jsonl"
    with p.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{name}: {len(rows)} collected, {len(out)} after de-duplication -> {p.name}")
    return out


def _iso(ts):
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


# ---------------- Reddit (public JSON endpoints, ~1 request / 2 s) ----------------
REDDIT_SUBS = ["bangalore", "india", "mumbai", "delhi", "pune", "hyderabad", "chennai",
               "gurgaon", "noida", "kolkata", "indianhomeowners", "personalfinanceindia",
               "indiasocial", "AskIndia", "bengaluru", "TwoXIndia", "IndianWomen", "ahmedabad"]
REDDIT_QUERIES = ["urban company", "urbanclap", "urban company plumber", "urban company cleaning",
                  "urban company AC service", "urban company electrician", "urban company salon",
                  "local plumber recommendation", "electrician recommendation", "deep cleaning service",
                  "AC service recommendation", "maid or urban company", "snabbit", "pronto cleaning"]


def _get(url, params=None, tries=3):
    for i in range(tries):
        r = requests.get(url, params=params, headers=UA, timeout=30)
        if r.status_code == 429:
            time.sleep(10 * (i + 1)); continue
        r.raise_for_status()
        return r.json()
    return None


def collect_reddit(max_threads_per_query=25, comments=True):
    rows, threads = [], {}
    for sub in REDDIT_SUBS:
        for q in REDDIT_QUERIES:
            try:
                d = _get(f"https://www.reddit.com/r/{sub}/search.json",
                         {"q": q, "restrict_sr": 1, "limit": max_threads_per_query, "sort": "relevance", "t": "all"})
            except Exception as e:
                print("reddit search fail", sub, q, e); time.sleep(3); continue
            time.sleep(2)
            for c in (d or {}).get("data", {}).get("children", []):
                p = c["data"]
                threads[p["id"]] = (sub, p)
    print(f"reddit: {len(threads)} threads found")
    for tid, (sub, p) in threads.items():
        text = (p.get("title", "") + "\n" + (p.get("selftext") or "")).strip()
        rows.append(dict(id=rid("reddit", tid), source="reddit", sub_source=f"r/{sub}", date=_iso(p["created_utc"]),
                         text=text, url="https://www.reddit.com" + p["permalink"], thread_id=tid, rating=None, kind="post"))
        if not comments or p.get("num_comments", 0) == 0:
            continue
        try:
            d = _get(f"https://www.reddit.com{p['permalink']}.json", {"limit": 200, "depth": 3})
        except Exception as e:
            print("comments fail", tid, e); continue
        time.sleep(2)
        stack = list(d[1]["data"]["children"]) if d else []
        while stack:
            c = stack.pop()
            if c.get("kind") != "t1":
                continue
            cd = c["data"]
            body = cd.get("body") or ""
            if body not in ("[deleted]", "[removed]"):
                rows.append(dict(id=rid("reddit", cd["id"]), source="reddit", sub_source=f"r/{sub}",
                                 date=_iso(cd["created_utc"]), text=body,
                                 url="https://www.reddit.com" + cd.get("permalink", p["permalink"]),
                                 thread_id=tid, rating=None, kind="comment"))
            rep = cd.get("replies")
            if isinstance(rep, dict):
                stack.extend(rep["data"]["children"])
    return save("reddit", rows)


# ---------------- Google Play reviews ----------------
def collect_play(n_per_sort=4000):
    from google_play_scraper import reviews, Sort
    rows = []
    for sort in (Sort.NEWEST, Sort.MOST_RELEVANT):
        token, got = None, 0
        while got < n_per_sort:
            batch, token = reviews(PLAY_ID, lang="en", country="in", sort=sort, count=200, continuation_token=token)
            if not batch:
                break
            for r in batch:
                rows.append(dict(id=rid("play", r["reviewId"]), source="play_store", sub_source=sort.name.lower(),
                                 date=r["at"].strftime("%Y-%m-%d"), text=r["content"] or "",
                                 url=f"https://play.google.com/store/apps/details?id={PLAY_ID}",
                                 thread_id=r["reviewId"], rating=r["score"], kind="review"))
            got += len(batch)
            if token is None:
                break
            time.sleep(1)
    return save("play_store", rows)


# ---------------- App Store (public RSS, 10 pages x 50) ----------------
def collect_appstore():
    rows = []
    for sort in ("mostrecent", "mosthelpful"):
        for page in range(1, 11):
            url = f"https://itunes.apple.com/in/rss/customerreviews/page={page}/id={IOS_ID}/sortby={sort}/json"
            try:
                d = _get(url)
            except Exception as e:
                print("appstore fail", page, e); break
            entries = (d or {}).get("feed", {}).get("entry", [])
            if isinstance(entries, dict):
                entries = [entries]
            if not entries:
                break
            for e in entries:
                if "im:rating" not in e:
                    continue
                text = (e.get("title", {}).get("label", "") + ". " + e.get("content", {}).get("label", "")).strip()
                rows.append(dict(id=rid("ios", e["id"]["label"]), source="app_store", sub_source=sort,
                                 date=e.get("updated", {}).get("label", "")[:10], text=text,
                                 url=f"https://apps.apple.com/in/app/id{IOS_ID}", thread_id=e["id"]["label"],
                                 rating=int(e["im:rating"]["label"]), kind="review"))
            time.sleep(1)
    return save("app_store", rows)


# ---------------- Trustpilot (public review pages, embedded JSON) ----------------
def collect_trustpilot(pages=30):
    rows = []
    for page in range(1, pages + 1):
        url = f"https://www.trustpilot.com/review/urbancompany.com?page={page}"
        r = requests.get(url, headers=UA, timeout=30)
        if r.status_code != 200:
            print("trustpilot stop", page, r.status_code); break
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', r.text, re.S)
        if not m:
            break
        data = json.loads(m.group(1))
        revs = data.get("props", {}).get("pageProps", {}).get("reviews", [])
        if not revs:
            break
        for v in revs:
            text = (v.get("title") or "") + ". " + (v.get("text") or "")
            rows.append(dict(id=rid("tp", v["id"]), source="trustpilot", sub_source="urbancompany.com",
                             date=(v.get("dates", {}).get("publishedDate") or "")[:10], text=text,
                             url=f"https://www.trustpilot.com/reviews/{v['id']}", thread_id=v["id"],
                             rating=v.get("rating"), kind="review"))
        time.sleep(2)
    return save("trustpilot", rows)


# ---------------- YouTube comments (public watch pages) ----------------
# Video IDs chosen by hand: home-service reviews, "Urban Company vs local", cleaning/AC service vlogs.
YOUTUBE_IDS_FILE = Path(__file__).resolve().parent / "youtube_videos.txt"


def collect_youtube(max_per_video=400):
    from youtube_comment_downloader import YoutubeCommentDownloader, SORT_BY_POPULAR
    ids = [l.split("#")[0].strip() for l in YOUTUBE_IDS_FILE.read_text().splitlines() if l.split("#")[0].strip()]
    dl, rows = YoutubeCommentDownloader(), []
    for vid in ids:
        try:
            for i, c in enumerate(dl.get_comments_from_url(f"https://www.youtube.com/watch?v={vid}", sort_by=SORT_BY_POPULAR)):
                if i >= max_per_video:
                    break
                rows.append(dict(id=rid("yt", c["cid"]), source="youtube", sub_source=vid,
                                 date=_iso(c["time_parsed"]) if c.get("time_parsed") else "",
                                 text=c["text"], url=f"https://www.youtube.com/watch?v={vid}&lc={c['cid']}",
                                 thread_id=vid, rating=None, kind="comment"))
        except Exception as e:
            print("youtube fail", vid, e)
    return save("youtube", rows)


# ---------------- Consumer complaint forums ----------------
def collect_complaints(pages=15):
    from bs4 import BeautifulSoup
    rows = []
    for page in range(1, pages + 1):
        url = f"https://www.consumercomplaints.in/urban-company-b207917/page/{page}" if page > 1 else \
              "https://www.consumercomplaints.in/urban-company-b207917"
        r = requests.get(url, headers=UA, timeout=30)
        if r.status_code != 200:
            print("complaints stop", page, r.status_code); break
        soup = BeautifulSoup(r.text, "html.parser")
        items = soup.select("div.complaint, td.complaint, article")
        for it in items:
            text = it.get_text(" ", strip=True)
            a = it.find("a", href=True)
            link = a["href"] if a else url
            rows.append(dict(id=rid("cc", link, text[:80]), source="consumer_complaints", sub_source="consumercomplaints.in",
                             date="", text=text, url=link if link.startswith("http") else "https://www.consumercomplaints.in" + link,
                             thread_id=link, rating=None, kind="complaint"))
        time.sleep(2)
    return save("consumer_complaints", rows)


COMPETITORS = {"com.snabbit.customer": "Snabbit", "com.company.pronto": "Pronto", "com.housy.customer": "Housy",
               "com.nobroker.homeservices": "NoBroker Home Services", "yesmadamservices.app.com.yesmadamservices": "YesMadam"}


def collect_competitors(n=3000):
    """Reviews of the apps people use instead. Kept only if they compare with Urban Company or local help."""
    from google_play_scraper import reviews, Sort
    rows = []
    for app_id, name in COMPETITORS.items():
        token, got = None, 0
        while got < n:
            batch, token = reviews(app_id, lang="en", country="in", sort=Sort.NEWEST, count=200, continuation_token=token)
            if not batch:
                break
            for r in batch:
                rows.append(dict(id=rid("comp", r["reviewId"]), source="alt_apps_play", sub_source=name,
                                 date=r["at"].strftime("%Y-%m-%d"), text=r["content"] or "",
                                 url=f"https://play.google.com/store/apps/details?id={app_id}",
                                 thread_id=r["reviewId"], rating=r["score"], kind="review"))
            got += len(batch)
            if token is None:
                break
            time.sleep(1)
    return save("alt_apps_play", rows)


SOURCES = {"competitors": collect_competitors, "reddit": collect_reddit, "play": collect_play, "appstore": collect_appstore,
           "trustpilot": collect_trustpilot, "youtube": collect_youtube, "complaints": collect_complaints}

if __name__ == "__main__":
    which = sys.argv[1:] or ["all"]
    for name, fn in SOURCES.items():
        if "all" in which or name in which:
            try:
                fn()
            except Exception as e:
                print(f"{name} FAILED: {e}")
