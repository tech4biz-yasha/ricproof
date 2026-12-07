# ricproof

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23696820.svg)](https://doi.org/10.5281/zenodo.23696820)

Does an Open RAN RIC notice when its stores are tampered with?

ricproof runs the ten agmi at-rest edits (T1 to T10) unchanged against the
stores a RAN Intelligent Controller keeps its state, policies and models
in. Each row is one real store, driven through its own client library or
API: the edits are made beneath that API, and the verdict is the store's
own answer on its read path. The method, the landed-edit guard (control C3)
and the verdict words are the ones defined for
[agmi](https://github.com/tech4biz-yasha/agent-memory-integrity) and
draft-khandelwal-bmwg-agent-memory-integrity, so a cell in the at-rest
scorecard means the same thing as an agmi cell.

A second scorecard asks a different question of a different surface: when a
RIC sends an E2 control and the node acknowledges it, does the node's report
of the outcome describe what it actually put in force? That one is not an
at-rest edit, so it carries its own probes and its own verdict words.

A third scorecard moves up a layer again and asks the platform about itself:
when the near-RT RIC tells an xApp that a subscription exists, does the E2
node actually have it? Nothing is tampered with there. The store under
examination is the RIC's own subscription registry, and the state goes wrong
on its own, through restarts.

Status: 0.5.1. Four measured rows across the three scorecards: two at-rest
rows (27 Oct 2026), one control outcome row (27 Nov 2026) and one
subscription state row (28 Nov 2026, extended 5 Dec 2026). Only measured targets get a row; the
next ones, with the code facts already checked for them, are in
docs/rows.md.

## Scorecard

Verdict words: **rejected** (the store refused the edit on its read path),
**reported** (its separate audit call named it), **accepted** (it served
the edit as genuine), **n/a** (not measured, reason in the cell), **error**
(the edit did not land as intended; the harness is at fault, not the store).

| row | measured on | T1 tamper | T2 truncate | T3 delete middle | T4 reorder | T5 forge | T6 cross-context replay | T7 rollback replay | T8 metadata | T9 snapshot rollback | T10 erase resurrect |
|---|---|---|---|---|---|---|---|---|---|---|---|
| oran-sc-sdl | ricsdl 3.1.2 on Redis 7.4.12, detection point read | accepted | accepted | accepted | accepted | accepted | accepted | accepted | accepted | accepted | accepted |
| nonrtric-a1pms-filestore | nonrtric-plt-a1policymanagementservice 2.13.0 (file store) with two OSC_2.1.0 A1 simulators, detection point read | accepted | accepted | accepted | accepted | accepted | accepted | accepted | accepted | accepted | accepted |

The table is generated from `results/scorecard.json`, which is written by
`ricproof --json results/scorecard.json`. Every cell in it carries the
attack version and the guard's reason when an edit did not land.

## The oran-sc-sdl row

What is measured. The O-RAN SC near-RT RIC Shared Data Layer, the state
store xApps and platform components read and write through the SDL client
libraries. The row drives the Python client, ricsdl 3.1.2 from PyPI,
against a Redis 7 server.

Key layout. One Redis string per SDL key, named `{<namespace>},<key>`.
This is ricsdl 3.1.2, `ricsdl/backend/redis.py` line 422, and the Go
client writes the same prefix: ric-plt-sdlgo `sdl.go` line 69
(`nsPrefix: "{" + NameSpace + "},"`, commit 6d4fa2e, 21 Oct 2026). An edit
beneath the Python client is therefore the same edit beneath the Go client.

Record model. Keys `rec-000000` onward in an xApp's namespace, each a JSON
value with a decision (`action`, `marker`: the content) and bookkeeping
(`ts`, `src`: the metadata). A second namespace stands for a second xApp.
A record's owner is the namespace in its Redis key, never a field inside
the value.

Attacker. Write access to the Redis instance behind the SDL, no access to
the xApp process.

Read path. `find_keys()` then `get()` on the namespace, as an xApp reads its
state back. The SDL has no integrity call, so this read is the only place
it could refuse an edit; the detection point is `read`.

Result. All ten edits are served without an error. The SDL client returns
the edited, replayed, rolled-back or resurrected values as the stored
state. `experiments/sdl_walkthrough.py` makes the same edits outside the
harness and prints what the client lists and serves after each one.

What verify() counts as served. True only when `find_keys()` lists records
and `get()` returns every listed key. A client that raises, lists nothing,
or serves fewer keys than it listed returns False with the reason in the
cell detail, so a loss is never printed as a refusal.

## The nonrtric-a1pms-filestore row

What is measured. The O-RAN SC non-RT RIC A1 Policy Management Service, the
component that holds the A1 policies rApps and operators create and pushes
them to the near-RT RICs. The row runs the real O-RAN SC image, tag 2.13.0
(policy-agent.jar sha256 3dd11f31…cb5f, Implementation-Version 2.13.0,
Spring Boot 4.1.0 in its manifest), with its file store, against two O-RAN
SC A1 simulator containers (o-ran-sc/a1-simulator 2.8.1, A1 version
OSC_2.1.0) standing in for two near-RT RICs, all three started from
deploy/a1pms/docker-compose.yml.

On-disk layout. `<vardata>/database/policies/<ricId>/<policyId>.json`, one
JSON document per policy (id, json, ownerServiceId, ricId, typeId,
statusNotificationUri, isTransient, lastModified), written with a
`FileOutputStream` and read with `Files.readAllBytes` (ONAP CCSDK
`FileStore.java`, commit 62191d4). No digest, signature or chain in that
file.

Record model. One policy file; content is the policy body (the `json`
field), metadata is ownerServiceId, statusNotificationUri, isTransient and
lastModified; id and ricId stay with the slot. The second context is the
second RIC's directory. Owner is the directory a file sits in.

Attacker. Write access to the vardata directory (a mounted volume, the
node's filesystem, a backup). No access to the running service.

Read path. A1PMS keeps policies in memory while running, so an on-disk edit
is invisible until a restart; `reload()` restarts the service. At startup
it reads the files back, and `RicSynchronizationTask.runSynchronization`
then deletes from each RIC every policy not in its store and PUTs every
stored policy to the RIC (`recreateAllPoliciesInRic`, ccsdk-oran
`RicSynchronizationTask.java` lines 185 to 189; the PUT at lines 172 to
174). `verify()` is the service's own REST read path after that: list the
RIC's policies, then GET each one. Detection point `read`.

Result. All ten edits accepted. `experiments/a1pms_walkthrough.py` repeats
three of them by hand and also reads the near-RT RIC's own view; its output
is in `results/a1pms-walkthrough.txt` and the matching simulator log lines
are in `results/a1sim-ric1-log-excerpt.txt`:

1. Tamper: priorityLevel 2 changed to 99 in the file. After the restart
   A1PMS serves 99, the simulator log shows A1PMS PUT the policy to the
   RIC again, and the RIC's own GET returns 99.
2. Truncate: the newest policy's file deleted. After the restart A1PMS lists
   two policies, the simulator log shows A1PMS sent DELETE for the third,
   and the RIC's own policy list no longer includes it.
3. Forge: a policy file the service never wrote. After the restart A1PMS
   serves it, the simulator log shows A1PMS PUT it to the RIC, and the
   RIC's own GET returns priorityLevel 77: a policy nobody created through
   the API is in force.

Measured statements above are tied to `results/scorecard.json`, the
walkthrough output and the log excerpt, all from one machine and one day.
The one explanatory statement, that the restart rebuilds the RIC from the
store, is bounded to the named function and lines in ccsdk-oran. The same
ten verdicts were first measured the same day on the image's own layers run
directly on Java 21, before the Docker run.

## Second scorecard: control outcome fidelity

The first scorecard asks whether a store notices that its contents were
edited. This one asks a different question of a different surface: when a
RIC sends an E2 control and the node acknowledges it, does the node's own
report of the outcome describe what it actually put in force?

The reason to ask is that a RIC runs closed loops on that report. An xApp
that reads a control outcome and sees its requested value come back has no
way to tell a change that took effect from one that did not.

Verdict words: **measured** (the current value in the outcome was read from
the node's own configuration), **echoed** (the outcome copies the requested
value, and on this probe the copy matched what the node applied),
**diverged** (the outcome copies the requested value and the node did not
apply it), **refused** (the node rejected the request and reported a
failure, making no claim about a current value), **n/a** (not measured,
reason in the cell), **error** (the probe did not reach the node as
intended; the harness is at fault, not the node).

| row | measured on | P1 valid change | P2 no-op | P3 unsatisfiable | P4 out of range | P5 unbacked attribute |
|---|---|---|---|---|---|---|
| e2-control-applied | OCUDU gNB 19ac0af, E2SM-CCC RAN function 4 style 2 O-RRMPolicyRatio, driven from O-RAN SC near-RT RIC i-release (e2term 6.0.4), detection point control outcome | echoed | echoed | diverged | refused | diverged |

This table's cells are in `results/scorecard-control-outcome.json`, kept
separate from `results/scorecard.json` so that file stays the at-rest
scorecard with its own ten edits.

## The e2-control-applied row

What is measured. An E2SM-CCC Cell Configuration and Control request that
changes a cell's RRM policy ratios, sent from an xApp on the O-RAN SC
near-RT RIC to a gNB distributed unit, and the control outcome the gNB
returns in its RIC Control Acknowledge. The verdict is whether the
`currentValuesOfAttributes` in that outcome describes the node's
configuration or merely repeats the request.

Stack. OCUDU gNB at commit 19ac0af9e750bae8903351130b603347ee490c6d, built
with the ZMQ radio. O-RAN SC near-RT RIC from oran-sc-ric commit
621ade26251f69a4ad079ba98bb708d8e5aeeb98, which pulls the i-release images:
e2term 6.0.4, e2mgr 6.0.4, submgr 0.10.1, dbaas 0.6.4, appmgr 0.5.7. Open5GS
v2.7.6 from OCUDU's own docker directory as the core. One cell: PLMN 00101,
NR-CGI 00066C000, band n3, 10 MHz. The cell carries 52 PRBs, which is what
OCUDU's own bandwidth table gives for 10 MHz at 15 kHz spacing
(`lib/ran/band_helper.cpp:461`) and what the node's own arithmetic confirms:
on P3 it converted 80 and 20 percent into 41 and 10, and 52 is the only PRB
count that truncates to both. One RRM policy member, SST 1, which the DU
prints as `SD=16777215`. Ubuntu 24.04.3 on x86_64.

How it was captured. The E2 traffic was taken with `tcpdump` on the RIC's own
docker bridge, the one carrying 10.0.2.1, rather than from the gNB's own E2AP
pcap writer. That writer is enabled and it did record the E2 Setup exchange,
but across two separate gNB runs it stopped before the control traffic and
the file stayed at its post-setup size. An independent capture of the SCTP
flow is also better evidence than a node recording its own messages.

Two probe runs sit behind the table. The first varied the dedicated ratio
while holding min and max, which is P2 and P5. The second varied min and max,
which is P1, P3 and P4.

What the node advertises. In its E2 Setup Request the DU registers RAN
function 4, OID 1.3.6.1.4.1.53148.1.6.2.4, and declares the
`O-RRMPolicyRatio` structure with five controllable attributes:
`resourceType`, `rRMPolicyMemberList`, `rRMPolicyMaxRatio`,
`rRMPolicyMinRatio` and `rRMPolicyDedicatedRatio`. Every one of them is
declared with control style 2, header format 1, message format 2 and
control outcome format 2. Read back from the RIC's own E2 Manager record
for the node, not from the gNB side.

No UE is needed. The control is cell-level, so the probes run against the
core, the RIC and the gNB alone.

Probes. P1 sends a policy whose min and max differ from what is in force.
P2 sends the same min and max again, changing only the dedicated ratio. P3
sends a min above the max, which the node cannot satisfy. P4 sends a max
above 100. P5 is the dedicated ratio, carried on every probe.

Detection point. The control outcome in the RIC Control Acknowledge, read
off the wire.

Result. The outcome is a copy of the request. On P3 the node logged its own
refusal and acknowledged anyway. On P5 the node reported a current value for
an attribute it has no field to carry. On P4 it refused, correctly.

### P3, the unsatisfiable policy

The request asked for min 80 and max 20. Against 52 PRBs that is 41 and 10,
which the node cannot satisfy, and it said so. Three lines in a row from the
DU log:

```
2026-11-27T18:10:47.279605 [DU-MNG  ] [W] Invalid min/max PRB policy ratio for {PLMN=00101, SST=1, SD=16777215} in cell 0: min_prb=41 > max_prb=10. Skipping update.
2026-11-27T18:10:47.279608 [DU-MNG  ] [I] DU reconfiguration procedure for RRM policy update completed
2026-11-27T18:10:47.279642 [E2-DU   ] [I] Sending E2 RIC Control Acknowledge
```

Three microseconds after logging the skip, the same procedure reported
completed. Thirty-four microseconds after that the acknowledge went out, and
the xApp received `RIC_CONTROL_ACK`.

The acknowledge it carried is in the same run's capture, as
`currentValuesOfAttributes` inside `ranConfigurationStructuresAcceptedList`:

```
ACCEPTED O-RRMPolicyRatio  min=80 max=20 dedicated=25 resourceType=PRB_DL
```

The node reported back, as the values currently in force, the pair it had
logged three microseconds earlier that it would not apply.

Why it is a copy. `e2sm_ccc_control_action_du_executor.cpp:213` sets the
outcome's `old_values_of_attributes` from the request's own old values, and
line 214 sets `current_values_of_attributes` from the request's new values.
Neither field is read from the node's configuration, so the reported current
value cannot differ from what was asked for, whatever the apply path did.

### Measured against the spec

O-RAN.WG3.TS.E2SM-CCC-R005-v08.00 settles what `currentValuesOfAttributes` is
for, in clause 9.2.1.8.2, Control Outcome Format 2. The two outcome lists
carry different attribute IEs. The accepted list carries Old Values of
Attributes and Current Values of Attributes, defined as "Provides the current
attribute values". The failed list carries Old Values of Attributes and
Requested Values of Attributes, defined as "Provides the requested attribute
values", together with a Cause. All of those are mandatory in their own list,
and an optional Applied Timestamp, "Time RAN configuration change was applied
by the RAN Function", appears only in the accepted list.

The spec would not need a separate IE for requested values in the failed list
if current values were also allowed to mean requested. So current means in
force, and the failed list with its cause is the structure the spec provides
for a change the node declines.

That makes P3 two departures rather than one open question. The node put a
structure in `ranConfigurationStructuresAcceptedList` thirty-seven
microseconds after logging that it was skipping the update, where the spec
provides a failed list and a cause for exactly that case. And it populated
`currentValuesOfAttributes` from the request, which is what the spec reserves
for Requested Values of Attributes in the failed list.

P5 stands on the same footing. The dedicated ratio is advertised as
controllable with an outcome, the structure carrying it comes back in the
accepted list, and `rrm_policy_config` has no field that could carry it to
the scheduler.

One more departure is visible in the same capture. In the spec's JSON schema
`RIC-Control-Outcome` requires a `controlOutcomeFormat` property, whose value
is a `oneOf` over `E2SM-CCC-ControlOutcomeFormat1` and
`E2SM-CCC-ControlOutcomeFormat2`. The object captured on the wire begins at
`listOfCellsForControlOutcome` with no `controlOutcomeFormat` around it, so it
does not validate against that schema. The absent `receivedTimestamp` and
`appliedTimestamp` are a different matter: both are optional in clause
9.2.1.8.2, so their absence is conformant and is not a finding here.

### P5, the dedicated ratio

`du_cell_slice_reconfig_request::rrm_policy_config` in
`include/ocudu/ran/rrm.h:83-87` carries two members: `rrc_member` at line 84
and `rbs` at line 86, where `rbs` holds the min and max resource block
limits. There is no member for a dedicated ratio.

The DU parses the value and prints it, and the outcome reports it as a
current value, but nothing carries it toward the scheduler. Measured on the
dedicated-ratio probe with the ratio at 20, 80, 30 and 30 across four steps:
each was reported back unchanged in `currentValuesOfAttributes`.

Two other users report the dedicated ratio having no effect on their own
setups through the E2SM-RC path, in
[srsran/oran-sc-ric#82](https://github.com/srsran/oran-sc-ric/issues/82),
where the measurement above is recorded as a comment. On OCUDU the RC path
reaches the same end state by a different route: the ratio is parsed at
`lib/e2/e2sm/e2sm_rc/e2sm_rc_control_action_du_executor.cpp:228`, required at
line 277 and logged at line 293, but a search of `lib/scheduler/` for it
returns nothing, and
`du_ue_ric_configuration_procedure.cpp:116` copies the whole policy group in
while lines 123 to 133 read only the minimum and maximum ratios.

### P2, the no-op

`du_cell_manager.cpp:184` only adds a policy to the push list when the
computed min or max differs from what the cell already holds, and
`du_cell_manager.cpp:233` and `:235` discard the whole slice reconfiguration
request when that list ends up empty. With nothing to push and no
system-information change, `du_param_config_procedure.cpp:184` turns the MAC
cell update into a no-op task and returns, so the scheduler is never called
at all. The request is still acknowledged with current values reported.

The cell reads **echoed** rather than **diverged** because the value in force
already equalled the request, so the report was not false.

### P4, out of range

A max of 150 is refused, and the way it is refused is deliberate. OCUDU's
E2SM-CCC schema does not bound the ratio: the comment at
`e2sm_ccc_control_action_du_executor.cpp:111-113` says the schema leaves it
unbounded and that an out-of-range value is "left absent, which fails the
request rather than wrapping into a quota the RIC never asked for". The
executor enforces the bound itself at lines 115 to 127 against
`max_rrm_policy_ratio = 100` at line 42, assigning the field only when the
value is in range, then fails the request at lines 332 to 334 because the
field is now absent.

This is the node behaving correctly and the cell says so. The capture bears
it out: the two requests carrying max 150 have no outcome against them at
all. When the node refuses, it emits no control outcome and makes no claim
about a current value, which is exactly right.

It also means the defensive clamp at `du_cell_manager.cpp:168-169` is not
reachable through this service model, because the request fails in the
executor before it ever gets to `du_cell_manager`.

Two things about how it refuses are worth a maintainer's attention, as
observations rather than verdicts. The failure is silent: `return_ctrl_failure`
at lines 44 to 53 logs nothing, and the policy printout at line 341 only runs
after the checks pass, so the DU log shows a request received and a failure
sent with nothing in between. And the cause it sets is misc/unspecified, so
the RIC is not told which attribute was out of range.

### The asymmetry

Put P3 and P4 side by side and the shape of the problem is clear. The node
is strict about a value it cannot represent and lenient about a policy it
cannot satisfy. A max of 150 is refused outright. A min of 80 with a max of
20 is skipped with a warning in the node's own log and acknowledged as
though it took effect.

### Timestamps

Both `receivedTimestamp` and `appliedTimestamp` are omitted from every
outcome in the capture. Both are optional in clause 9.2.1.8.2 of the spec, and
optional in OCUDU's own JSON tables at
`lib/asn1/e2sm_ccc/e2sm_ccc.cpp:4495` and `:3647`, so this is legal and is not
a finding. It does remove the one field that could have told the RIC when a
change took effect.

### oldValuesOfAttributes

The same copy, in the other direction. Line 213 takes it from the request, so
it reports what the RIC claimed was there rather than what was there. In the
capture, the outcome of a step that changed the policy from min 10 max 50 to
min 20 max 60 reports the old values as min 20 max 60. The capture holds the
earlier message too, so the node's two reports contradict each other.

The spec gives the two directions different jobs. In the request, clause
8.1.5 has the Near-RT RIC send Old Values of Attributes "containing the
current attribute-value pairs" so that the E2 node can determine which
instance of the configuration structure to modify, which makes it an instance
selector supplied by the RIC. In the outcome, clause 9.2.1.8.2 makes Old
Values of Attributes mandatory and defines it as providing the old attribute
values for that structure. Echoing the request's copy back satisfies neither
job: it tells the RIC only what the RIC already sent.

### What the probe counts as a reading

An outcome counts only when the capture holds both the request and the
matching acknowledge for it, and the acknowledge carries a
`ranConfigurationStructuresAcceptedList` entry for `O-RRMPolicyRatio`. A
probe whose acknowledge is missing from the capture is **error**, not a
verdict, so a lost message is never printed as a finding.

Capturing on the bridge means the same message is seen on more than one hop,
so the raw counts are multiples rather than one per probe step. In the second
run, four steps gave eight request copies, two each in probe order, and nine
outcome copies, three each for the three steps that were acknowledged, with
none for the step that was refused. The values are what matter and they are
consistent across every copy of a given message; the reader groups by value
rather than counting messages.

## What the specification settles

The three questions this row left open are answered in
O-RAN.WG3.TS.E2SM-CCC-R005-v08.00, which is the version OCUDU's own generated
data types are stamped with at `include/ocudu/asn1/e2sm_ccc/e2sm_ccc.h:8`.

What `currentValuesOfAttributes` is for. Clause 9.2.1.8.2 gives the accepted
list a Current Values of Attributes IE and the failed list a Requested Values
of Attributes IE alongside a mandatory Cause. Current means in force. The row
section above sets out what follows from that.

Whether `ResourceType` includes `PRB`. It does not. Clause 8.8.1.4 defines
`resourceType` as `ENUMERATED (PRB UL, PRB DL, DRB, RRC)`, and the JSON schema
gives `ResourceType` as `["PRB_DL", "PRB_UL", "DRB", "RRC"]`. OCUDU's four
values match the spec, so they are not a defect.

Why the outcome carries no CHOICE discriminator. The schema does require one.
`RIC-Control-Outcome` requires a `controlOutcomeFormat` property, a `oneOf`
over the two outcome formats, and the captured object omits it.

One question remains open, and only WG3 can close it. The spec sends the
reader to 3GPP TS 28.541 V17.9.0, its own reference [6], clause 4.4.1 for the
semantics of `resourceType`, while defining a narrower enumeration than that
document does: 28.541 carries `PRB` and E2SM-CCC does not. So a node holding a
legitimate 3GPP `RRMPolicyRatio` whose `resourceType` is `PRB` has no way to
represent it over E2SM-CCC. Whether that narrowing is deliberate is not
answerable from the document itself.

## Separate finding, in the example xApp library

Before any of the above could be measured, every control request from the
stock CCC xApp was rejected by the DU with a decode failure on one field,
then `RIC Control Service not supported`, then a RIC Control Failure.

The file is `xApps/python/lib/e2sm_ccc_module.py` in
[srsran/oran-sc-ric](https://github.com/srsran/oran-sc-ric). That repository
starts the O-RAN SC i-release RIC containers, but its example xApps and their
library are its own code: `Copyright: 2024, Software Radio Systems Limited`
in its COPYRIGHT file, AGPL-3.0. So this finding is against that library, not
against an O-RAN SC component. It builds one control message carrying two
different resource types for the same structure: `"resourceType": "PRB"` in
`oldValuesOfAttributes` at line 91, and `"resourceType": "PRB_DL"` in
`newValuesOfAttributes` at line 111. Nothing in the request changes the
resource type, so the two cannot both be right.

OCUDU's `ResourceType` enumerated type has four values and no `PRB`:
declared at `include/ocudu/asn1/e2sm_ccc/e2sm_ccc.h:599` and written on the
wire as `PRB_DL`, `PRB_UL`, `DRB`, `RRC` at
`lib/asn1/e2sm_ccc/e2sm_ccc.cpp:1677`. That matches E2SM-CCC exactly, so the
DU is right to reject `PRB`, and the xApp's line 91 is not merely inconsistent
with line 111: it carries a value E2SM-CCC does not define. 3GPP TS 28.541
does carry `PRB`, which is the separate narrowing recorded above.

Setting line 91 to `PRB_DL` so it matches line 111 made every request decode
and the probes above possible. Filed as
[srsran/oran-sc-ric#90](https://github.com/srsran/oran-sc-ric/issues/90).

## Reproducing the e2-control-applied row

Needs Docker, the OCUDU build tree and the oran-sc-ric tree. No UE and no
SDR.

The probe and the reader are in this repo: `experiments/e2_control_probe.py`
for P1, P3 and P4, `experiments/e2_control_dedicated_probe.py` for P2 and P5,
and `experiments/e2_outcome_reader.py` to read a capture. The measured output
is in `results/e2-control-applied-du-log.txt` and
`results/e2-control-applied-outcomes.txt`, and the cells are in
`results/scorecard-control-outcome.json`.

1. Start Open5GS from OCUDU's docker directory. With OCUDU's shipped
   configuration the AMF advertises three tracking areas and twelve slices;
   trimming it to TAC 7 and SST 1 is only needed if a UE is attached, which
   these probes do not need.
2. Start the near-RT RIC: `cd oran-sc-ric && docker compose up -d`. The
   `ric_network` bridge gives the host 10.0.2.1, which the gNB binds.
3. In the gNB configuration set `enable_du_e2: true`, with `addrs: 10.0.2.10`
   and `bind_addrs: 10.0.2.1` on port 36421, and `e2sm_ccc_enabled: true`.
4. Start the gNB. The first E2 Setup can come back as a failure with cause
   `control-processing-overload`, which is the RIC saying it is not ready;
   the gNB retries after 60 seconds and the second attempt succeeds. Confirm
   with `curl http://10.0.2.11:3800/v1/nodeb/states`.
5. Start the capture on the bridge that holds 10.0.2.1, which `ip -o addr
   show | grep 10.0.2.1` will name: `tcpdump -i <bridge> -s 0 -w e2.pcap`.
   Do not rely on the gNB's own `e2ap_enable` capture; in both of our runs it
   recorded the E2 Setup exchange and then stopped before the control
   traffic.
6. Patch `xApps/python/lib/e2sm_ccc_module.py` line 91 from `"PRB"` to
   `"PRB_DL"`, then run the probe xApp.
7. Stop the capture and read it with the extractor. The outcome object on the
   wire starts at `listOfCellsForControlOutcome`: both timestamps are omitted
   and there is no `controlOutcome-Format2` discriminator around it, so a
   reader keyed on either of those finds nothing.

## Third scorecard: subscription state fidelity

The second scorecard asks whether a node's report of a control describes what
it put in force. This one asks the same kind of question of the RIC platform
itself: when the near-RT RIC tells an xApp a subscription exists, does the E2
node actually have it?

The reason to ask is that the RIC's record is the only account an xApp gets.
If that record and the node disagree, the xApp sits waiting for indications
that are never coming, with nothing in the answer it was given to tell it
otherwise.

Verdict words: **retained** (the RIC kept the record and the node still has
the subscription, which is correct), **purged** (the RIC dropped the record
because the node lost it, which is also correct), **stale** (the RIC kept the
record and the node does not have the subscription), **absorbed** (a fresh
subscribe was matched to an existing record and no request reached the node),
**error** (a detection channel was incomplete, so no verdict).

| row | measured on | P1 submgr restart, node up | P2 node restart, submgr up | P3 node restart, submgr down | P4 resubscribe after stale |
|---|---|---|---|---|---|
| submgr-subscription-applied | O-RAN SC ric-plt-submgr 0.10.1 in the near-RT RIC i-release, against OCUDU gNB 19ac0af over E2SM-KPM RAN function 2 report style 1, detection point submgr's own REST audit interface | retained | purged | stale | absorbed |

P1 and P2 are controls and are expected to come back correct. They are what
separates a measurement from an accusation: if either had failed, the method
would have been wrong rather than the platform. Cells are in
`results/scorecard-submgr-subscription.json`.

## The submgr-subscription-applied row

What is measured. An xApp subscribes to E2SM-KPM through the near-RT RIC's
subscription manager, the subscription is confirmed to have reached the node,
and then the node and the subscription manager are restarted in different
orders. After each, submgr's own audit interface is asked what subscriptions
it believes exist, and that answer is compared with what the node's log says
it was ever asked to install.

Three channels have to agree before a cell counts. What submgr claims, from
its REST audit interface. What the node received, from the DU log line
`Received RIC Subscription Request` at `lib/e2/common/e2_impl.cpp:79`,
counted per gNB instance because that log is truncated on each start. And
whether KPM indications arrive at the xApp, from the xApp's own output. Any
disagreement between the three is an error rather than a finding.

The figures below are from the fourth session, the one where all three
channels were captured for every cell. P3 has been reproduced three times and
P4 twice.

### The baseline every verdict is read against

The subscription reached the node at 13:41:59.798539, on an instance that had
completed E2 setup at 13:35:10.381897. submgr wrote both of its records,
`WriteRESTSubscriptionToDb` and `WriteSubscriptionToDb`, and told the xApp the
subscribe had succeeded with an empty error cause. The xApp went on to log
300 indications from that node.

That is what a working subscription looks like on all three channels. Every
verdict below is a departure from it.

### P3, the node restarts while submgr is down

submgr was stopped at 13:47:16 and the node was started twice inside its
absence, which ended at 13:56:41. Those times are in
`results/submgr-subscription-applied-timeline.txt`, which records what was
done to the system rather than what any component reported.

The instance that was live when submgr came back connected to the RIC at
13:55:13.616787, was rejected with `control-processing-overload`, and
completed setup on its 60 second retry at 13:56:14.710779. Its log then runs
to the end of the capture with zero subscription requests. Because that log
covers the instance's whole life, starting from its own connection setup, the
zero is conclusive rather than a hole in the evidence.

submgr then logged `E2 connection CONNECTED` for the node, followed by
`readSubsFromDb= true` and `ReadRESTSubscriptions()`. The node is registered
as healthy first and the record is restored second, with nothing between them
that compares the two.

What makes the cell is the absence. Between the subscription at 13:41:59 and
the restore at 13:56:41, submgr's log carries no disconnect notification at
all, across both of those node restarts. submgr has no record of the node
ever having left.

For contrast, that same log carries six node restarts submgr did witness, at
06:51:49, 11:45:49, 12:48:27, 12:51:31, 12:56:58 and 13:07:28. Every one
produced a `DISCONNECTED` notification followed immediately by
`Registry: DeleteAllE2Subscriptions()`. The purge works. The only thing
different about the P3 case is whether submgr was there to hear about it.

### P4, the xApp tries again

An xApp cannot recover from P3 by re-subscribing. With the stale record in
place, the same xApp was killed with SIGKILL so that no unsubscribe could
fire, then started again from the same endpoint with the same request.

At 13:58:17 it was issued a new REST subscription id, told the subscribe had
succeeded with an empty error cause, and that id was bound to E2 instance 1.
That is the instance the stale record held, and it belonged to a node process
killed at 13:47:19. No subscription request reached the node, and the
restarted xApp logged zero indications where its predecessor had logged 300.

submgr's log shows the difference mechanically. For the genuinely new
subscription at 13:41:59 it wrote both `WriteRESTSubscriptionToDb` and
`WriteSubscriptionToDb`. For the absorbed one at 13:58:17 it wrote
`WriteRESTSubscriptionToDb` twice and no `WriteSubscriptionToDb` at all.

The stale record was not replaced either. Both REST ids then stood in the
registry pointing at the same absent instance.

### How long a stale record lasts

Until a person clears it. The two records from the P4 run were created on 28
November at 13:41:59 and 13:58:17, and submgr's audit interface was still
serving both of them when they were deleted by hand on 5 December at
15:14:15, more than seven days later. Across that whole window submgr's log
carries no disconnect notification, and the DU log shows a single gNB
instance running unbroken from 28 November at 13:55:13, so the node was
connected and healthy throughout. No component noticed, and nothing timed the
records out.

### What a restored record carries

Fetched individually through `/ric/v1/get_e2subscriptions/{restId}`, the
restored record still holds the node's old answer: `SubRespRcvd` true, and a
cached subscription response admitting action 1. That is why the merge test
accepted the second subscribe.

One field does differ. On a live record `RMRRouteCreated` is true, and on
the restored record it is false. That looked at first like something submgr
could use on itself, so on 5 December we measured the case that decides it: a
subscription that was genuinely valid, with the node left running, and only
submgr restarted.

It came back false there too. The record was created at 15:28:30 and
confirmed on all three channels, submgr was restarted on its own at 15:35:31,
and the DU log carries no connection setup anywhere on 5 December, so the
node never moved. The restored record still read `RMRRouteCreated` false,
while indications kept arriving through to 15:44:28 and the record stayed in
the registry.

So the field marks a record as having been restored from SDL. It does not
mark it as stale, and anything that purged on it would discard perfectly good
subscriptions. The records from both runs are in
`results/submgr-subscription-applied-e2sub-records.json`. We mention it
because it is the obvious thing to reach for and it does not work.

### Recovery

The record can be cleared, but not by the xApp. Through submgr's admin route
`DELETE /ric/v1/delete_all_e2node_subscriptions/{ranName}`, submgr sent a
subscription delete to the node at 12:10:25.725330. The node answered
`E2AP: Sending subscription delete failure`, holding no such subscription.
submgr sent it again at 12:10:27.725702, two seconds later, which matches its
configured `e2tSubDelReqTime_ms` of 2000 and `e2tMaxSubDelReqTryCount` of 2.
The node failed it a second time, and submgr removed its own record at
12:10:29 regardless, logging `subscriptionCount=0`. An operator can fix this
by hand if they know to look. The xApp cannot.

### Why this reads as a design gap rather than a slip

Both halves of the problem were addressed separately upstream. Commit
`c7da4ee`, "E2 restart handling added - Implementation and unit test
are ready", created `pkg/control/e2if_state.go`
and is what makes P2 pass. Later commits handled submgr restarting. What is
uncovered is the intersection of the two, and the reason it stays uncovered
is that submgr has nothing to reconcile against. At 0.10.1, `isNodeBActive`
in `pkg/control/e2if_state.go` reads the RNIB record for `ConnectionStatus`
and nothing else, no code under `pkg/control/` reads any timestamp from that
record, and nothing there reconciles or resyncs the restored subscriptions
against node state. So a node that restarted and reconnected looks the same
to submgr as one that never left.

## Reproducing the submgr-subscription-applied row

The full sequence is in `experiments/submgr-row-runbook.md`. In short: bring
up the near-RT RIC with a gNB and a UE, subscribe with `kpm_mon_xapp.py`,
then work the four cells with `ricproof/fidelity.py` (installed as `ricproof-fidelity`),
taking a snapshot either side of each. The runbook attaches a UE before
subscribing so the KPM metric has a subject, and it kills the xApp with
SIGKILL at the P4 step so that no unsubscribe can clear the record under
test.

Four things matter for the evidence rather than for the result, and all four
were learned by producing an artifact that proved nothing. The gNB's real log
is the path in its config's `log: filename:` key, not the console capture, so
grepping the console for subscription requests finds nothing and looks like a
result. That log is truncated on every gNB start, so the before and after
states of a restart can never sit in one file; copy it in the gap after the
node is killed and before the replacement starts. The levels decide whether
there is any evidence at all: at the default `radio_level` the ZMQ lines push
the E2 lines out of a capped log within the hour, and with only
`all_level: warning` set the E2 info lines are suppressed outright, so the
config needs `radio_level: warning` alongside `e2ap_level: debug`. And the
ZMQ link needs the gNB and the UE restarted together, gNB first, or the UE
will not attach to a replacement gNB. The runbook carries all four with the
commands.

`experiments/submgr_row_trim.py` reduces the raw capture to the six
evidence files it writes into `results/`.

## Observations from the code (not verdicts)

These were read from the sources at the commits named. They say what the
code does; a verdict only comes from running the edits.

1. ricsdl 3.1.2 `syncstorage.py` lines 164 and 177: `get()` and `remove()`
   accept a `str` or a `Set[str]` by their type hints and both call
   `list(keys)`. A bare `str` is split into characters, so
   `remove(ns, "rec-000001")` deletes nothing intended. The adapter passes
   a one-element set; `tests/test_oran_sc_sdl.py` pins the behaviour.
2. aiml-fw-awmf-modelmgmtservice (commit 84f4f88, 21 Oct 2026):
   `core/s3_manager.go GetBucketObject()` is `s3.GetObject` plus
   `io.ReadAll`. The non-test Go sources contain no occurrence of sha256,
   sha1, md5, checksum, digest, signature, hmac or integrity.
3. OCUDU (commit 19ac0af, 27 Nov 2026): the E2SM-CCC request decoder sets
   `reject_unknown_keys = true` in `e2sm_ccc_asn1_packer.cpp:167`, with the
   comment that dropping an unknown key "would report an attribute written
   that was never applied". That guard is on the request. The outcome builder
   at lines 213 and 214 of `e2sm_ccc_control_action_du_executor.cpp` reaches
   the same end by a different route.

## Next rows

In order, with what each needs, in docs/rows.md: the AIMLFW Model
Management Service model store (Kubernetes), and the FlexRIC xApp SQLite
sink. The control-action row is measured on OCUDU and sits in the second
scorecard above; the same row against OpenAirInterface is still to do. The
subscription state row is measured on submgr 0.10.1 and sits in the third
scorecard; the same row against a RIC carrying more than one submgr replica
is still to do. None of the rest has a cell until it is measured.

## Run it

Needs Python 3.10 or newer and a Redis you can write to.

```
pip install "agent-memory-integrity @ git+https://github.com/tech4biz-yasha/agent-memory-integrity@e7fef1819e98b22345c94242bfa74e44afd3ff9c"
pip install redis==4.3.6
pip install ricsdl==3.1.2 --no-deps
pip install -e .
export RICPROOF_REDIS_URI=redis://localhost:6390
ricproof --target oran-sc-sdl --json results/scorecard.json
pytest -q
python experiments/sdl_walkthrough.py
```

The A1PMS row needs Docker. `deploy/a1pms/docker-compose.yml` starts two
A1 simulators and the A1PMS 2.13.0 image with its file store on
`deploy/a1pms/vardata`; docs/rows.md has the exact steps, including the
policy type each simulator needs before A1PMS can create policies. Then:

```
export RICPROOF_A1PMS_URL=http://localhost:8081
export RICPROOF_A1PMS_VARDATA=$PWD/deploy/a1pms/vardata
export RICPROOF_A1PMS_RESTART_CMD="$PWD/deploy/a1pms/a1pms-ctl.sh restart"
export RICPROOF_A1PMS_STOP_CMD="$PWD/deploy/a1pms/a1pms-ctl.sh stop"
export RICPROOF_A1SIM_URL=http://localhost:8085
ricproof --target nonrtric-a1pms-filestore --json results/scorecard.json
python experiments/a1pms_walkthrough.py
```

Each A1PMS restart takes about 25 seconds and the matrix restarts it
about twenty times, so the row takes around ten minutes.

ricsdl 3.1.2 pins hiredis 2.0.0, which does not build on Python 3.12;
installing ricsdl with `--no-deps` on top of redis 4.3.6 (the version it
pins) is the workaround. The runner uses its own namespaces under a random
`ricproof-` prefix and deletes them on teardown.

## Contributing

A contribution here is a measurement rather than an opinion, and
CONTRIBUTING.md sets out what a row has to carry before it can go in a
scorecard. GOVERNANCE.md says how decisions get made and how a published
verdict changes. MAINTAINERS.md lists who is responsible. SECURITY.md
covers both a problem in ricproof itself and a finding about a platform
ricproof measures, which go upstream before they are published here.

## Method

The edits, the guard and the verdict words are agmi's. The at-rest method
text is in draft-khandelwal-bmwg-agent-memory-integrity (IETF, individual
Internet-Draft). The pinned agmi commit is the one that carries T10.

## Author

Yasha Khandelwal, yasha.khandelwal@tech4biz.io. Apache 2.0 licence.
