"""Golden set: 20 records labelled by hand, blind to the AI. Compare field by field.

python -m engine.golden export   -> eval/golden_to_label.csv (no AI labels in it)
(label by hand into eval/golden_human.csv, same columns)
python -m engine.golden score    -> eval/golden_report.json
"""
import csv, json, random, sys
from pathlib import Path

from engine.codebook import FIELDS

ROOT = Path(__file__).resolve().parent.parent
PROC, EVAL = ROOT / "data" / "processed", ROOT / "eval"
EVAL.mkdir(exist_ok=True)
GOLD_FIELDS = ["repeat_status", "bad_experience", "turn_to_next", "return_reason", "non_return_reason",
               "unmet_need", "need_trigger", "category"]
PRODUCT_FIELDS = ["unmet_need", "turn_to_next", "non_return_reason"]


def export(n=20, seed=7):
    core = [json.loads(l) for l in open(PROC / "core.jsonl", encoding="utf-8")]
    rnd = random.Random(seed)
    by_src = {}
    for r in core:
        by_src.setdefault(r["source"], []).append(r)
    pick = []
    while len(pick) < n and any(by_src.values()):
        for s in sorted(by_src):
            if by_src[s] and len(pick) < n:
                pick.append(by_src[s].pop(rnd.randrange(len(by_src[s]))))
    with open(EVAL / "golden_to_label.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "source", "text"] + GOLD_FIELDS)
        for r in pick:
            w.writerow([r["id"], r["source"], r["text"][:1500]] + [""] * len(GOLD_FIELDS))
    print("wrote", EVAL / "golden_to_label.csv")


def score():
    core = {json.loads(l)["id"]: json.loads(l) for l in open(PROC / "core.jsonl", encoding="utf-8")}
    human = list(csv.DictReader(open(EVAL / "golden_human.csv", encoding="utf-8")))
    per_field, misses = {f: [0, 0] for f in GOLD_FIELDS}, []
    for h in human:
        ai = core[h["id"]]["label"]
        for f in GOLD_FIELDS:
            ok = ai[f] == h[f].strip()
            per_field[f][0] += ok
            per_field[f][1] += 1
            if not ok:
                misses.append(dict(id=h["id"], field=f, human=h[f], ai=ai[f], text=core[h["id"]]["text"][:300]))
    agree = sum(a for a, _ in per_field.values()) / sum(b for _, b in per_field.values())
    prod = sum(per_field[f][0] for f in PRODUCT_FIELDS) / sum(per_field[f][1] for f in PRODUCT_FIELDS)
    rep = dict(n_items=len(human), overall_agreement=round(100 * agree, 1), product_fields_agreement=round(100 * prod, 1),
               per_field={f: round(100 * a / b, 1) for f, (a, b) in per_field.items()}, misses=misses)
    json.dump(rep, open(EVAL / "golden_report.json", "w"), indent=2)
    print(json.dumps({k: v for k, v in rep.items() if k != "misses"}, indent=2))


if __name__ == "__main__":
    {"export": export, "score": score}[sys.argv[1]]()
