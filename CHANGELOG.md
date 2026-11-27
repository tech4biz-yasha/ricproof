# Changelog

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
