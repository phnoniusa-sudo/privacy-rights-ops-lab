"""Run the workflow gates over a rights-desk scenario; metrics; evidence records."""

from __future__ import annotations

from collections import Counter
from datetime import date
from statistics import median
from typing import Any

from .checks import GATES, SEARCH_TYPES, residue_state
from .clock import deadlines, parse_day
from .common import DISCLAIMER, PASS, LabError, blank, get_path
from .plugins import load_core
from .schema import AI_KINDS, DOWNSTREAM_STATUSES, EVIDENCE_FIELDS, REQUIRED_LEVEL, RESIDUE_KINDS


def default_assess(report: dict[str, Any]) -> dict[str, Any]:
    failed = [g["id"] for g in report["gates"] if g["status"] == "FAIL"]
    return {"verdict": "WORKFLOW GAPS" if failed else "WORKFLOW SOUND", "failed_gates": failed,
            "method": "public default: every workflow gate must pass"}


def check_expectations(sc: dict[str, Any], report: dict[str, Any]) -> list[dict[str, Any]]:
    exp = sc.get("expect", {})
    rows = []
    status = {g["id"]: g["status"] for g in report["gates"]}
    for gid, want in exp.get("gates", {}).items():
        rows.append({"check": f"gate {gid}", "expected": want, "observed": status.get(gid), "ok": status.get(gid) == want})
    have = {f"{f['code']}@{f['subject']}" for f in report["findings"]}
    want_f = set(exp.get("findings", []))
    for item in sorted(want_f):
        rows.append({"check": f"finding {item}", "expected": "present", "observed": "present" if item in have else "absent", "ok": item in have})
    if "findings" in exp:
        for item in sorted(have - want_f):
            rows.append({"check": f"finding {item}", "expected": "absent", "observed": "present", "ok": False})
    if "verdict" in exp:
        got = report["assessment"]["verdict"]
        rows.append({"check": "verdict", "expected": exp["verdict"], "observed": got, "ok": got == exp["verdict"]})
    return rows


def validate(sc: dict[str, Any]) -> None:
    try:
        date.fromisoformat(sc["as_of"])
    except (TypeError, ValueError) as exc:
        raise LabError(f"as_of is not an ISO date: {sc.get('as_of')!r}") from exc
    rids = [r.get("id") for r in sc["requests"]]
    if len(rids) != len(set(rids)) or None in rids:
        raise LabError("request ids must be present and unique")
    sids = {s.get("id") for s in sc["systems"]}
    for where, pol in [("scenario", sc.get("retry_policy"))] + [(f"system {s.get('id')}", s.get("retry_policy")) for s in sc["systems"]]:
        if pol and (not isinstance(pol.get("max_attempts", 1), int) or pol.get("max_attempts", 1) < 1):
            raise LabError(f"{where}: retry_policy.max_attempts must be a whole number of at least 1")
    for pid, p in sc["people"].items():
        bad = [s for s in p.get("records", []) if s not in sids]
        if bad:
            raise LabError(f"person {pid}: unknown systems {bad}")
    for r in sc["requests"]:
        if r.get("requester", {}).get("subject") not in sc["people"]:
            raise LabError(f"request {r['id']}: unknown subject")
        parse_day(r.get("received", ""))


def run_scenario(sc: dict[str, Any], use_core: bool = True) -> dict[str, Any]:
    validate(sc)
    core = load_core(use_core)
    policy = dict(REQUIRED_LEVEL)
    policy.update(getattr(core, "verification_policy", None) or {})
    frac = sc.get("internal_sla_fraction")
    ctx = {"systems": {s["id"]: s for s in sc["systems"]}, "verification_policy": policy,
           "deadlines": {r["id"]: deadlines(sc["matrix"], r, frac) for r in sc["requests"]}}
    gates = [fn(sc, ctx) for fn in GATES]
    findings = [dict(f.to_dict(), gate=g.id) for g in gates for f in g.findings]
    report: dict[str, Any] = {
        "scenario": sc["id"], "title": sc.get("title", sc["id"]), "as_of": sc["as_of"],
        "organization": sc["organization"].get("name"), "book_refs": sc.get("book_refs", []), "core": bool(core),
        "gates": [g.to_dict() for g in gates], "findings": findings,
        "clocks": list(ctx["deadlines"].values()), "metrics": metrics(sc, ctx, findings), "disclaimer": DISCLAIMER,
    }
    assess = getattr(core, "assess", None)
    report["assessment"] = assess(report) if assess else default_assess(report)
    triage = getattr(core, "triage", None)
    if triage:
        report["triage"] = triage(report)
    report["expectations"] = check_expectations(sc, report)
    report["expectations_met"] = all(r["ok"] for r in report["expectations"])
    report["gates_passed"] = sum(1 for g in report["gates"] if g["status"] == PASS)
    return report


def metrics(sc: dict[str, Any], ctx: dict[str, Any], findings: list[dict[str, Any]]) -> dict[str, Any]:
    """35.13 process-health measures.  Interpret with care: a high verification
    failure rate may mean fraud risk or a process that asks for too much."""
    reqs = sc["requests"]
    closed = [r for r in reqs if (r.get("delivery") or {}).get("date")]
    on_time = 0
    days = []
    for r in closed:
        d = ctx["deadlines"][r["id"]]
        delivered = parse_day(r["delivery"]["date"])
        days.append((delivered - parse_day(r["received"])).days)
        if d["response"] and delivered <= parse_day(d["response"]):
            on_time += 1
    verified = [r for r in reqs if r.get("verification")]
    failed_v = [r for r in verified if r["verification"].get("outcome") == "failed"]
    denials = [r for r in reqs if (r.get("decision") or {}).get("denials")]
    missed = Counter(f["subject"].split(":", 1)[1] for f in findings if f["code"] == "SEARCH-MISSED")
    vendor_days = []
    for r in reqs:
        for v in (r.get("search") or {}).get("vendors_contacted", []):
            if v.get("sent") and v.get("responded"):
                vendor_days.append((parse_day(v["responded"]) - parse_day(v["sent"])).days)
    prop_total = sum(1 for r in reqs for _ in r.get("actions", []))
    prop_ok = sum(1 for r in reqs for a in r.get("actions", []) if a.get("status") in ("confirmed", "scheduled"))
    # downstream-unavailable path: actions that hit an unreachable system, and how many were escalated to the fallback
    unreachable = [a for r in reqs for a in r.get("actions", []) if a.get("status") in DOWNSTREAM_STATUSES
                   or any(t.get("outcome") == "unavailable" for t in a.get("attempts") or [])]
    # AI residue: AI stores and caches acted on in fulfilled requests, and how many have a clear post-request probe
    res_total = res_clear = 0
    for r in reqs:
        if (r.get("decision") or {}).get("outcome") != "fulfilled":
            continue
        probes: dict[Any, list[dict[str, Any]]] = {}
        for p in r.get("residue_probes", []):
            probes.setdefault(p.get("system"), []).append(p)
        acts = {a["system"]: a for a in r.get("actions", [])}
        for sid, a in acts.items():
            kind = ctx["systems"].get(sid, {}).get("kind")
            if kind in RESIDUE_KINDS:
                res_total += 1
                res_clear += residue_state(kind, probes.get(sid), a)[1] is None
    return {
        "requests": len(reqs),
        "by_type": dict(Counter(r.get("recorded_type") for r in reqs)),
        "by_channel": dict(Counter(r.get("channel") for r in reqs)),
        "by_jurisdiction": dict(Counter(r.get("jurisdiction") for r in reqs)),
        "closed": len(closed),
        "on_time_pct": round(100 * on_time / len(closed), 1) if closed else None,
        "median_days_to_response": median(days) if days else None,
        "verification_failure_pct": round(100 * len(failed_v) / len(verified), 1) if verified else None,
        "denial_or_partial_pct": round(100 * len(denials) / len(reqs), 1) if reqs else None,
        "appeals": sum(1 for r in reqs if r.get("appeal")),
        "median_vendor_response_days": median(vendor_days) if vendor_days else None,
        "propagation_verified_pct": round(100 * prop_ok / prop_total, 1) if prop_total else None,
        "systems_missed_in_search": dict(missed),
        "downstream_unreachable_actions": len(unreachable),
        "downstream_escalated": sum(1 for a in unreachable if a.get("status") == "escalated"),
        "ai_residue_probed_clear_pct": round(100 * res_clear / res_total, 1) if res_total else None,
    }


def search_plan(sc: dict[str, Any], request_id: str) -> dict[str, Any]:
    """35.6/35.7: which systems and identifiers the data map says to search."""
    req = next((r for r in sc["requests"] if r["id"] == request_id), None)
    if req is None:
        raise LabError(f"unknown request {request_id!r}")
    person = sc["people"][req["requester"]["subject"]]
    systems = {s["id"]: s for s in sc["systems"]}
    rows = []
    for sid in person.get("records", []):
        s = systems[sid]
        if s.get("kind") == "suppression":
            continue
        rows.append({"system": sid, "name": s.get("name"), "kind": s.get("kind"), "vendor": s.get("vendor") or "",
                     "ai": s.get("kind") in AI_KINDS})
    idents = [v for vals in person.get("identifiers", {}).values() for v in (vals if isinstance(vals, list) else [vals])]
    return {"request": request_id, "type": req.get("recorded_type"),
            "search_needed": req.get("recorded_type") in SEARCH_TYPES, "identifiers": idents, "systems": rows}


def evidence_record(sc: dict[str, Any], request_id: str) -> str:
    """35.12 request record as Markdown (no personal data beyond the record ID)."""
    req = next((r for r in sc["requests"] if r["id"] == request_id), None)
    if req is None:
        raise LabError(f"unknown request {request_id!r}")
    clock = deadlines(sc["matrix"], req, sc.get("internal_sla_fraction"))
    lines = [f"# Request record {request_id}", "", f"Synthetic lab output as of {sc['as_of']}. Template: book 35.12 and Appendix H. Not legal advice.", "",
             "| Field | Value |", "|---|---|"]
    for label, path in EVIDENCE_FIELDS:
        try:
            v = get_path(req, path)
        except (KeyError, IndexError, TypeError):
            v = None
        if path == "id":
            v = f"{req['id']} ({req.get('recorded_type')})"
        elif path == "received":
            v = f"{req.get('received')} {req.get('timezone', '')} via {req.get('channel')}"
        elif path == "intake.deadline_recorded":
            v = f"recorded {v}; matrix ({clock['rule_source']}): ack {clock['ack']}, response {clock['response']}, internal target {clock['internal_target']}"
        elif path == "search.systems_searched" and v is not None:
            v = ", ".join(v)
        elif path == "actions" and v:
            v = "; ".join(f"{a['system']}: {a['action']} ({a.get('status')}{', ' + str(len(a['attempts'])) + ' attempts' if a.get('attempts') else ''})" for a in v)
        elif path == "residue_probes" and v:
            v = "; ".join(f"{p.get('system')}: {p.get('result')} via {p.get('method')} at {p.get('at')}" for p in v)
        lines.append(f"| {label} | {'_(none recorded)_' if blank(v) else str(v).replace('|', '/')} |")
    lines += ["", "_Deadlines, exceptions and verification rules vary by law; check current primary authority._", ""]
    return "\n".join(lines)
