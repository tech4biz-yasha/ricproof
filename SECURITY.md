# Security policy

This repository holds two different kinds of security subject, and they
are handled differently. One is a problem in ricproof itself. The other
is a finding about a platform ricproof measures.

## A problem in ricproof itself

Report it by email to yasha.khandelwal@tech4biz.io. Please include what
you ran, what happened, and the commit or release you were on.

You will get an acknowledgement within five working days. If it is a
real problem, the fix lands on `main` and the release notes say what it
was. There is no bounty programme.

Fixes land on `main`. Older tags are not patched, so running the latest
release or `main` is the supported position.

ricproof applies deliberate edits to data stores, which is the whole
point of it, so the following are not vulnerabilities in ricproof:

- An adapter corrupting records in a store you pointed it at. Point it
  at a lab deployment, never at anything carrying real traffic.
- A verdict you disagree with. Send a re-measurement instead; see
  CONTRIBUTING.md.

## A finding about a platform ricproof measures

Most rows in this repository describe how somebody else's software
behaves. When a row turns up something the upstream maintainers should
see, the practice here is upstream first.

The finding goes to that project's own channel, in the form it asks for.
For the O-RAN Software Community components that means a Gerrit change
or an issue on the project, under the LF identity in MAINTAINERS.md.

The row then says where that upstream report sits, so any reader can
follow it and see the maintainers' response rather than only this
project's reading.

Where a finding looks exploitable rather than merely incorrect, it is
held back from publication while the upstream maintainers have a chance
to respond, for 90 days or until they ship a fix, whichever comes first.
If they decide it is intended behaviour, the row records that position
next to the measurement.

If you have a finding of this kind and you want it carried upstream
through this project rather than reporting it yourself, email the same
address and say so.

## What this project will not do

Publish a finding about a platform without the measurement that supports
it. Report a finding on someone's behalf without saying so. Hold a
finding indefinitely because an upstream maintainer prefers it unsaid.
