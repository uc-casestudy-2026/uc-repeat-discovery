"""Quality gates run in code on every AI label. A label that fails is retried once, then excluded."""
import re
from engine.codebook import CODEBOOK, FIELDS, NS


def _norm(s: str) -> str:
    s = s.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def check_quote(label: dict, text: str) -> list:
    q = (label.get("quote") or "").strip()
    if len(q) < 8:
        return ["quote missing or too short"]
    if _norm(q) not in _norm(text):
        return ["quote not found word for word in the record"]
    return []


def check_values(label: dict) -> list:
    errs = []
    for f in FIELDS:
        if f not in label:
            errs.append(f"missing field {f}")
        elif label[f] not in CODEBOOK[f]["values"]:
            errs.append(f"{f}={label[f]!r} not in codebook")
    return errs


def check_logic(label: dict) -> list:
    errs = []
    rs, tn, nr, be = (label.get("repeat_status"), label.get("turn_to_next"),
                      label.get("non_return_reason"), label.get("bad_experience"))
    if rs == "will_not_return" and tn == "urban_company_again":
        errs.append("will_not_return but turns to Urban Company again")
    if rs == "repeat_user" and nr == "need_was_one_off":
        errs.append("repeat_user but need was one-off")
    if be == "no" and nr in {"poor_or_inconsistent_quality", "no_show_late_or_cancelled", "support_or_refund_trouble"}:
        errs.append("no bad experience but a failure reason")
    if rs == "will_not_return" and nr == NS and tn in {NS, "urban_company_again"}:
        errs.append("will_not_return with no reason and no alternative")
    return errs


def run_gates(label: dict, text: str) -> list:
    """Return a list of failure reasons. Empty list = passed."""
    if not isinstance(label, dict):
        return ["output is not a JSON object"]
    return check_values(label) + check_quote(label, text) + check_logic(label)
