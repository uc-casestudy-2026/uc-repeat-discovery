"""Keyword filter + stratified sample.

Keeps records about booking home services (Urban Company or the alternatives people use).
Run:  python -m engine.filter
"""
import json, random, re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW, PROC = ROOT / "data" / "raw", ROOT / "data" / "processed"
PROC.mkdir(parents=True, exist_ok=True)

UC = re.compile(r"\b(urban\s?company|urbanclap|urban\s?clap|\buc\b app|uc professional|uc pro)\b", re.I)
SERVICE = re.compile(r"\b(plumb\w*|electrici\w*|carpent\w*|ac (service|repair|servicing)|deep clean\w*|"
                     r"bathroom clean\w*|sofa clean\w*|pest control|painter|painting|ro service|water purifier|"
                     r"salon at home|waxing|facial|massage|technician|handyman|repairman|maid|cleaning lady|"
                     r"home service\w*|fridge repair|washing machine repair|geyser)\b", re.I)
REPEAT = re.compile(r"\b(again|next time|rebook\w*|book(ed)? (it )?(again|another)|every (month|year|summer)|"
                    r"regular(ly)?|go back|went back|never (again|use|book)|stopped using|switched|local (guy|person|"
                    r"plumber|electrician|technician|vendor|shop)|our own|my own|whatsapp|society group|neighbour|"
                    r"neighbor|recommend\w*|cheaper|expensive|overpriced|warranty|same (guy|professional|person|lady))\b", re.I)
# Off-topic noise seen in early runs (UC as a stock / IPO, job seekers, partner app)
NOISE = re.compile(r"\b(ipo|share price|stock|gmp|listing gains|subscribed|partner app|job opening|"
                   r"hiring|salary|interview at urban|work at urban)\b", re.I)


def load_raw():
    rows = []
    for p in sorted(RAW.glob("*.jsonl")):
        rows += [json.loads(l) for l in p.open(encoding="utf-8")]
    return rows


def keep(r):
    t = r["text"]
    if len(t) < 40 or NOISE.search(t):
        return False
    if r["source"] in ("play_store", "app_store", "trustpilot", "consumer_complaints"):
        # every review is about UC; keep the ones that say something beyond "good app"
        return len(t) >= 80 or bool(REPEAT.search(t))
    uc, svc = bool(UC.search(t)), bool(SERVICE.search(t))
    if r["source"] == "alt_apps_play":
        # reviews of other apps: keep the ones that compare with Urban Company or with local help
        return uc or (len(t) >= 100 and REPEAT.search(t) is not None)
    return (uc and (svc or REPEAT.search(t) is not None)) or (svc and REPEAT.search(t) is not None)


def stratified_sample(rows, per_source, seed=42, max_per_thread=2):
    rnd = random.Random(seed)
    by_src = defaultdict(list)
    for r in rows:
        by_src[r["source"]].append(r)
    out = []
    for src, items in sorted(by_src.items()):
        rnd.shuffle(items)
        per_thread, picked = Counter(), []
        for r in items:
            if per_thread[r["thread_id"]] >= max_per_thread:
                continue
            per_thread[r["thread_id"]] += 1
            picked.append(r)
            if len(picked) >= per_source.get(src, 150):
                break
        out += picked
    return out


# Targeted stratum: posts that talk about the next need, locals, price, rebooking. Reported separately
# from the random stratum, because it is chosen for the topic and so cannot show how common it is.
TOPIC = re.compile(r"\b(local (guy|person|plumber|electrician|technician|vendor|shop|maid|cleaner|mechanic|salon|parlou?r)|"
                   r"outside|nearby|my own (plumber|electrician|maid)|neighbo|society|whatsapp|again|next time|regular(ly)?|"
                   r"every (month|year|time|summer)|cheaper|half (the )?price|costly|expensive|overpriced|"
                   r"same (guy|professional|person|lady|beautician)|rebook|book(ed)? again|always (use|book)|years? now|"
                   r"warranty|guarantee|reminder|due)\b", re.I)
PER_SOURCE_TOPIC = {"play_store": 120, "app_store": 70, "alt_apps_play": 80, "youtube": 0}

PER_SOURCE = {"play_store": 240, "app_store": 130, "alt_apps_play": 150, "youtube": 160}

if __name__ == "__main__":
    raw = load_raw()
    print("Raw by source:", dict(Counter(r["source"] for r in raw)))
    kept = [r for r in raw if keep(r)]
    print("Kept by filter:", dict(Counter(r["source"] for r in kept)))
    sample = stratified_sample(kept, PER_SOURCE)
    for r in sample:
        r["stratum"] = "random"
    taken = {r["id"] for r in sample}
    topical = [r for r in kept if r["id"] not in taken and len(r["text"]) >= 60 and TOPIC.search(r["text"])]
    extra = stratified_sample(topical, PER_SOURCE_TOPIC, seed=43)
    for r in extra:
        r["stratum"] = "targeted"
    sample += extra
    print("Sample for AI labelling:", dict(Counter(r["source"] for r in sample)))
    json.dump({"raw": dict(Counter(r["source"] for r in raw)), "kept": dict(Counter(r["source"] for r in kept)),
               "sample": dict(Counter(r["source"] for r in sample)),
               "sample_by_stratum": dict(Counter(r["stratum"] for r in sample))}, open(PROC / "funnel.json", "w"), indent=2)
    with open(PROC / "sample.jsonl", "w", encoding="utf-8") as f:
        for r in sample:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
