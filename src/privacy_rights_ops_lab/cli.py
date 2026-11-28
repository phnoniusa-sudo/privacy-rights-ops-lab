"""Command-line interface: ``rights-lab demo`` and friends."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .checks import GATES
from .classify import classify
from .clock import deadlines
from .common import DISCLAIMER, LabError, list_scenarios, load_scenario
from .engine import evidence_record, run_scenario, search_plan

DEMO_SCENARIOS = ["lumen_baseline", "lumen_remediated"]
DOWNSTREAM_SCENARIOS = ["lumen_downstream_handled", "lumen_downstream_gaps"]
DEMO_PHRASES = [
    "Please stop selling or sharing my information with advertisers.",
    "Can I get a copy of what you have on me?",
    "My mailing address is wrong.",
    "I want to challenge your decision on my deletion request.",
]


def _print_report(r: dict[str, Any], out=None) -> None:
    out = out or sys.stdout
    w = lambda s="": print(s, file=out)  # noqa: E731
    w(f"== {r['scenario']}: {r['title']}")
    w(f"   organization: {r['organization']} | as of {r['as_of']} | refs: {', '.join(r['book_refs'])}")
    w("")
    w("Gates (Appendix H workflow):")
    for g in r["gates"]:
        w(f"  [{g['status']:<4}] {g['id']:<15} {g['title']}  ({g['ref']})")
        for f in g["findings"]:
            w(f"         - {f['code']} {f['subject']}: {f['message']}")
    m = r["metrics"]
    w("")
    w(f"Metrics (35.13): {m['requests']} requests, {m['closed']} answered; on time {m['on_time_pct']}%;"
      f" median {m['median_days_to_response']} days to response; denial/partial {m['denial_or_partial_pct']}%;"
      f" propagation verified {m['propagation_verified_pct']}%; systems missed in search: {m['systems_missed_in_search'] or 'none'}")
    w(f"Downstream and AI residue: {m['downstream_unreachable_actions']} actions hit an unreachable system ({m['downstream_escalated']} escalated);"
      f" AI stores with a clear post-request probe: {m['ai_residue_probed_clear_pct']}%")
    if r.get("triage"):
        w(f"Core triage: {r['triage'].get('summary', '')}")
    if r["expectations"]:
        met = sum(1 for e in r["expectations"] if e["ok"])
        w(f"Lab expectations: {met}/{len(r['expectations'])} observed")
        for e in r["expectations"]:
            if not e["ok"]:
                w(f"  MISMATCH {e['check']}: expected {e['expected']}, observed {e['observed']}")
    a = r["assessment"]
    w(f"Assessment: {a['verdict']}  ({a['method']})")
    w(f"{r['scenario']}: gates {r['gates_passed']}/{len(r['gates'])} pass; findings {len(r['findings'])};"
      f" expectations {'met' if r['expectations_met'] else 'NOT met'}")
    w("")


def cmd_demo(args) -> int:
    print("privacy-rights-ops-lab demo: a rights-request desk audited against the Appendix H workflow (Ch. 34-35)")
    print("NOTICE: " + DISCLAIMER)
    print()
    print("Walkthrough 1 - recognize plain-language requests (35.2):")
    for ph in DEMO_PHRASES:
        print(f"  {classify(ph) or 'unclear':<12} <- \"{ph}\"")
    base = load_scenario(DEMO_SCENARIOS[0])
    r4 = next(r for r in base["requests"] if r["id"] == "R4")
    c = deadlines(base["matrix"], r4, base.get("internal_sla_fraction"))
    print()
    print("Walkthrough 2 - deadline from the jurisdiction matrix, not one nationwide number (35.8):")
    print(f"  R4 correction received {c['received']} in {c['jurisdiction']}: matrix rule '{c['rule_source']}' gives response by {c['response']}"
          f" (internal target {c['internal_target']}); the desk recorded {r4['intake']['deadline_recorded']['response']}"
          f" ('{r4['intake']['deadline_recorded'].get('note', '')}')")
    plan = search_plan(base, "R1")
    print()
    print("Walkthrough 3 - search plan from the data map for R1, an access request touching the AI assistant (35.6, 35.7, 35.14):")
    for s in plan["systems"]:
        print(f"  - {s['system']:<11} {s['name']}{'  [AI store]' if s['ai'] else ''}{'  [vendor: ' + s['vendor'] + ']' if s['vendor'] else ''}")
    print(f"  identifiers to search: {len(plan['identifiers'])} (more than one email on file)")
    print()
    reports = [run_scenario(load_scenario(n), use_core=not args.no_core) for n in DEMO_SCENARIOS]
    for r in reports:
        _print_report(r)
    ok = all(r["expectations_met"] for r in reports)
    down = [run_scenario(load_scenario(n), use_core=not args.no_core) for n in DOWNSTREAM_SCENARIOS]
    print("Walkthrough 4 - unreachable downstream systems and post-request AI residue probes (35.9, 35.14, 34.6):")
    for r in down:
        codes = sorted({f["code"] for f in r["findings"]})
        print(f"  {r['scenario']:<26} {r['assessment']['verdict']:<15} downstream: {next(g['status'] for g in r['gates'] if g['id'] == 'downstream')}, "
              f"ai_residue: {next(g['status'] for g in r['gates'] if g['id'] == 'ai_residue')}; findings: {', '.join(codes) or 'none'}")
        if args.verbose:
            _print_report(r)
    print()
    ok = ok and all(r["expectations_met"] for r in down)
    b, f = reports
    print("Summary:")
    print(f"  baseline   -> {b['assessment']['verdict']:<16} ({len(b['findings'])} findings, all planted gaps detected: {b['expectations_met']})")
    print(f"  remediated -> {f['assessment']['verdict']:<16} ({f['gates_passed']}/{len(f['gates'])} gates pass)")
    print(f"  core plug-in loaded: {b['core']}")
    print(f"DEMO {'PASS' if ok else 'FAIL'}: every lab check {'matched' if ok else 'did NOT match'} the expected outcome")
    print("Reminder: not legal advice. Rights, deadlines, verification and exceptions vary by law; check current primary authority and counsel.")
    return 0 if ok else 1


def cmd_run(args) -> int:
    r = run_scenario(load_scenario(args.scenario), use_core=not args.no_core)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(r, fh, indent=2)
    if args.json:
        print(json.dumps(r, indent=2))
    else:
        print("NOTICE: " + DISCLAIMER)
        _print_report(r)
    return 0 if r["expectations_met"] else 1


def cmd_clock(args) -> int:
    sc = load_scenario(args.scenario)
    reqs = [r for r in sc["requests"] if args.request in (None, r["id"])]
    if not reqs:
        raise LabError(f"unknown request {args.request!r}")
    for r in reqs:
        print(json.dumps(deadlines(sc["matrix"], r, sc.get("internal_sla_fraction"))))
    return 0


def cmd_plan(args) -> int:
    print(json.dumps(search_plan(load_scenario(args.scenario), args.request), indent=2))
    return 0


def cmd_record(args) -> int:
    md = evidence_record(load_scenario(args.scenario), args.request)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(md)
        print(f"wrote {args.out}")
    else:
        print(md)
    return 0


def cmd_classify(args) -> int:
    print(classify(args.text) or "unclear")
    return 0


def cmd_list(args) -> int:
    for n in list_scenarios():
        print(n)
    return 0


def cmd_gates(args) -> int:
    for fn in GATES:
        g = fn({"requests": [], "people": {}, "preferences": {}, "as_of": "2026-01-01"}, {"systems": {}, "deadlines": {}, "verification_policy": {}})
        print(f"{g.id:<15} {g.title}  ({g.ref})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="rights-lab", description="Individual-rights operations lab (educational; not legal advice)")
    p.add_argument("--no-core", action="store_true", help="ignore the private core plug-in even if installed")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="audit the baseline and remediated rights desk, then the downstream-unavailable and AI-residue scenarios")
    d.add_argument("--verbose", action="store_true", help="print the full gate report for the downstream scenarios too")
    r = sub.add_parser("run", help="run all gates on a scenario name or JSON path")
    r.add_argument("scenario")
    r.add_argument("--json", action="store_true")
    r.add_argument("--out")
    c = sub.add_parser("clock", help="deadline calculation from the matrix (35.8)")
    c.add_argument("scenario")
    c.add_argument("request", nargs="?")
    pl = sub.add_parser("plan", help="search plan from the data map (35.6)")
    pl.add_argument("scenario")
    pl.add_argument("request")
    rc = sub.add_parser("record", help="35.12 request record as Markdown")
    rc.add_argument("scenario")
    rc.add_argument("request")
    rc.add_argument("--out")
    cl = sub.add_parser("classify", help="classify a plain-language request (35.2)")
    cl.add_argument("text")
    sub.add_parser("list", help="list bundled scenarios")
    sub.add_parser("gates", help="list the gates and book references")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"demo": cmd_demo, "run": cmd_run, "clock": cmd_clock, "plan": cmd_plan, "record": cmd_record,
                "classify": cmd_classify, "list": cmd_list, "gates": cmd_gates}
    try:
        return handlers[args.cmd](args)
    except LabError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
