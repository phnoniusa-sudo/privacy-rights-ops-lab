# Design outline

**Status: implemented (v0.1.0).** Public showcase: workflow gates, deadline clock, classifier, search planner, evidence record, metrics, CLI and tests. The private core adds a graded case pack, a tuned verification policy, quality-sampling scoring and triage.

## Purpose

A lab for individual-rights request (DSAR) and notice/consent preference workflows: intake, clocks, identity checks, search across systems, delivery, appeals, and audit trails.

## Source

*AI Governance, Privacy, and U.S. Data Protection (G. Phnoni)*: Chapters 34 and 35; Appendix H.

## Modules

| Module | Role | Book |
|---|---|---|
| `schema.py` | Request types, classifier cues, verification levels, secure delivery methods, store kinds (incl. `memory`), retry policy defaults, residue probe methods, evidence fields | 35.2, 35.5, 35.9, 35.10, 35.12 |
| `classify.py` | Plain-language request recognition | 35.2 |
| `clock.py` | Matrix-based deadlines, business days, internal targets | 35.4, 35.8 |
| `checks.py` | Twelve workflow gates (adds `downstream` and `ai_residue`) | 35.3-35.11, 34.6-34.11 |
| `engine.py` | Runs, expectations, 35.13 metrics, 35.6 search plan, 35.12 evidence record | 35.6, 35.12, 35.13 |
| `plugins.py` | Optional private-core hook | - |
| `cli.py` | `rights-lab demo/run/clock/plan/record/classify/list/gates` | - |

## Disclaimer

Educational material only. Not legal advice. Not affiliated with IAPP. Consult current primary authority and qualified counsel before use in a real organization.
