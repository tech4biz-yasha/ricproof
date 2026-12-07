# Governance

## Where the project stands

ricproof has one maintainer today, listed in MAINTAINERS.md. Saying so
plainly is more useful than describing a committee that does not exist
yet. This file sets out how decisions get made now and how that changes
as more people take responsibility for the work.

## How decisions are made

The maintainer decides, in the open, on the issue or the change itself.
Anything that changes a published verdict, drops a row, or changes what
a verdict word means gets written down in the repository rather than
settled in private.

Two rules sit above the maintainer's preference.

A measurement beats an argument. If someone re-runs a row on the release
it names and gets a different cell, the cell changes and the history
records both readings. Nobody has to win a discussion to correct the
scorecard.

A row has to be reproducible by someone else. If a reader cannot stand
up the deployment from what the repository says and arrive at the same
cell, the row is incomplete, whoever contributed it.

## Becoming a maintainer

Someone who has contributed rows or re-measurements that held up, and
who has reviewed other people's, can be added by the existing
maintainers. The usual path is: contribute, review, then be asked. New
maintainers are added by a change to MAINTAINERS.md, so the record of
who is responsible is in the repository and not in anyone's memory.

Once there is more than one maintainer, changes to a published verdict
need a second maintainer to agree, and a maintainer does not merge their
own change to a verdict.

A maintainer who has been inactive for a year moves to the emeritus
section of MAINTAINERS.md. That is bookkeeping, not a judgement, and
they can come back the same way.

## Relationship to the projects being measured

ricproof measures software other people maintain. It does not fork it,
and it does not speak for it. Findings go to the upstream maintainers
first, through whatever channel that project uses, and the row says
where the upstream report sits so a reader can follow it.

When an upstream maintainer disagrees with a reading, the disagreement
goes in the row. The measurement stays as measured, the maintainer's
position is recorded next to it, and the reader decides.

## Licence and provenance

The code and the measurements are Apache 2.0. Contributions come in
under a Developer Certificate of Origin sign-off, as CONTRIBUTING.md
describes, so the provenance of every commit is on the record.

## Changing this document

By a change to this file, proposed and merged the same way as any other
change.
