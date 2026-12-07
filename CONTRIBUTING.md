# Contributing to ricproof

ricproof measures what a RIC control loop can prove about itself. A
contribution here is a measurement, not an opinion, so most of this file
is about what a row has to carry before it can go in the scorecard.

## What a contribution looks like

There are three useful kinds.

A new row. That means an adapter under `ricproof/adapters/` for a
component someone can deploy and re-run, plus a test that pins the
verdicts the adapter produced on a named release of that component. A
row without a reproducible deployment is not a row.

A re-measurement. Platforms change. If a release moves a cell from
VULNERABLE to something else, send the new measurement, the release it
came from, and the date you took it. The old cell stays in the history
rather than being quietly overwritten.

A fix to the tooling. Parsing, the runner, the fidelity tool, the
runbooks. These are ordinary code changes.

## Running it

```
pip install -e .
pip install "agent-memory-integrity @ git+https://github.com/tech4biz-yasha/agent-memory-integrity"
ruff check .
pytest -q
```

Tests that need a live platform skip themselves unless the environment
variables are set, so a plain `pytest -q` runs clean on any machine. The
Redis-backed row runs in CI; see `.github/workflows/ci.yml` for the
versions it pins.

Before sending anything, both of these have to pass:

```
ruff check .
pytest -q
```

## Adding an adapter row

An adapter wraps one storage or control surface so the agmi edits can be
applied to it. Look at `ricproof/adapters/oran_sc_sdl.py` for the shape.
The row needs:

1. The adapter, with `setup`, `seed`, `read_all_raw`, `owner_of` and the
   rest of the interface the existing two implement.
2. An entry in `ROWS` in `ricproof/runner.py`.
3. A test alongside `tests/test_oran_sc_sdl.py` that pins the verdicts,
   skipped behind an environment variable when it needs a live
   deployment.
4. A note in the README saying which release you measured, on what date,
   and how to stand the deployment up again.

## Findings about other people's software

A row often turns up something the upstream maintainer should see first.
The practice in this project is to report it upstream before the row is
published, and to say in the row where the upstream report sits. See
SECURITY.md for how that works.

## Sign-off and licence

Commits need a Developer Certificate of Origin sign-off:

```
git commit -s
```

That adds the `Signed-off-by` line and says you have the right to submit
the work. Contributions are accepted under Apache 2.0, the same licence
as the rest of the repository, and new source files carry the SPDX header
the existing files use.

## What gets sent back

A verdict with no measurement behind it. A row nobody else can
reproduce. A change to a pinned verdict without the re-measurement that
justifies it. A claim in the README or a runbook that is not checkable
against the code or the data in the repository.
