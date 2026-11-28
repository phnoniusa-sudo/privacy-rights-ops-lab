# privacy-rights-ops-lab

**Individual-rights request operations, audited as a workflow.** An offline, deterministic lab that takes a synthetic rights desk (a data map, a jurisdiction matrix, request case records and opt-out signals) and checks every case against the Appendix H workflow: intake, classification, deadlines, proportionate verification, search across systems and AI stores, exceptions, propagation, secure delivery, appeals and preference signals.

Companion code for **"AI Governance, Privacy, and U.S. Data Protection: A Practitioner's Guide to Responsible AI, Privacy Operations, and CIPP/US Readiness"** by G. Phnoni.

| Book reference | What this repo implements |
|---|---|
| Ch. 35 *Individual Rights and Request Operations* | 35.2 plain-language request recognition; 35.3 intake record and "don't reject for the channel"; 35.5 risk-based verification, over- and under-verification, authorized agents; 35.6-35.7 search plans from the data map including prompts, retrieval indexes and vendors, multiple identifiers, weak matching; 35.8 deadlines from a jurisdiction matrix, extensions, documented exceptions; 35.9 deletion and correction propagation, backups, suppression records; 35.10 secure delivery; 35.11 independent appeals; 35.12 evidence record; 35.13 metrics; 35.14 the AI support-tool access request; 35.15 failure patterns |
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

*Lumen Home Goods* is a fictional retailer with an AI support assistant, modeled on the 35.14 worked example. Its data map covers a CRM, ticket history, billing, the assistant's vendor-held prompt log, a retrieval index of ticket content, a derived profile, an ad partner, analytics, an email platform, backups and a suppression list. Six requests and one browser opt-out signal arrive across three jurisdictions.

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
| propagation | Deletion, correction and opt-out reach every copy, confirmed; backups isolated and expired by cycle; suppression record kept; no "complete" while anything's pending | 35.9; 34.6 |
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
  [FAIL] preferences     Opt-out signals applied to covered processing and consistent everywhere  (34.6; 34.7; 34.11; 34.13)
         - PREF-NOT-APPLIED S1:ad_partner: Advertising partner audience shows allowed after the signal
  ...
Metrics (35.13): 6 requests, 5 answered; on time 80.0%; median 27 days to response; denial/partial 33.3%; propagation verified 92.3%; systems missed in search: {'ai_prompts': 1, 'retrieval': 1}
Assessment: WORKFLOW GAPS  (public default: every workflow gate must pass)

Summary:
  baseline   -> WORKFLOW GAPS    (21 findings, all planted gaps detected: True)
  remediated -> WORKFLOW SOUND   (10/10 gates pass)
DEMO PASS: every lab check matched the expected outcome
Reminder: not legal advice. Rights, deadlines, verification and exceptions vary by law; check current primary authority and counsel.
```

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

## Disclaimer

Independent educational material derived from *AI Governance, Privacy, and U.S. Data Protection* (G. Phnoni). It is **not legal advice**, does not create an attorney-client relationship, and is not affiliated with or endorsed by IAPP, the California Privacy Protection Agency or any government agency. CIPP/US is a certification mark of IAPP. Laws and guidance change; consult current primary authority and qualified counsel before relying on any legal or operational conclusion.

## License

MIT, Copyright (c) 2026 Golamreza Phnoni / Phnoni LLC. See [LICENSE](LICENSE).
