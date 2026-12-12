"""All counting happens here, in code. The AI never counts.

Builds data/processed/core.jsonl (record + label + weight) and summary.json.
Run:  python -m engine.analyze
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

from engine.codebook import CODEBOOK, CONTROLLABILITY, NS

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"

EMPTY = {NS, "none", "none_mentioned"}
RETURNERS = {"repeat_user", "will_return"}
AT_RISK = {"undecided", "will_not_return"}
STORE = {"play_store", "app_store"}


def load_core():
    sample = {json.loads(l)["id"]: json.loads(l) for l in open(PROC / "sample.jsonl", encoding="utf-8")}
    core = []
    for l in open(PROC / "labels.jsonl", encoding="utf-8"):
        row = json.loads(l)
        rec = dict(sample[row["id"]])
        rec["label"] = row["label"]
        core.append(rec)
    return core


def star_weights(core, histogram=None):
    """Store reviews over-represent angry users. Reweight each store review so the star mix matches
    the app's public rating histogram. Non-store records get weight 1."""
    if not histogram:
        p = PROC / "store_histogram.json"
        histogram = json.load(open(p)) if p.exists() else None
    stars = Counter(r["rating"] for r in core if r["source"] in STORE and r.get("rating"))
    n = sum(stars.values())
    w = {}
    if histogram and n:
        tot = sum(histogram.values())
        for s in range(1, 6):
            pop = histogram.get(str(s), histogram.get(s, 0)) / tot
            smp = stars.get(s, 0) / n
            w[s] = round(pop / smp, 3) if smp else 0
    for r in core:
        r["weight"] = w.get(r.get("rating"), 1.0) if r["source"] in STORE and w else 1.0
    return w


def count(rows, field, weighted=False):
    c = Counter()
    for r in rows:
        v = r["label"][field]
        if v not in EMPTY:
            c[v] += r["weight"] if weighted else 1
    return dict(c.most_common())


def share(rows, cond):
    return round(100 * sum(1 for r in rows if cond(r)) / len(rows), 1) if rows else 0.0


def opportunity_scores(core, controllability=None, w_close=1.0, w_nobad=1.0):
    ctrl = controllability or CONTROLLABILITY
    by_need = defaultdict(list)
    for r in core:
        if r["label"]["unmet_need"] not in EMPTY:
            by_need[r["label"]["unmet_need"]].append(r)
    rows = []
    for need, rs in by_need.items():
        reach = len(rs)
        close = sum(1 for r in rs if r["label"]["repeat_status"] in AT_RISK) / reach
        nobad = sum(1 for r in rs if r["label"]["bad_experience"] == "no") / reach
        c = ctrl.get(need, 0.5)
        raw = reach * (1 + w_close * close) * (1 + w_nobad * nobad) * c
        rows.append(dict(need=need, posts=reach, at_risk_pct=round(100 * close), no_bad_exp_pct=round(100 * nobad),
                         controllability=c, raw=raw))
    top = max((r["raw"] for r in rows), default=1) or 1
    for r in rows:
        r["score"] = round(100 * r["raw"] / top)
    return sorted(rows, key=lambda r: -r["score"])


def compare(core, field):
    ret = [r for r in core if r["label"]["repeat_status"] in RETURNERS]
    risk = [r for r in core if r["label"]["repeat_status"] in AT_RISK]
    vals = set(count(ret, field)) | set(count(risk, field))
    out = []
    for v in vals:
        a = sum(1 for r in ret if r["label"][field] == v)
        b = sum(1 for r in risk if r["label"][field] == v)
        out.append(dict(value=v, returners=a, returners_pct=round(100 * a / len(ret), 1) if ret else 0,
                        at_risk=b, at_risk_pct=round(100 * b / len(risk), 1) if risk else 0))
    return dict(n_returners=len(ret), n_at_risk=len(risk), rows=sorted(out, key=lambda x: -(x["returners"] + x["at_risk"])))


def segment_table(core, seg_field, metric_field):
    out = {}
    for r in core:
        s = r["label"][seg_field]
        if s in EMPTY:
            continue
        out.setdefault(s, Counter())[r["label"][metric_field]] += 1
    return {s: dict(c.most_common()) for s, c in sorted(out.items(), key=lambda kv: -sum(kv[1].values()))}


def summarize():
    core = load_core()
    w = star_weights(core)
    for r in core:
        r.setdefault("stratum", "random")
    rnd = [r for r in core if r["stratum"] == "random"]
    nobad = [r for r in core if r["label"]["bad_experience"] == "no"]
    non_uc_threads = [r for r in core if r["source"] == "alt_apps_play" and r["label"]["turn_to_next"] not in EMPTY
                      and r["label"]["bad_experience"] != "yes"]
    rq = {}
    for f, spec in CODEBOOK.items():
        rq.setdefault(spec["rq"], {})[f] = {"all": count(core, f), "weighted": count(core, f, True),
                                            "random": count(rnd, f), "random_weighted": count(rnd, f, True),
                                            "no_bad_experience": count(nobad, f)}
    summary = dict(
        n_core=len(core),
        n_random=len(rnd),
        by_stratum=dict(Counter(r["stratum"] for r in core)),
        by_source=dict(Counter(r["source"] for r in core)),
        star_weights=w,
        bad_experience_pct=share(rnd, lambda r: r["label"]["bad_experience"] == "yes"),
        store_bad_pct=share([r for r in rnd if r["source"] in STORE], lambda r: r["label"]["bad_experience"] == "yes"),
        alt_bad_pct=share([r for r in rnd if r["source"] == "alt_apps_play"], lambda r: r["label"]["bad_experience"] == "yes"),
        research_questions=rq,
        compare={f: compare(core, f) for f in ["return_reason", "non_return_reason", "turn_to_next", "need_trigger",
                                               "outside_app", "unmet_need", "expectation_after", "household", "category"]},
        segments={seg: {m: segment_table(core, seg, m) for m in ["repeat_status", "unmet_need", "turn_to_next"]}
                  for seg in ["category", "city", "household", "acquisition"]},
        silent_leaver_proxy=dict(n=len(non_uc_threads), turn_to=count(non_uc_threads, "turn_to_next"),
                                 unmet=count(non_uc_threads, "unmet_need")),
        opportunities=opportunity_scores(core),
    )
    json.dump(summary, open(PROC / "summary.json", "w"), indent=2)
    with open(PROC / "core.jsonl", "w", encoding="utf-8") as f:
        for r in core:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"core={len(core)}  bad_exp={summary['bad_experience_pct']}%")
    for o in summary["opportunities"]:
        print(o)
    return summary


if __name__ == "__main__":
    summarize()
