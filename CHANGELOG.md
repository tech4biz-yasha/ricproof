# Changelog

## 0.6.0 (2026-12-07)

- Relicensed from MIT to Apache 2.0. O-RAN Software Community code is
  Apache 2.0, so a suite meant to be proposed and run alongside it should
  be too. A NOTICE file is added, and the SPDX headers, the packaging
  classifier and the citation file follow.
- The submgr snapshot tool ships as a second console command,
  `ricproof-fidelity`, promoted from
  `experiments/submgr_subscription_audit.py`. It no longer carries a lab
  address: the default base is `localhost:8080` and the runbook passes
  `--base` explicitly, so the eight command lines in the runbook changed.
- `compare()` returns the reading as a dict and `format_comparison()`
  prints it, so what a before and after snapshot pair supports can be
  asserted in a test instead of read off a terminal. `take_snapshot()`
  takes an injectable fetch for the same reason.
- `tests/test_fidelity.py` adds nineteen cases. They cover the response
  shapes submgr's audit handlers marshal, including the null body
  `get_all_e2nodes` returns when no E2 node is connected, and the four
  readings `compare()` can reach. They need no lab, so they are frozen
  copies rather than a check on upstream; the live check stays the
  runbook against a deployed RIC.
- Added CONTRIBUTING.md, GOVERNANCE.md, MAINTAINERS.md and SECURITY.md.
  GOVERNANCE.md records that a measurement beats an argument and that a
  row has to be reproducible by somebody else. SECURITY.md records that a
  finding about a measured platform goes to its own maintainers before it
  appears in a scorecard here.
- A `.mailmap` collapses the two spellings of the author's name in the
  commit history.
- CITATION.cff named version 0.2.0 while the package was at 0.5.1, and
  its `doi` and `date-released` described the archived 0.2.0 deposit
  rather than the version named above them. The Zenodo DOI now sits under
  `identifiers`, labelled as that archive.

## 0.5.1 (2026-12-05)

- Measured the case that was left open in 0.5.0 and corrected the row
  accordingly. `RMRRouteCreated` also goes false after a submgr restart where
  the node never moved and the record is still valid, so it marks a record as
  restored from SDL rather than as stale. 0.5.0 said submgr already held a
  field separating a restored record from a working one; it does not, and
  purging on that field would discard valid subscriptions.
- Confirmed P1 on the indication channel rather than on registry snapshots
  alone: with the node left running, the record survived the restart and
  indications continued across it, from 15:28:31 through to 15:44:28 against
  a restart at 15:35:31.
- A stale record does not expire. The two records from the P4 run were still
  being served more than seven days later, with no disconnect logged and the
  same gNB instance connected throughout, until they were deleted by hand.
- `experiments/submgr_row_trim.py` now reports the first and last indication
  collection times present in an xApp log, so the span the indications cover
  is readable from the artifact instead of only their count.

## 0.5.0 (2026-11-28)

- Added a third scorecard, subscription state fidelity, and the
  submgr-subscription-applied row measured on O-RAN SC ric-plt-submgr 0.10.1
  against an OCUDU gNB. Four cells: P1 retained and P2 purged are controls and
  both came back correct, P3 stale, P4 absorbed.
- P3: with submgr stopped, E2 node restarts go unnoticed, so submgr restores
  the subscription from SDL and reports the node connected while the node
  holds nothing. Reproduced three times; in the published session submgr was
  absent for 565 seconds and the node was started twice inside that window.
- P4: a fresh subscribe from the same endpoint is bound to the stale E2
  instance and reported successful, with no request reaching the node, so an
  xApp cannot recover by re-subscribing. The xApp logged zero indications
  against 300 for the same xApp and the same node beforehand.
- Characterised what a restored record carries: the node's old subscription
  response is intact, including the admitted action, which is why the merge
  test accepts the second subscribe. `RMRRouteCreated` is the one field that
  differs, false on a restored record against true on a live one.
- Recorded the recovery path: submgr's admin delete route clears the record
  after the node answers both delete requests with a subscription delete
  failure.
- Added `experiments/submgr_subscription_audit.py`,
  `experiments/submgr_row_trim.py` and `experiments/submgr-row-runbook.md`.
- Three method fixes worth carrying forward, all found by checking our own
  artifacts rather than the result: the DU log is truncated on each gNB start
  so each phase needs its own copy taken in the gap; the gNB needs
  `radio_level: warning` and `e2ap_level: debug`, or the E2 lines are either
  pushed out of a capped log or suppressed outright; and the ZMQ link needs
  the gNB and the UE restarted together or the UE will not attach.

## 0.4.0 (2026-11-28)

- Read O-RAN.WG3.TS.E2SM-CCC-R005-v08.00 and closed the three questions the
  e2-control-applied row had left open. `currentValuesOfAttributes` means the
  values in force: clause 9.2.1.8.2 gives the accepted list a Current Values
  of Attributes IE and the failed list a Requested Values of Attributes IE
  with a mandatory Cause. `ResourceType` is `PRB_DL`, `PRB_UL`, `DRB`, `RRC`
  and does not include `PRB`, in clause 8.8.1.4 and in the JSON schema. The
  outcome does require a `controlOutcomeFormat` wrapper, which the captured
  object omits.
- P3 and P5 therefore read as departures from named clauses rather than as
  open questions. The cells and the probes are unchanged, so
  `results/scorecard-control-outcome.json` keeps its measure-time version and
  date; only the spec backing is new.
- OCUDU's four-value `ResourceType` is confirmed faithful to E2SM-CCC, so it
  is no longer carried as a possible defect.
- Recorded the one question the document cannot close: E2SM-CCC defines a
  narrower `resourceType` enumeration than 3GPP TS 28.541, its own
  reference [6], which carries `PRB`.
- The example xApp finding is filed as srsran/oran-sc-ric#90, and the
  dedicated-ratio measurement is recorded on srsran/oran-sc-ric#82.

## 0.3.0 (2026-11-27)

- Second scorecard: control outcome fidelity, with its own probes P1 to P5
  and its own verdict words. It asks whether a node's report of a control
  outcome describes what it actually put in force, which the at-rest edits
  of the first scorecard do not cover.
- First row on it: e2-control-applied, measured on the OCUDU gNB at commit
  19ac0af over ZMQ, driven from the O-RAN SC near-RT RIC i-release through
  E2SM-CCC RAN function 4 style 2 O-RRMPolicyRatio. A policy the node logged
  it was skipping came back in the accepted list with the requested values
  reported as current; a value the node has no field to carry came back the
  same way; an out-of-range value was refused with no outcome emitted, which
  is correct.
- `experiments/e2_control_probe.py`, `experiments/e2_control_dedicated_probe.py`
  and `experiments/e2_outcome_reader.py`. The probes build the control
  message themselves and hand it to the xApp library's own encoder, so the
  values reach the node unclamped.
- Measured output in `results/e2-control-applied-du-log.txt` and
  `results/e2-control-applied-outcomes.txt`; cells in
  `results/scorecard-control-outcome.json`, kept separate so
  `results/scorecard.json` stays the agmi T1 to T10 file.
- Separate finding on the O-RAN SC side, recorded in the README: the stock
  CCC xApp sends two different `resourceType` values for the same structure
  in one control message, which the DU's decoder rejects.

## 0.2.0 (2026-10-27)

- Second row: nonrtric-a1pms-filestore, the O-RAN SC non-RT RIC A1 Policy
  Management Service 2.13.0 with its file store, measured against two O-RAN
  SC A1 simulators. All ten edits accepted on the service's read path after
  a restart. The walkthrough also records the near-RT RIC's view: a file
  edit, a file deletion and a forged file each became the live A1 policy
  state on the RIC after the restart (results/a1pms-walkthrough.txt,
  results/a1sim-ric1-log-excerpt.txt).
- deploy/a1pms: docker-compose, A1PMS configuration, the policy type file
  and a restart script that waits for both RICs to be AVAILABLE.
- `requests` added as a dependency.

## 0.1.0 (2026-10-27)

- First row: oran-sc-sdl, the O-RAN SC near-RT RIC Shared Data Layer via
  ricsdl 3.1.2 on Redis 7, all ten agmi at-rest edits accepted on the read
  path.
- Runner `ricproof` with `--target` and `--json`; `experiments/
  sdl_walkthrough.py` repeats the edits outside the harness.
- Tests pin the measured verdicts, the adapter lifecycle, the T6 byte
  landing, the loss-versus-refusal rule in verify(), and the ricsdl
  get()/remove() str behaviour.
- The next stores (A1PMS file store, AIMLFW model store) are documented in
  docs/rows.md with their code facts; they get a row only when measured.
