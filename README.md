# privacy-rights-ops-lab

**Individual-rights request operations, audited as a workflow.** An offline, deterministic lab that takes a synthetic rights desk (a data map, a jurisdiction matrix, request case records and opt-out signals) and checks every case against the Appendix H workflow: intake, classification, deadlines, proportionate verification, search across systems and AI stores, exceptions, propagation, secure delivery, appeals and preference signals.

Companion code for **"AI Governance, Privacy, and U.S. Data Protection: A Practitioner's Guide to Responsible AI, Privacy Operations, and CIPP/US Readiness"** by G. Phnoni.

| Book reference | What this repo implements |
|---|---|
| Ch. 35 *Individual Rights and Request Operations* | 35.2 plain-language request recognition; 35.3 intake record and "don't reject for the channel"; 35.5 risk-based verification, over- and under-verification, authorized agents; 35.6-35.7 search plans from the data map including prompts, retrieval indexes and vendors, multiple identifiers, weak matching; 35.8 deadlines from a jurisdiction matrix, extensions, documented exceptions; 35.9 deletion and correction propagation, backups, suppression records, retry and fallback when a downstream system is unreachable, and post-request residue probes of AI stores and caches; 35.10 secure delivery; 35.11 independent appeals; 35.12 evidence record; 35.13 metrics; 35.14 the AI support-tool access request; 35.15 failure patterns |
| Ch. 34 *Notice, Consent, and Preference Management* | 34.6 choice propagation and failed-sync retries; 34.7 browser opt-out signals applied to covered processing without over-collection; 34.11 one consistent current preference; 34.13 failure patterns |
| Appendix H *Individual-rights request workflow* | The gate order and the evidence record |

> Sensitive components (the graded case pack with answer keys, the tuned verification policy, the quality-sampling rubric and severity triage, and program readiness thresholds) are kept in a private repository. They're available on request. This public repo runs completely without them.

## Quickstart

```bash
git clone https://github.com/phnoniusa-sudo/privacy-rights-ops-lab
cd privacy-rights-ops-lab
python -m pip install -e ".[dev]"            # stdlib-only at runtime; pytest for tests
rights-lab demo                               # baseline desk (planted gaps) vs remediated desk
rights-lab run lumen_baseline --json --out report.json
rights-lab clock lumen_baseline R4            # deadline calculation and the rule it came from
rights-lab plan lumen_baseline R1             # systems and identifiers to search
rights-lab record lumen_remediated R3         # 35.12 request record as Markdown
rights-lab classify "please stop selling my data"
python -m pytest
```

Requires Python 3.10+. No network access, no third-party runtime dependencies, deterministic output.

## The scenario

*Lumen Home Goods* is a fictional retailer with an AI support assistant, modeled on the 35.14 worked example. Its data map covers a CRM, ticket history, billing, the assistant's vendor-held prompt log, a retrieval index of ticket content, a derived profile, an ad partner, analytics, an email platform, backups and a suppression list. Six requests and one browser opt-out signal arrive across three jurisdictions. Two further scenarios add assistant conversation memory, a response cache, an embedding store and an unreachable ad partner (see *Downstream outages and AI residue*).

The jurisdiction matrix has one entry from the book: California, where 35.8 says the CPPA currently states 10 business days to confirm receipt and 45 calendar days to respond to certain requests to know, delete or correct. The book says this isn't a general U.S. deadline and should be verified against current regulations. The other entries (*ST-A*, *ST-B* and the organization's own *POLICY*) are **synthetic teaching values, not any real state's law.**

## Gates

| Gate | Checks | Book |
|---|---|---|
| intake | Receipt, channel, type, jurisdiction, owner and deadline recorded; no rejection for the channel alone | 35.3; App. H |
| classification | Recorded type matches the person's words | 35.2; 35.4 |
| deadlines | Deadline matches the matrix rule; acknowledged and answered on time; extension notice timely | 35.8 |
| verification | Proportionate level; no government ID for low-risk requests; agents show authority; opt-outs not blocked by failed verification | 35.5 |
| search | Every system holding the person's data searched, including AI and vendor stores, by every identifier; no name-only matching; vendor instructions recorded | 35.6; 35.7; 35.14 |
| decision | Denials have a real basis and scope; "a vendor stores it" isn't one; appeal instructions where an appeal exists | 35.8; 35.11 |
| propagation | Deletion, correction and opt-out reach every copy, confirmed; backups isolated and expired by cycle; suppression record kept; no "complete" while anything's pending (unreachable systems are audited by the downstream gate) | 35.9; 34.6 |
| downstream | An unreachable downstream system is retried on a logged schedule; when the retry limit is reached a named fallback (manual ticket, owner escalation or vendor escalation) and a suppression hold exist; the request stays partial and is never fulfilled or reported complete meanwhile | 35.9; 34.6 |
| ai_residue | After a fulfilled delete, correction or opt-out, every AI store and cache acted on (prompt log, output log, retrieval index, embeddings, conversation memory, cache) has a post-request probe with method, timestamp and result, and no probe found residue | 35.9; 35.14 |
| delivery | Secure channel; other people's data separated | 35.10 |
| appeals | Independent reviewer; outcome recorded | 35.11 |
| preferences | Signal applied to covered processing; one consistent current state; failed syncs retried; no extra identity data collected | 34.6; 34.7; 34.11 |

## Demo output (abridged)

```
privacy-rights-ops-lab demo: a rights-request desk audited against the Appendix H workflow (Ch. 34-35)
NOTICE: Educational lab ... Not legal advice; ... Deadlines, verification levels and exceptions in this lab are illustrative; ...

Walkthrough 1 - recognize plain-language requests (35.2):
  opt_out      <- "Please stop selling or sharing my information with advertisers."
  access       <- "Can I get a copy of what you have on me?"
  correct      <- "My mailing address is wrong."
  appeal       <- "I want to challenge your decision on my deletion request."

Walkthrough 2 - deadline from the jurisdiction matrix, not one nationwide number (35.8):
  R4 correction received 2026-10-06 in ST-B: matrix rule 'ST-B: Synthetic State B (teaching values, not any real state's law)' gives response by 2026-11-15 (internal target 2026-11-05); the desk recorded 2026-11-05 ('30-day standard applied to all requests')

== lumen_rights_desk_q4: Lumen Home Goods rights desk, Q4 sample (synthetic)
  [PASS] intake          Intake recorded with what is needed, from any reasonable channel  (35.3; App. H)
  [FAIL] classification  Request type matches the person's own words  (35.2; 35.4)
         - CLASS-MISMATCH R2: person asked for opt_out but the case was recorded as delete
  [FAIL] verification    Identity and authority verified proportionately  (35.5)
         - OVER-VERIFY R2: asked for government ID for a delete request that needs only level 2
         - AGENT-AUTH R3: agent request processed without proof of authority
  [FAIL] search          Search covers systems, vendors, derived and AI stores, by every identifier  (35.6; 35.7; 35.14)
         - SEARCH-MISSED R1:ai_prompts: AI support assistant prompt and output log (AI store) holds this person's data but wasn't searched
         - SEARCH-MISSED R1:retrieval: Retrieval index of ticket content (AI store) holds this person's data but wasn't searched
  [FAIL] propagation     Deletion, correction and opt-out reach every copy, verified  (35.9; 34.6)
         - PROP-FALSE-COMPLETE R3: person told the request was complete while ai_prompts still pending
  [FAIL] ai_residue      After the request, AI stores and caches are re-checked for the person's data, with evidence per store  (35.9; 35.14)
         - RESIDUE-NOT-PROBED R4:retrieval: Retrieval index of ticket content (index) was acted on but never re-checked for this person's data after the request
  [FAIL] preferences     Opt-out signals applied to covered processing and consistent everywhere  (34.6; 34.7; 34.11; 34.13)
         - PREF-NOT-APPLIED S1:ad_partner: Advertising partner audience shows allowed after the signal
  ...
Metrics (35.13): 6 requests, 5 answered; on time 80.0%; median 27 days to response; denial/partial 33.3%; propagation verified 92.3%; systems missed in search: {'ai_prompts': 1, 'retrieval': 1}
Downstream and AI residue: 0 actions hit an unreachable system (0 escalated); AI stores with a clear post-request probe: 0.0%
Assessment: WORKFLOW GAPS  (public default: every workflow gate must pass)

Walkthrough 4 - unreachable downstream systems and post-request AI residue probes (35.9, 35.14, 34.6):
  lumen_downstream_handled   WORKFLOW SOUND  downstream: PASS, ai_residue: PASS; findings: none
  lumen_downstream_gaps      WORKFLOW GAPS   downstream: FAIL, ai_residue: FAIL; findings: DOWN-FALSE-COMPLETE, DOWN-FALSE-FULFILLED, ... (13 findings)

Summary:
  baseline   -> WORKFLOW GAPS    (22 findings, all planted gaps detected: True)
  remediated -> WORKFLOW SOUND   (12/12 gates pass)
DEMO PASS: every lab check matched the expected outcome
Reminder: not legal advice. Rights, deadlines, verification and exceptions vary by law; check current primary authority and counsel.
```

## Downstream outages and AI residue

Two checks added after the first release, with two scenarios that extend `lumen_remediated` (`lumen_downstream_handled` and `lumen_downstream_gaps`; `rights-lab demo --verbose` prints their full gate reports).

**Unreachable downstream systems (`downstream` gate, 35.9 / 34.6).** An action can carry the status `unavailable`, `retrying` or `escalated`, an `attempts` log (`n`, `at`, `outcome`, optional `next_retry_at`) and, once the retry limit is reached, a `fallback` (`type`, named `owner`, `at`, `hold`). The policy comes from the lab default (3 attempts; fallback types `manual_ticket`, `escalate_owner`, `vendor_escalation`; a suppression `hold` for delete and opt-out) and can be overridden by a top-level `retry_policy` in the scenario or by a `retry_policy` on one system. `backoff_hours` is recorded as the documented schedule; the lab doesn't compute or enforce spacing between attempts. Findings:

| Code | Raised when |
|---|---|
| `DOWN-NO-RETRY` | a system is unavailable, retrying or escalated and no attempt is logged |
| `DOWN-LOG-INCOMPLETE` | an attempt has no timestamp or outcome |
| `DOWN-NO-FALLBACK` | the retry limit is reached, or the action is marked escalated, without a fallback type from the policy, a named owner and a date |
| `DOWN-NO-HOLD` | a delete or opt-out fallback has no suppression hold |
| `DOWN-STALLED` | retries remain but none is scheduled, or the scheduled one is before the scenario's `as_of` date |
| `DOWN-FALSE-FULFILLED` | the request is marked fulfilled while a system is unreachable (it should stay partial) |
| `DOWN-FALSE-COMPLETE` | the person was told it was complete while a system is unreachable |
| `DOWN-NO-LIMITATION` | the unreachable system isn't recorded in the request's `limitations` |

**AI residue probes (`ai_residue` gate, 35.9 / 35.14).** `memory` is a new store kind for agent or conversation memory and counts as an AI store. For a request with outcome `fulfilled` (delete, correct or opt-out), every prompt log, output log, retrieval index, embedding store, memory and cache the request acted on needs an entry in `residue_probes` (`system`, `method`, `at`, `result`, optional `evidence`). Methods are checked per store kind (for example `memory_recall_check` for memory, `vector_neighbor_check` for embeddings, `cache_key_lookup` for caches); they describe how to re-check a store, not how to attack one. If a store has several probes, the latest one decides, so a probe that found residue stops the request from counting as fulfilled until a later probe is clear. Stores covered by a documented exception (a denial with a valid basis) are skipped. Findings:

| Code | Raised when |
|---|---|
| `RESIDUE-NOT-PROBED` | an AI store or cache was acted on and has no probe |
| `RESIDUE-FOUND` | the latest probe found the person's data |
| `RESIDUE-INCONCLUSIVE` | the latest probe's result is anything other than `clear` or `residue_found` (error, timeout, blank) |
| `RESIDUE-EVIDENCE` | the latest probe has no timestamp or uses a method not recognized for that store kind |
| `RESIDUE-STALE` | the probe is dated before the action's `completed` date |

Metrics gain `downstream_unreachable_actions`, `downstream_escalated` and `ai_residue_probed_clear_pct` (share of AI stores and caches acted on in fulfilled requests whose latest probe is clean and well-formed).

Measured results, as run in this repo (`rights-lab --no-core run <scenario>`):

| Scenario | Gates passed | Findings | Unreachable actions (escalated) | AI stores with a clear probe |
|---|---|---|---|---|
| `lumen_baseline` | 2/12 | 22 | 0 (0) | 0.0% (0 of 1) |
| `lumen_remediated` | 12/12 | 0 | 0 (0) | 100.0% (2 of 2) |
| `lumen_downstream_handled` | 12/12 | 0 | 2 (1) | 100.0% (6 of 6) |
| `lumen_downstream_gaps` | 10/12 | 13 | 4 (1) | 50.0% (5 of 10) |

In `lumen_downstream_handled`, R7 shows an unreachable ad partner retried three times and then escalated to a manual ticket with a suppression hold, and the request stays *partial*; R8 shows a transient vector-store outage that recovers on the second attempt and a cache probe that found residue, was purged and re-probed clear. `lumen_downstream_gaps` plants every finding code above. The lab audits the records of these steps; it doesn't perform retries or probes against any system.

## Using it with your own data

- Scenarios are JSON in `src/privacy_rights_ops_lab/data/`. A variant can `extends` a base and apply a small `patch` (`set`, `append`, `remove` by dotted path), as `lumen_remediated.json` does.
- Add an `expect` block (gates, findings, verdict) to turn a scenario into a regression test.
- If the private core package is installed, `rights-lab` loads its verification policy, assessment and triage automatically; pass `--no-core` (or set `PROL_NO_CORE=1`) to force the public defaults.

## Limits

- Teaching lab with synthetic data. It audits **case records**, not live systems, and doesn't connect to any request tool.
- The jurisdiction matrix is illustrative. Only the California entry comes from the book, and the book says to verify it against current regulations. Synthetic entries aren't any real state's law. Build your own matrix with counsel (35.8).
- Verification levels, invalid denial bases and the request-type classifier are simple lab policies written from 35.2, 35.5 and 35.8. Real classification needs people; the classifier only shows the idea that requests arrive in plain language.
- Business days skip weekends only; holidays aren't modeled. Clocks start at receipt; the matrix can record a different start event, but the lab doesn't compute it.
- Deciding whether an exception applies is a legal judgment. The lab only checks that a basis and scope were recorded and that known-invalid reasons weren't used.

- Retry and residue checks audit what the case record says happened. They can't tell whether a probe was run well, and a clear probe shows only that the stated method found nothing, not that no copy exists anywhere. Residue is audited for `fulfilled` requests only; a `partial` request is not checked, even for stores that were confirmed.

## Disclaimer

Independent educational material derived from *AI Governance, Privacy, and U.S. Data Protection* (G. Phnoni). It is **not legal advice**, does not create an attorney-client relationship, and is not affiliated with or endorsed by IAPP, the California Privacy Protection Agency or any government agency. CIPP/US is a certification mark of IAPP. Laws and guidance change; consult current primary authority and qualified counsel before relying on any legal or operational conclusion.

## License

MIT, Copyright (c) 2026 Golamreza Phnoni / Phnoni LLC. See [LICENSE](LICENSE).
