from datetime import date

import pytest

from conftest import req
from privacy_rights_ops_lab.classify import classify
from privacy_rights_ops_lab.clock import add_business_days, deadlines
from privacy_rights_ops_lab.common import LabError, load_scenario
from privacy_rights_ops_lab.engine import run_scenario


def codes(sc):
    r = run_scenario(sc, use_core=False)
    return {f"{f['code']}@{f['subject']}" for f in r["findings"]}, r


def test_baseline_detects_every_planted_gap(base):
    r = run_scenario(base, use_core=False)
    assert r["expectations_met"], [e for e in r["expectations"] if not e["ok"]]
    assert r["assessment"]["verdict"] == "WORKFLOW GAPS"
    assert len(r["findings"]) == len(base["expect"]["findings"]) == 21


def test_remediated_passes_all_gates(good):
    r = run_scenario(good, use_core=False)
    assert r["expectations_met"] and r["gates_passed"] == 10 and not r["findings"]
    assert r["assessment"]["verdict"] == "WORKFLOW SOUND"


@pytest.mark.parametrize("text,want", [
    ("Please stop selling or sharing my information", "opt_out"),
    ("Do not sell my data", "opt_out"),
    ("Delete my account", "delete"),
    ("Please erase everything", "delete"),
    ("My address is wrong", "correct"),
    ("Can I get a copy of my data?", "access"),
    ("Export my data in a machine-readable file", "portability"),
    ("I withdraw my consent to marketing", "consent_withdrawal"),
    ("I want to appeal your decision", "appeal"),
    ("Hello, my order is late", None),
])
def test_classifier(text, want):
    assert classify(text) == want


def test_business_days_skip_weekends():
    assert add_business_days(date(2026, 10, 2), 1) == date(2026, 10, 5)  # Fri -> Mon
    assert add_business_days(date(2026, 10, 5), 10) == date(2026, 10, 19)


def test_california_example_and_policy_fallback(base):
    d = deadlines(base["matrix"], req(base, "R1"))
    assert (d["ack"], d["response"]) == ("2026-10-19", "2026-11-19")
    r2 = dict(req(base, "R2"), recorded_type="opt_out")
    d2 = deadlines(base["matrix"], r2)
    assert d2["rule_source"].startswith("POLICY") and d2["response"] == "2026-11-27"


def test_no_rule_and_no_policy_is_a_finding(good):
    del good["matrix"]["POLICY"]
    req(good, "R2")["jurisdiction"] = "US-CA"  # opt_out has no CA entry in the matrix
    have, _ = codes(good)
    assert "DEADLINE-NO-RULE@R2" in have


def test_wrong_channel_rejection_and_missing_owner(good):
    r = req(good, "R1")
    r["decision"] = {"outcome": "rejected", "decided_by": "x", "denials": [{"basis": "wrong_channel", "scope": "all"}], "appeal_instructions": True}
    del r["delivery"]
    req(good, "R6")["intake"]["owner"] = ""
    have, rep = codes(good)
    assert {"INTAKE-CHANNEL@R1", "INTAKE-FIELD@R6", "DENIAL-BASIS@R1#1"} <= have
    assert not any(k.startswith("SEARCH") for k in have)  # rejected requests aren't searched


def test_late_ack(good):
    req(good, "R1")["acknowledged"] = "2026-10-20"
    assert "ACK-LATE@R1" in codes(good)[0]


def test_extension_rules(good):
    r = req(good, "R6")  # ST-A: 30 days + 30-day extension; deadline 2026-10-28
    r["delivery"]["date"] = "2026-11-10"
    r["extension"] = {"notice_sent": "2026-10-20", "reason": "multiple systems and a vendor"}
    assert not codes(good)[0]
    r["delivery"]["date"] = "2026-11-30"
    assert "DEADLINE-MISSED@R6" in codes(good)[0]
    r["delivery"]["date"] = "2026-11-10"
    r["extension"]["notice_sent"] = "2026-10-29"  # notice after the deadline
    assert "DEADLINE-MISSED@R6" in codes(good)[0]


def test_open_request_past_deadline(good):
    del req(good, "R6")["delivery"]
    assert "DEADLINE-MISSED@R6" in codes(good)[0]


def test_under_verification_and_sensitive(good):
    req(good, "R4")["verification"]["method"] = "email_link"
    assert "UNDER-VERIFY@R4" in codes(good)[0]
    req(good, "R4")["verification"]["method"] = "account_login"
    req(good, "R4")["sensitive"] = True
    assert "UNDER-VERIFY@R4" in codes(good)[0]
    req(good, "R4")["verification"]["method"] = "gov_id"  # high level is proportionate here
    assert not codes(good)[0]


def test_failed_verification_must_not_block_opt_out(good):
    r = req(good, "R2")
    r["verification"] = {"method": "email_link", "outcome": "failed"}
    r["decision"]["outcome"] = "denied"
    have, _ = codes(good)
    assert {"VERIFY-BLOCKS-OPTOUT@R2", "VERIFY-NO-EXPLANATION@R2"} <= have


def test_search_weak_match_and_vendor_record(good):
    s = req(good, "R1")["search"]
    s["match_rule"] = "name_only"
    s["vendors_contacted"] = []
    have, _ = codes(good)
    assert {"WEAK-MATCH@R1", "VENDOR-UNRECORDED@R1:ai_prompts"} <= have


def test_denial_without_scope(good):
    req(good, "R3")["decision"]["denials"][0]["scope"] = ""
    assert "DENIAL-SCOPE@R3#1" in codes(good)[0]


def test_backup_needs_isolation_and_expiry(good):
    for a in req(good, "R3")["actions"]:
        if a["system"] == "backup":
            a["isolated"] = False
    assert "PROP-BACKUP@R3:backup" in codes(good)[0]


def test_valid_exception_is_not_propagation_gap(good):
    have, _ = codes(good)
    assert not any(k.startswith("PROP-MISSED@R3:billing") for k in have)


def test_appeal_open_and_third_party(good):
    req(good, "R3")["appeal"]["outcome"] = ""
    req(good, "R1")["delivery"]["third_party_separated"] = False
    have, _ = codes(good)
    assert {"APPEAL-OPEN@R3", "DELIVERY-THIRD-PARTY@R1"} <= have


def test_preference_sync_failure(good):
    good["preferences"]["events"][0] = {"id": "E1", "system": "ad_partner", "status": "failed", "retried": False}
    assert "PREF-SYNC@E1:ad_partner" in codes(good)[0]


def test_metrics(base, good):
    m = run_scenario(base, use_core=False)["metrics"]
    assert m["on_time_pct"] == 80.0 and m["closed"] == 5 and m["systems_missed_in_search"] == {"ai_prompts": 1, "retrieval": 1}
    assert m["median_vendor_response_days"] == 6
    assert run_scenario(good, use_core=False)["metrics"]["propagation_verified_pct"] == 100.0


@pytest.mark.parametrize("mutate,msg", [
    (lambda s: s.__setitem__("as_of", "soon"), "as_of"),
    (lambda s: s["requests"].append(dict(s["requests"][0])), "unique"),
    (lambda s: s["requests"][0]["requester"].__setitem__("subject", "P99"), "unknown subject"),
    (lambda s: s["people"]["P1"]["records"].append("mainframe"), "unknown systems"),
    (lambda s: s["requests"][0].__setitem__("received", "yesterday"), "ISO date"),
])
def test_validation_errors(good, mutate, msg):
    mutate(good)
    with pytest.raises(LabError, match=msg):
        run_scenario(good, use_core=False)


def test_unknown_scenario_and_bad_patch(tmp_path):
    with pytest.raises(LabError):
        load_scenario("nope")
    p = tmp_path / "x.json"
    p.write_text('{"extends": "lumen_baseline", "patch": {"set": {"requests.99.id": "x"}}}')
    with pytest.raises(LabError, match="bad path"):
        load_scenario(str(p))
    p.write_text("{not json")
    with pytest.raises(LabError, match="valid JSON"):
        load_scenario(str(p))
