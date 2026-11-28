import copy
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
    assert len(r["findings"]) == len(base["expect"]["findings"]) == 22


def test_remediated_passes_all_gates(good):
    r = run_scenario(good, use_core=False)
    assert r["expectations_met"] and r["gates_passed"] == 12 and not r["findings"]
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
    assert m["ai_residue_probed_clear_pct"] == 0.0 and m["downstream_unreachable_actions"] == 0
    assert m["on_time_pct"] == 80.0 and m["closed"] == 5 and m["systems_missed_in_search"] == {"ai_prompts": 1, "retrieval": 1}
    assert m["median_vendor_response_days"] == 6
    assert run_scenario(good, use_core=False)["metrics"]["propagation_verified_pct"] == 100.0
    assert run_scenario(good, use_core=False)["metrics"]["ai_residue_probed_clear_pct"] == 100.0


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


# ---- downstream unavailable: retry, fallback, never "complete" -----------------------------------
@pytest.fixture
def down():
    return copy.deepcopy(load_scenario("lumen_downstream_handled"))


@pytest.fixture
def gaps():
    return copy.deepcopy(load_scenario("lumen_downstream_gaps"))


def action(sc, rid, sid):
    return next(a for a in req(sc, rid)["actions"] if a["system"] == sid)


def test_downstream_handled_scenario_is_clean(down):
    r = run_scenario(down, use_core=False)
    assert r["expectations_met"] and not r["findings"] and r["gates_passed"] == 12
    assert req(down, "R7")["decision"]["outcome"] == "partial"  # stays partial while the partner is unreachable
    assert action(down, "R7", "ad_partner")["status"] == "escalated"
    m = r["metrics"]
    assert m["downstream_unreachable_actions"] == 2 and m["downstream_escalated"] == 1


def test_downstream_gaps_scenario_shows_every_planted_finding(gaps):
    r = run_scenario(gaps, use_core=False)
    assert r["expectations_met"], [e for e in r["expectations"] if not e["ok"]]
    assert r["assessment"]["verdict"] == "WORKFLOW GAPS"
    assert {g["id"] for g in r["gates"] if g["status"] == "FAIL"} == {"downstream", "ai_residue"}
    assert len(r["findings"]) == 13


def test_unavailable_without_attempts_and_false_fulfilled(down):
    a = action(down, "R7", "ad_partner")
    a["status"] = "unavailable"
    del a["attempts"], a["fallback"]
    req(down, "R7")["decision"]["outcome"] = "fulfilled"
    req(down, "R7")["decision"]["reported_complete"] = True
    have, _ = codes(down)
    assert {"DOWN-NO-RETRY@R7:ad_partner", "DOWN-FALSE-FULFILLED@R7", "DOWN-FALSE-COMPLETE@R7"} <= have
    assert "PROP-FALSE-COMPLETE@R7" not in have  # the downstream gate owns this case


@pytest.mark.parametrize("fb,code", [
    (None, "DOWN-NO-FALLBACK"),
    ({"type": "ignore", "owner": "x", "at": "2026-11-04"}, "DOWN-NO-FALLBACK"),
    ({"type": "manual_ticket", "at": "2026-11-04", "hold": True}, "DOWN-NO-FALLBACK"),  # no named owner
    ({"type": "manual_ticket", "owner": "privacy-ops", "at": "2026-11-04", "hold": False}, "DOWN-NO-HOLD"),
])
def test_retries_exhausted_needs_a_defined_fallback_and_hold(down, fb, code):
    a = action(down, "R7", "ad_partner")
    if fb is None:
        del a["fallback"]
    else:
        a["fallback"] = fb
    assert f"{code}@R7:ad_partner" in codes(down)[0]


def test_policy_limit_comes_from_scenario_and_system(down):
    a = action(down, "R7", "ad_partner")
    a["status"], a["attempts"] = "retrying", a["attempts"][:2]
    del a["fallback"]
    a["attempts"][-1]["next_retry_at"] = "2026-11-25T09:00"
    assert not any(k.startswith("DOWN-") for k in codes(down)[0])  # 2 of 3 attempts, next retry scheduled
    down["retry_policy"]["max_attempts"] = 2
    assert "DOWN-NO-FALLBACK@R7:ad_partner" in codes(down)[0]
    down["retry_policy"]["max_attempts"] = 3
    next(s for s in down["systems"] if s["id"] == "ad_partner")["retry_policy"] = {"max_attempts": 2}
    assert "DOWN-NO-FALLBACK@R7:ad_partner" in codes(down)[0]


def test_stalled_retry_when_nothing_is_scheduled_or_overdue(down):
    a = action(down, "R7", "ad_partner")
    a["status"], a["attempts"] = "retrying", a["attempts"][:1]
    del a["fallback"]
    a["attempts"][0]["next_retry_at"] = "2026-11-05T09:00"  # before as_of 2026-11-20
    assert "DOWN-STALLED@R7:ad_partner" in codes(down)[0]
    a["attempts"][0]["next_retry_at"] = "2026-11-21T09:00"
    assert not any(k.startswith("DOWN-") for k in codes(down)[0])


def test_unreachable_system_must_be_recorded_as_a_limitation(down):
    req(down, "R7")["limitations"] = ""
    assert "DOWN-NO-LIMITATION@R7" in codes(down)[0]


def test_bad_retry_policy_is_rejected(down):
    down["retry_policy"]["max_attempts"] = 0
    with pytest.raises(LabError, match="max_attempts"):
        run_scenario(down, use_core=False)


# ---- post-request AI residue probes -------------------------------------------------------------
def probe(sc, rid, sid):
    return [p for p in req(sc, rid)["residue_probes"] if p["system"] == sid]


def test_memory_is_an_ai_store_and_cache_is_probed():
    from privacy_rights_ops_lab.schema import AI_KINDS, RESIDUE_KINDS, STORE_KINDS
    assert "memory" in STORE_KINDS and "memory" in AI_KINDS
    assert {"cache", "memory", "embedding", "index", "ai_prompt_log", "ai_output"} <= RESIDUE_KINDS


@pytest.mark.parametrize("sid", ["ai_prompts", "agent_memory", "response_cache", "embeddings"])
def test_fulfilled_request_needs_a_probe_for_every_ai_store(sid, down):
    r8 = req(down, "R8")  # fulfilled; touches a prompt log, memory, a cache and an embedding store
    r8["residue_probes"] = [p for p in r8["residue_probes"] if p["system"] != sid]
    assert f"RESIDUE-NOT-PROBED@R8:{sid}" in codes(down)[0]


def test_partial_requests_are_not_audited_for_residue(down):
    req(down, "R7")["residue_probes"] = []
    assert not any(k.startswith("RESIDUE-") for k in codes(down)[0])


def test_probe_that_found_residue_blocks_until_a_clear_reprobe(down):
    r8 = req(down, "R8")
    assert [p["result"] for p in probe(down, "R8", "response_cache")] == ["residue_found", "clear"]  # re-probed after purge
    assert not any(k.startswith("RESIDUE-") for k in codes(down)[0])
    r8["residue_probes"] = [p for p in r8["residue_probes"] if p.get("result") != "clear" or p["system"] != "response_cache"]
    assert "RESIDUE-FOUND@R8:response_cache" in codes(down)[0]


def test_residue_probe_evidence_is_checked(down):
    p = probe(down, "R8", "agent_memory")[0]
    p["method"] = "cache_key_lookup"  # not a way to re-check memory
    assert "RESIDUE-EVIDENCE@R8:agent_memory" in codes(down)[0]
    p["method"] = "memory_recall_check"
    del p["at"]
    assert "RESIDUE-EVIDENCE@R8:agent_memory" in codes(down)[0]
    p["at"] = "2026-11-01T09:00"  # before the 2026-11-03 completion
    assert "RESIDUE-STALE@R8:agent_memory" in codes(down)[0]
    p["at"], p["result"] = "2026-11-03T10:05", "error"
    assert "RESIDUE-INCONCLUSIVE@R8:agent_memory" in codes(down)[0]


def test_correction_and_opt_out_also_need_probes(good):
    req(good, "R4")["residue_probes"] = []  # R4 is a correction that touched the retrieval index
    assert "RESIDUE-NOT-PROBED@R4:retrieval" in codes(good)[0]


def test_held_ai_store_is_not_probed(good):
    r = req(good, "R5")
    r["residue_probes"] = []
    r["decision"]["denials"] = [{"system": "ai_prompts", "scope": "AI assistant prompt logs", "basis": "legal_retention_tax_records"}]
    assert "RESIDUE-NOT-PROBED@R5:ai_prompts" not in codes(good)[0]


def test_record_shows_attempts_and_probes(down):
    from privacy_rights_ops_lab.engine import evidence_record
    md = evidence_record(down, "R7")
    assert "3 attempts" in md and "Post-request AI residue probes" in md and "agent_memory: clear via memory_recall_check" in md
