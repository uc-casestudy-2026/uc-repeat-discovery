"""AI labelling with Groq. One record per call, JSON out, code gates on every label.

Run:  GROQ_API_KEY=... python -m engine.label   (resumes where it stopped)
"""
import json, os, sys, time
from pathlib import Path

from engine.codebook import CODEBOOK, FIELDS
from engine.gates import run_gates

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")


def system_prompt():
    lines = ["You label public posts about booking home services in India (Urban Company or alternatives).",
             "Return ONLY a JSON object with exactly these keys. Use only the allowed values. "
             "Use 'not_stated' (or 'none'/'none_mentioned') when the post does not say it. Do not guess.", ""]
    for f, spec in CODEBOOK.items():
        lines.append(f'- "{f}": {spec["question"]} Allowed: {", ".join(spec["values"])}')
    lines += ['- "id": the post id you were given.',
              '- "quote": the single most relevant sentence copied WORD FOR WORD from the post (8-200 characters).',
              '- "relevant": true if the post is about using, choosing or not choosing a home-service provider, else false.',
              "", "Rules: each post header names the source and the app reviewed. repeat_status, return_reason and "
              "non_return_reason describe the poster's repeat use of THAT service. For reviews of other apps "
              "(Snabbit, Pronto, Housy, NoBroker, YesMadam), turn_to_next=urban_company_again only if the post says "
              "they use Urban Company; if they keep using the reviewed app it is other_app_or_platform. "
              "repeat_status describes the poster themself. bad_experience=yes only if something went wrong "
              "with a job. If the post is about Urban Company as a stock, a job, or the partner app, set relevant=false."]
    return "\n".join(lines)


MAXCH = 1500


def call(client, recs, retry_notes=None):
    """Label several records in one call (saves the shared instructions). Returns {id: label}."""
    body = "\n\n".join(f"### id={r['id']} source={r['source']} app={r.get('sub_source') if r['source']=='alt_apps_play' else 'Urban Company'}\n{r['text'][:MAXCH]}" for r in recs)
    msgs = [{"role": "system", "content": system_prompt()},
            {"role": "user", "content": 'Label each post below. Return {"labels": [ ...one object per post... ]}.\n\n' + body}]
    if retry_notes:
        msgs.append({"role": "user", "content": "Previous answers failed code checks: " + json.dumps(retry_notes) + ". Fix them."})
    r = client.chat.completions.create(model=MODEL, messages=msgs, temperature=0, reasoning_effort="low",
                                       response_format={"type": "json_object"}, max_tokens=4000)
    out = json.loads(r.choices[0].message.content).get("labels", [])
    return {o.get("id"): o for o in out if isinstance(o, dict)}


def label_one(client, rec, retry_note=None):
    return call(client, [rec], {rec["id"]: retry_note} if retry_note else None).get(rec["id"])


def _write(path, row):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _record(rec, lab, errs, attempts, out_p, fail_p):
    row = {"id": rec["id"], "source": rec["source"], "attempts": attempts, "model": MODEL}
    if lab and lab.get("relevant") is False:
        row.update(status="off_topic"); _write(fail_p, row)
    elif errs:
        row.update(status="failed_gates", errors=errs, label=lab); _write(fail_p, row)
    else:
        row.update(status="ok", label={k: lab[k] for k in FIELDS + ["quote"]}); _write(out_p, row)
    return row["status"]


def main(limit=None, batch=8):
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"], max_retries=6)
    sample = [json.loads(l) for l in open(PROC / "sample.jsonl", encoding="utf-8")]
    out_p, fail_p = PROC / "labels.jsonl", PROC / "label_failures.jsonl"
    done = {json.loads(l)["id"] for p in (out_p, fail_p) if p.exists() for l in open(p, encoding="utf-8")}
    todo = sorted([r for r in sample if r["id"] not in done], key=lambda r: r.get("stratum") != "targeted")[: limit or None]
    print(f"{len(done)} done, {len(todo)} to label with {MODEL}", flush=True)
    stats = {}
    for i in range(0, len(todo), batch):
        recs = todo[i:i + batch]
        try:
            labs = call(client, recs)
        except Exception as e:
            print("batch error", str(e)[:200], flush=True); time.sleep(30); labs = {}
        retry = {}
        for r in recs:
            lab = labs.get(r["id"])
            if lab is None:
                retry[r["id"]] = ["no label returned"]
            elif lab.get("relevant") is False:
                stats[_record(r, lab, [], 1, out_p, fail_p)] = stats.get("off_topic", 0) + 1
            else:
                errs = run_gates(lab, r["text"])
                if errs:
                    retry[r["id"]] = errs
                else:
                    st = _record(r, lab, [], 1, out_p, fail_p); stats[st] = stats.get(st, 0) + 1
        for r in recs:  # one retry per failed record, alone
            if r["id"] not in retry:
                continue
            try:
                lab = label_one(client, r, retry[r["id"]])
            except Exception as e:
                lab = None; retry[r["id"]] = retry[r["id"]] + [f"api error {str(e)[:80]}"]
            if lab is None and any("api error" in e for e in retry[r["id"]]):
                continue  # quota/API problem, not a quality failure: leave it for the next run
            errs = [] if (lab and lab.get("relevant") is False) else (run_gates(lab, r["text"]) if lab else retry[r["id"]])
            st = _record(r, lab, errs, 2, out_p, fail_p); stats[st] = stats.get(st, 0) + 1
        print(i + len(recs), stats, flush=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else None)
