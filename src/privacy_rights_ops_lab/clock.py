"""35.8: deadlines come from a jurisdiction and sector matrix, never from one
nationwide number.  Calculations are preserved with the rule used.

Business days skip Saturdays and Sundays only; public holidays aren't
modeled.  The clock starts on the receipt date; some laws start it at a
different event (for example receipt of a verifiable request), which the
matrix entry can record in ``clock_starts``.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from .common import LabError


def parse_day(value: str) -> date:
    try:
        return datetime.fromisoformat(value).date() if "T" in value else date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise LabError(f"not an ISO date: {value!r}") from exc


def add_business_days(start: date, n: int) -> date:
    d = start
    while n > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def rule_for(matrix: dict[str, Any], jurisdiction: str | None, rtype: str) -> tuple[dict[str, Any] | None, str]:
    """Return (rule, source).  Falls back to the organization's POLICY entry, which
    must be explicit; there is no built-in default."""
    entry = matrix.get(jurisdiction or "", {})
    if rtype in entry.get("request_types", {}):
        return entry["request_types"][rtype], f"{jurisdiction}: {entry.get('label', jurisdiction)}"
    pol = matrix.get("POLICY", {})
    if rtype in pol.get("request_types", {}):
        return pol["request_types"][rtype], f"POLICY: {pol.get('label', 'organization policy')}"
    return None, "no matrix rule"


def deadlines(matrix: dict[str, Any], req: dict[str, Any], sla_fraction: float | None = None) -> dict[str, Any]:
    rtype = req.get("recorded_type") or ""
    rule, source = rule_for(matrix, req.get("jurisdiction"), rtype)
    received = parse_day(req["received"])
    out: dict[str, Any] = {"request": req.get("id"), "type": rtype, "jurisdiction": req.get("jurisdiction"),
                           "received": received.isoformat(), "rule_source": source, "ack": None, "response": None,
                           "extension_days": None, "appeal": None, "internal_target": None}
    if rule is None:
        return out
    if rule.get("ack_business_days") is not None:
        out["ack"] = add_business_days(received, int(rule["ack_business_days"])).isoformat()
    if rule.get("response_calendar_days") is not None:
        days = int(rule["response_calendar_days"])
        out["response"] = (received + timedelta(days=days)).isoformat()
        if sla_fraction:
            out["internal_target"] = (received + timedelta(days=int(days * sla_fraction))).isoformat()
    out["extension_days"] = rule.get("extension_calendar_days")
    out["appeal"] = bool(rule.get("appeal"))
    out["clock_starts"] = rule.get("clock_starts", "receipt")
    return out
