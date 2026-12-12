from engine.codebook import CODEBOOK, FIELDS, NS
from engine.gates import run_gates
from engine.analyze import opportunity_scores

TEXT = "Used Urban Company for AC service last summer. This time my building's guy did it for half the price."


def base(**kw):
    lab = {f: (NS if NS in CODEBOOK[f]["values"] else CODEBOOK[f]["values"][-1]) for f in FIELDS}
    lab["quote"] = "my building's guy did it for half the price"
    lab.update(kw)
    return lab


def test_valid_label_passes():
    lab = base(repeat_status="will_not_return", non_return_reason="costlier_than_local",
               turn_to_next="society_or_whatsapp_group", bad_experience="no")
    assert run_gates(lab, TEXT) == []


def test_invented_quote_fails():
    assert any("quote" in e for e in run_gates(base(quote="UC was terrible and rude"), TEXT))


def test_quote_whitespace_and_case_tolerant():
    assert run_gates(base(quote="My  building's GUY did it"), TEXT) == []


def test_value_outside_codebook_fails():
    assert any("not in codebook" in e for e in run_gates(base(category="dog_walking"), TEXT))


def test_logic_will_not_return_but_uc_again():
    lab = base(repeat_status="will_not_return", turn_to_next="urban_company_again", non_return_reason="costlier_than_local")
    assert any("will_not_return" in e for e in run_gates(lab, TEXT))


def test_logic_no_bad_experience_with_failure_reason():
    lab = base(bad_experience="no", non_return_reason="no_show_late_or_cancelled")
    assert run_gates(lab, TEXT)


def test_not_a_dict():
    assert run_gates(["x"], TEXT) == ["output is not a JSON object"]


def _rec(need, status, bad):
    return {"label": {"unmet_need": need, "repeat_status": status, "bad_experience": bad}, "weight": 1}


def test_scoring_top_is_100_and_controllability_matters():
    core = [_rec("know_when_next_service_due", "undecided", "no")] * 5 + \
           [_rec("reliable_on_time_arrival", "will_not_return", "yes")] * 10
    s = opportunity_scores(core)
    assert s[0]["score"] == 100
    assert s[0]["need"] == "know_when_next_service_due"  # low controllability sinks arrival
    assert all(0 <= r["score"] <= 100 for r in s)


def test_scoring_ignores_none():
    assert opportunity_scores([_rec("none", "repeat_user", "no")]) == []
