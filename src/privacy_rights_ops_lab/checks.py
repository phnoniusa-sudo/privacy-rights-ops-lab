"""Workflow gates for a rights-request desk (Ch. 35, Ch. 34.6-34.11, Appendix H).

Each gate audits the case records in a scenario against one stage of the
Appendix H workflow and returns findings with a book reference.  A gate is
``n/a`` when no record reaches that stage.
"""

from __future__ import annotations

from typing import Any, Callable

from .classify import classify
from .clock import parse_day
from .common import Finding, Gate, blank, get_path
from .schema import (ACCESS_CATEGORIES_LEVEL, AI_KINDS, DEFAULT_RETRY_POLICY, DOWNSTREAM_STATUSES, INVALID_DENIAL_BASES,
                     RESIDUE_KINDS, RESIDUE_PROBE_METHODS, SECURE_DELIVERY, SENSITIVE_LEVEL, VERIFICATION_METHOD_LEVEL)

DISCLOSE_OR_CHANGE = {"access", "portability", "correct", "delete"}
SEARCH_TYPES = {"access", "portability", "correct", "delete"}
PROPAGATION_TYPES = ("delete", "correct", "opt_out")


def _f(gate: Gate, code: str, subject: str, msg: str, ref: str, sev: str = "medium") -> None:
    gate.findings.append(Finding(code, subject, msg, ref, sev))


def _records(sc: dict[str, Any], req: dict[str, Any]) -> list[str]:
    person = sc["people"].get(req.get("requester", {}).get("subject", ""), {})
    return list(person.get("records", []))


# ---- G1 intake -----------------------------------------------------------
def gate_intake(sc, ctx) -> Gate:
    g = Gate("intake", "Intake recorded with what is needed, from any reasonable channel", "35.3; App. H")
    for r in sc["requests"]:
        g.checked += 1
        need = {"received": r.get("received"), "channel": r.get("channel"), "type": r.get("recorded_type"),
                "jurisdiction": r.get("jurisdiction"), "owner": get_path(r, "intake.owner") if r.get("intake") else None,
                "deadline": (r.get("intake") or {}).get("deadline_recorded")}
        missing = [k for k, v in need.items() if blank(v)]
        if missing:
            _f(g, "INTAKE-FIELD", r["id"], f"intake record missing {', '.join(missing)}", "35.3; 35.12")
        dec = r.get("decision") or {}
        if dec.get("outcome") == "rejected" and any(d.get("basis") == "wrong_channel" for d in dec.get("denials", [])):
            _f(g, "INTAKE-CHANNEL", r["id"], f"rejected because it arrived by {r.get('channel')}; a request that clearly invokes a right shouldn't be rejected for the channel alone", "35.3", "high")
    return g


# ---- G2 classification ----------------------------------------------------
def gate_classification(sc, ctx) -> Gate:
    g = Gate("classification", "Request type matches the person's own words", "35.2; 35.4")
    for r in sc["requests"]:
        if not r.get("text"):
            continue
        g.checked += 1
        got = classify(r["text"])
        if got is None:
            _f(g, "CLASS-UNCLEAR", r["id"], "the wording doesn't map to a request type; record a clarification", "35.4", "low")
        elif got != r.get("recorded_type"):
            _f(g, "CLASS-MISMATCH", r["id"], f"person asked for {got} but the case was recorded as {r.get('recorded_type')}", "35.2", "high")
    return g


# ---- G3 deadlines ---------------------------------------------------------
def gate_deadlines(sc, ctx) -> Gate:
    g = Gate("deadlines", "Deadlines from the jurisdiction matrix; acknowledged and answered on time", "35.8")
    for r in sc["requests"]:
        g.checked += 1
        d = ctx["deadlines"][r["id"]]
        if d["rule_source"] == "no matrix rule":
            _f(g, "DEADLINE-NO-RULE", r["id"], f"no matrix entry for {r.get('jurisdiction')}/{r.get('recorded_type')} and no organization policy; don't fall back to one nationwide number", "35.8", "high")
            continue
        rec = (r.get("intake") or {}).get("deadline_recorded") or {}
        if d["response"] and rec.get("response") != d["response"]:
            _f(g, "DEADLINE-CALC", r["id"], f"recorded response deadline {rec.get('response')} but the matrix rule ({d['rule_source']}) gives {d['response']}", "35.8", "high")
        if d["ack"]:
            ack = r.get("acknowledged")
            if not ack or parse_day(ack) > parse_day(d["ack"]):
                _f(g, "ACK-LATE", r["id"], f"acknowledged {ack or 'never'}; due by {d['ack']}", "35.8")
        delivered = (r.get("delivery") or {}).get("date")
        if d["response"] and delivered and parse_day(delivered) > parse_day(d["response"]):
            ext = r.get("extension") or {}
            timely = ext.get("notice_sent") and parse_day(ext["notice_sent"]) <= parse_day(d["response"]) and ext.get("reason")
            if not timely:
                _f(g, "DEADLINE-MISSED", r["id"], f"answered {delivered} after the {d['response']} deadline with no timely extension notice and reason", "35.8; 35.10", "high")
            elif d["extension_days"] is not None:
                from datetime import timedelta
                limit = parse_day(d["response"]) + timedelta(days=int(d["extension_days"]))
                if parse_day(delivered) > limit:
                    _f(g, "DEADLINE-MISSED", r["id"], f"answered {delivered}, after the extended deadline {limit}", "35.8", "high")
        elif d["response"] and not delivered and parse_day(sc["as_of"]) > parse_day(d["response"]):
            _f(g, "DEADLINE-MISSED", r["id"], f"still open on {sc['as_of']}; deadline was {d['response']}", "35.8", "high")
    return g


# ---- G4 verification ------------------------------------------------------
def required_level(req: dict[str, Any], policy: dict[str, int]) -> int:
    rtype = req.get("recorded_type", "")
    if req.get("sensitive"):
        return SENSITIVE_LEVEL
    if rtype == "access" and req.get("scope") == "categories":
        return ACCESS_CATEGORIES_LEVEL
    return policy.get(rtype, 2)


def gate_verification(sc, ctx) -> Gate:
    g = Gate("verification", "Identity and authority verified proportionately", "35.5")
    for r in sc["requests"]:
        v = r.get("verification")
        if v is None:
            continue
        g.checked += 1
        need = required_level(r, ctx["verification_policy"])
        method = v.get("method", "none")
        got = VERIFICATION_METHOD_LEVEL.get(method, 0)
        outcome = (r.get("decision") or {}).get("outcome")
        if method == "gov_id" and need < SENSITIVE_LEVEL:
            _f(g, "OVER-VERIFY", r["id"], f"asked for government ID for a {r.get('recorded_type')} request that needs only level {need}", "35.5; 35.15", "medium")
        if outcome in ("fulfilled", "partial") and r.get("recorded_type") in DISCLOSE_OR_CHANGE and got < need:
            _f(g, "UNDER-VERIFY", r["id"], f"data disclosed or changed after {method} (level {got}); level {need} needed", "35.5; 35.15", "high")
        if r.get("requester", {}).get("type") in ("agent", "parent") and not r["requester"].get("authority_proof"):
            _f(g, "AGENT-AUTH", r["id"], f"{r['requester']['type']} request processed without proof of authority", "35.5", "high")
        if v.get("outcome") == "failed" and r.get("recorded_type") in ("opt_out", "consent_withdrawal") and outcome != "fulfilled":
            _f(g, "VERIFY-BLOCKS-OPTOUT", r["id"], "an opt-out that doesn't depend on identity was refused for failed verification", "35.5", "medium")
        if v.get("outcome") == "failed" and not v.get("explained"):
            _f(g, "VERIFY-NO-EXPLANATION", r["id"], "verification failed with no explanation of what is needed and why", "35.5", "low")
    return g


# ---- G5 search ------------------------------------------------------------
def gate_search(sc, ctx) -> Gate:
    g = Gate("search", "Search covers systems, vendors, derived and AI stores, by every identifier", "35.6; 35.7; 35.14")
    systems = ctx["systems"]
    for r in sc["requests"]:
        if r.get("recorded_type") not in SEARCH_TYPES or (r.get("decision") or {}).get("outcome") == "rejected":
            continue
        g.checked += 1
        s = r.get("search") or {}
        searched = set(s.get("systems_searched", []))
        for sid in _records(sc, r):
            sysm = systems.get(sid, {})
            if sysm.get("kind") == "suppression":
                continue
            if sid not in searched:
                ai = sysm.get("kind") in AI_KINDS
                why = "AI store" if ai else ("vendor-held" if sysm.get("vendor") else sysm.get("kind", "system"))
                _f(g, "SEARCH-MISSED", f"{r['id']}:{sid}", f"{sysm.get('name', sid)} ({why}) holds this person's data but wasn't searched", "35.6; 35.7", "high" if ai or sysm.get("vendor") else "medium")
        person = sc["people"].get(r.get("requester", {}).get("subject", ""), {})
        known = {v for vals in person.get("identifiers", {}).values() for v in (vals if isinstance(vals, list) else [vals])}
        used = set(s.get("identifiers_used", []))
        unused = sorted(known - used)
        if unused:
            _f(g, "SEARCH-ID", r["id"], f"searched by {len(used)} of {len(known)} known identifiers; people appear under more than one", "35.6", "medium")
        if s.get("match_rule") == "name_only":
            _f(g, "WEAK-MATCH", r["id"], "records matched by name alone; use safe matching rules", "35.6", "medium")
        contacted = {v.get("system"): v for v in s.get("vendors_contacted", [])}
        for sid in searched:
            if systems.get(sid, {}).get("vendor") and not (contacted.get(sid) or {}).get("sent"):
                _f(g, "VENDOR-UNRECORDED", f"{r['id']}:{sid}", "vendor search has no record of when the instruction was sent", "35.6; 35.12", "low")
    return g


# ---- G6 decision ----------------------------------------------------------
def gate_decision(sc, ctx) -> Gate:
    g = Gate("decision", "Exceptions applied narrowly, with basis, scope and appeal instructions", "35.8; 35.11")
    for r in sc["requests"]:
        dec = r.get("decision") or {}
        denials = dec.get("denials", [])
        if not denials:
            continue
        g.checked += 1
        for i, d in enumerate(denials, 1):
            subj = f"{r['id']}#{i}"
            if blank(d.get("basis")) or d.get("basis") in INVALID_DENIAL_BASES:
                _f(g, "DENIAL-BASIS", subj, f"denial basis {d.get('basis') or 'missing'!r} isn't a documented exception", "35.8; 35.15", "high")
            if blank(d.get("scope")):
                _f(g, "DENIAL-SCOPE", subj, "denial isn't limited to the affected information or action", "35.8", "medium")
        if ctx["deadlines"][r["id"]].get("appeal") and not dec.get("appeal_instructions"):
            _f(g, "APPEAL-INSTRUCTIONS", r["id"], "denial sent without appeal instructions although the matrix provides an appeal", "35.11", "high")
    return g


# ---- G7 propagation -------------------------------------------------------
def _targets(sc: dict[str, Any], r: dict[str, Any], systems: dict[str, Any]) -> list[str]:
    """Systems a delete, correction or opt-out has to reach for this person."""
    rtype = r.get("recorded_type")
    recs = _records(sc, r)
    if rtype == "delete":
        return [s for s in recs if systems.get(s, {}).get("kind") != "suppression"]
    if rtype == "correct":
        return [s for s in recs if r.get("field") in systems.get(s, {}).get("fields", [])]
    return [s for s in recs if "sale_share" in systems.get(s, {}).get("processes", [])]


def _held(r: dict[str, Any]) -> set[Any]:
    return {d.get("system") for d in (r.get("decision") or {}).get("denials", []) if d.get("basis") and d.get("basis") not in INVALID_DENIAL_BASES}


def gate_propagation(sc, ctx) -> Gate:
    g = Gate("propagation", "Deletion, correction and opt-out reach every copy, verified", "35.9; 34.6")
    systems = ctx["systems"]
    for r in sc["requests"]:
        rtype = r.get("recorded_type")
        dec = r.get("decision") or {}
        if rtype not in PROPAGATION_TYPES or dec.get("outcome") not in ("fulfilled", "partial"):
            continue
        g.checked += 1
        acts = {a["system"]: a for a in r.get("actions", [])}
        held = _held(r)
        targets = _targets(sc, r, systems)
        pending = []
        for sid in targets:
            if sid in held:
                continue
            a = acts.get(sid)
            kind = systems.get(sid, {}).get("kind")
            if a is None:
                _f(g, "PROP-MISSED", f"{r['id']}:{sid}", f"no {rtype} action sent to {systems.get(sid, {}).get('name', sid)}", "35.9; 35.15", "high")
            elif kind == "backup" and rtype == "delete":
                if a.get("action") != "expire_by_cycle" or not a.get("isolated"):
                    _f(g, "PROP-BACKUP", f"{r['id']}:{sid}", "backup copy has no documented isolation and expiry through the normal cycle", "35.9", "medium")
            elif a.get("status") in DOWNSTREAM_STATUSES:
                continue  # unreachable system: retry, fallback and "not complete" are audited by the downstream gate
            elif a.get("status") != "confirmed":
                pending.append(sid)
                _f(g, "PROP-UNVERIFIED", f"{r['id']}:{sid}", f"{rtype} at {systems.get(sid, {}).get('name', sid)} is {a.get('status')}, not confirmed", "35.9", "medium")
        if pending and dec.get("reported_complete"):
            _f(g, "PROP-FALSE-COMPLETE", r["id"], f"person told the request was complete while {', '.join(pending)} still pending", "35.9; 35.10", "high")
        if rtype in ("delete", "opt_out"):
            sup = [s for s, sy in systems.items() if sy.get("kind") == "suppression"]
            if sup and not any(s in acts for s in sup):
                _f(g, "PROP-SUPPRESSION", r["id"], "no limited suppression record kept, so re-collection or renewed processing isn't prevented", "35.9; 34.11", "medium")
    return g


# ---- G7b downstream unavailable ---------------------------------------------
def retry_policy(sc: dict[str, Any], system: dict[str, Any]) -> dict[str, Any]:
    """Lab default, overridden by the scenario's ``retry_policy``, then by the system's own."""
    pol = dict(DEFAULT_RETRY_POLICY)
    pol.update(sc.get("retry_policy") or {})
    pol.update(system.get("retry_policy") or {})
    return pol


def gate_downstream(sc, ctx) -> Gate:
    g = Gate("downstream", "Unreachable downstream systems are retried on a schedule, then escalated; the request never reads as complete", "35.9; 34.6")
    systems = ctx["systems"]
    for r in sc["requests"]:
        rtype = r.get("recorded_type")
        dec = r.get("decision") or {}
        if rtype not in PROPAGATION_TYPES or not (r.get("actions") or dec.get("outcome") in ("fulfilled", "partial")):
            continue
        g.checked += 1
        open_systems = []
        for a in r.get("actions", []):
            if a.get("status") not in DOWNSTREAM_STATUSES:
                continue
            sid = a["system"]
            open_systems.append(sid)
            subj = f"{r['id']}:{sid}"
            name = systems.get(sid, {}).get("name", sid)
            pol = retry_policy(sc, systems.get(sid, {}))
            attempts = a.get("attempts") or []
            if not attempts:
                _f(g, "DOWN-NO-RETRY", subj, f"{name} is {a['status']} but no retry attempt is logged", "35.9; 34.6", "high")
            if any(blank(t.get("at")) or blank(t.get("outcome")) for t in attempts):
                _f(g, "DOWN-LOG-INCOMPLETE", subj, f"an attempt at {name} is missing its timestamp or outcome", "35.12", "low")
            exhausted = len(attempts) >= int(pol["max_attempts"])
            fb = a.get("fallback") or {}
            if exhausted or a["status"] == "escalated":
                if fb.get("type") not in pol["fallback_types"] or blank(fb.get("owner")) or blank(fb.get("at")):
                    why = "after the retry limit was reached" if exhausted else "marked escalated"
                    _f(g, "DOWN-NO-FALLBACK", subj, f"{name} {why} with no defined fallback (type, named owner and date)", "35.9; 34.6", "high")
                elif rtype in pol["hold_required_for"] and not fb.get("hold"):
                    _f(g, "DOWN-NO-HOLD", subj, f"fallback for {name} has no suppression hold, so the person's data could be reprocessed while it is unreachable", "35.9; 34.11", "medium")
            elif attempts:
                nxt = attempts[-1].get("next_retry_at")
                if blank(nxt) or parse_day(nxt) < parse_day(sc["as_of"]):
                    _f(g, "DOWN-STALLED", subj, f"{name} has retries left but no upcoming retry is scheduled", "34.6", "medium")
        if open_systems:
            if dec.get("outcome") == "fulfilled":
                _f(g, "DOWN-FALSE-FULFILLED", r["id"], f"request marked fulfilled while {', '.join(open_systems)} unreachable; it should stay partial", "35.9; 35.10", "high")
            if dec.get("reported_complete"):
                _f(g, "DOWN-FALSE-COMPLETE", r["id"], f"person told the request was complete while {', '.join(open_systems)} unreachable", "35.9; 35.10", "high")
            if blank(r.get("limitations")):
                _f(g, "DOWN-NO-LIMITATION", r["id"], "the unreachable system isn't recorded as an unresolved limitation", "35.12", "low")
    return g


# ---- G7c AI residue ---------------------------------------------------------
def residue_state(kind: str, probes: list[dict[str, Any]] | None, action: dict[str, Any] | None) -> tuple[dict[str, Any] | None, str | None]:
    """Judge the post-request probes of one store: the latest probe decides.  Returns (probe, finding code) or (probe, None) when clean."""
    if not probes:
        return None, "RESIDUE-NOT-PROBED"
    p = sorted(probes, key=lambda x: str(x.get("at")))[-1]
    if blank(p.get("at")) or p.get("method") not in RESIDUE_PROBE_METHODS.get(kind, ()):
        return p, "RESIDUE-EVIDENCE"
    done = (action or {}).get("completed")
    if done and parse_day(p["at"]) < parse_day(done):
        return p, "RESIDUE-STALE"
    if p.get("result") == "residue_found":
        return p, "RESIDUE-FOUND"
    if p.get("result") != "clear":
        return p, "RESIDUE-INCONCLUSIVE"
    return p, None


def gate_ai_residue(sc, ctx) -> Gate:
    g = Gate("ai_residue", "After the request, AI stores and caches are re-checked for the person's data, with evidence per store", "35.9; 35.14")
    systems = ctx["systems"]
    for r in sc["requests"]:
        if r.get("recorded_type") not in PROPAGATION_TYPES or (r.get("decision") or {}).get("outcome") != "fulfilled":
            continue
        g.checked += 1
        probes: dict[Any, list[dict[str, Any]]] = {}
        for p in r.get("residue_probes", []):
            probes.setdefault(p.get("system"), []).append(p)
        acts = {a["system"]: a for a in r.get("actions", [])}
        held = _held(r)
        for sid in _targets(sc, r, systems):
            kind = systems.get(sid, {}).get("kind")
            if kind not in RESIDUE_KINDS or sid in held:
                continue
            subj = f"{r['id']}:{sid}"
            name = systems.get(sid, {}).get("name", sid)
            p, code = residue_state(kind, probes.get(sid), acts.get(sid))
            if code == "RESIDUE-NOT-PROBED":
                _f(g, code, subj, f"{name} ({kind}) was acted on but never re-checked for this person's data after the request", "35.9; 35.14", "high")
            elif code == "RESIDUE-EVIDENCE":
                _f(g, code, subj, f"probe of {name} needs a timestamp and a method recognized for a {kind} store", "35.12", "medium")
            elif code == "RESIDUE-STALE":
                _f(g, code, subj, f"probe of {name} ({p['at']}) predates the action's completion ({acts[sid]['completed']})", "35.9", "medium")
            elif code == "RESIDUE-FOUND":
                _f(g, code, subj, f"{name} still returned this person's data after the request ({p.get('method')})", "35.9; 35.14", "high")
            elif code == "RESIDUE-INCONCLUSIVE":
                _f(g, code, subj, f"probe of {name} returned {p.get('result') or 'no result'}; re-run it before calling the request fulfilled", "35.9", "medium")
    return g


# ---- G8 delivery ----------------------------------------------------------
def gate_delivery(sc, ctx) -> Gate:
    g = Gate("delivery", "Response delivered securely, third-party data separated", "35.10")
    for r in sc["requests"]:
        dl = r.get("delivery")
        if not dl:
            continue
        g.checked += 1
        if dl.get("method") not in SECURE_DELIVERY:
            _f(g, "DELIVERY-UNSECURE", r["id"], f"response sent by {dl.get('method')}", "35.10; 35.15", "high")
        if r.get("recorded_type") in ("access", "portability") and not dl.get("third_party_separated"):
            _f(g, "DELIVERY-THIRD-PARTY", r["id"], "response not checked for other people's information", "35.10; 35.14", "high")
    return g


# ---- G9 appeals -----------------------------------------------------------
def gate_appeals(sc, ctx) -> Gate:
    g = Gate("appeals", "Appeals reviewed independently, with a recorded outcome", "35.11")
    for r in sc["requests"]:
        ap = r.get("appeal")
        if not ap:
            continue
        g.checked += 1
        if ap.get("reviewer") and ap.get("reviewer") == (r.get("decision") or {}).get("decided_by"):
            _f(g, "APPEAL-INDEPENDENCE", r["id"], "the appeal was reviewed by the person who made the original decision", "35.11", "medium")
        if blank(ap.get("outcome")) or blank(ap.get("decided")):
            _f(g, "APPEAL-OPEN", r["id"], "appeal has no recorded outcome or decision date", "35.11; 35.12", "medium")
    return g


# ---- G10 preference signals ------------------------------------------------
def gate_preferences(sc, ctx) -> Gate:
    g = Gate("preferences", "Opt-out signals applied to covered processing and consistent everywhere", "34.6; 34.7; 34.11; 34.13")
    prefs = sc.get("preferences") or {}
    systems = ctx["systems"]
    state = prefs.get("state", {})
    for sig in prefs.get("signals", []):
        g.checked += 1
        subj = sig.get("subject")
        covered = [s for s, sy in systems.items() if set(sig.get("covers", [])) & set(sy.get("processes", []))]
        for sid in covered:
            st = state.get(sid, {}).get(subj or sig.get("browser_id"))
            if st != "opted_out":
                _f(g, "PREF-NOT-APPLIED", f"{sig['id']}:{sid}", f"{systems[sid].get('name', sid)} shows {st or 'no record'} after the signal", "34.7; 34.13", "high")
        extra = sorted(set(sig.get("collected", [])) - {"browser_id", "signal", "timestamp"})
        if extra:
            _f(g, "PREF-OVERCOLLECT", sig["id"], f"collected {', '.join(extra)} just to apply the signal", "34.7; 34.13", "medium")
    seen: dict[str, set[str]] = {}
    for sid, rows in state.items():
        for who, st in rows.items():
            seen.setdefault(who, set()).add(st)
    for who, sts in sorted(seen.items()):
        if len(sts) > 1:
            _f(g, "PREF-CONFLICT", who, f"systems disagree about the current preference: {sorted(sts)}", "34.11; 34.13", "medium")
    for ev in prefs.get("events", []):
        g.checked += 1
        if ev.get("status") == "failed" and not ev.get("retried"):
            _f(g, "PREF-SYNC", f"{ev.get('id')}:{ev.get('system')}", "failed preference sync wasn't retried or escalated", "34.6", "medium")
    return g


GATES: list[Callable[[dict[str, Any], dict[str, Any]], Gate]] = [
    gate_intake, gate_classification, gate_deadlines, gate_verification, gate_search,
    gate_decision, gate_propagation, gate_downstream, gate_ai_residue, gate_delivery, gate_appeals, gate_preferences,
]
