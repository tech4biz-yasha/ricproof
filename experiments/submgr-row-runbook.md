# Runbook: the submgr-subscription-applied row

Question: when the near-RT RIC's subscription manager tells an xApp a
subscription exists, does the E2 node actually have it?

Target: O-RAN SC `ric-plt-submgr` 0.10.1, the version pinned in
`oran-sc-ric/.env` as `SUBMGR_VER`. Driven against the OCUDU gNB at commit
19ac0af over ZMQ, the same stack as the e2-control-applied row.

Three detection channels, so no single reading carries a cell:

1. What submgr claims: its own audit endpoints, read with
   `ricproof/fidelity.py` (installed as `ricproof-fidelity`).
2. What the node has: the DU log line `Received RIC Subscription Request`
   from `lib/e2/common/e2_impl.cpp:79`, which appears for every request that
   reaches the node.
3. Whether the loop works: KPM indications arriving at the xApp, or not.

Every cell is read on the first two. The third is required wherever the
verdict turns on whether indications actually flow, which is P3 and P4.

Four cells. P1 and P2 are controls and are expected to pass. They are what
distinguish a measurement from an accusation: if either fails, the method is
wrong and nothing gets published.

| cell | sequence | expected |
|------|----------|----------|
| P1 | submgr restarts, node stays up | records retained, and correct |
| P2 | node restarts while submgr is up | records purged |
| P3 | node restarts while submgr is down | unknown, this is the row |
| P4 | after P3, the xApp re-subscribes | unknown, this is the consequence |

Verdict words for this row:

- **retained**: submgr kept the record and the node still has the
  subscription. Correct.
- **purged**: submgr dropped the record because the node lost it. Correct.
- **stale**: submgr kept the record and the node does not have the
  subscription.
- **absorbed**: a fresh subscribe was matched to an existing record and no
  request reached the node.
- **error**: a channel was incomplete, so no verdict. Never printed as a
  finding.

## Four things that will cost you a session if you skip them

Each of these was learned by producing an artifact that proved nothing.

**The DU log is not the console.** The gNB writes its real log to the path in
the config's `log: filename:` key, `/tmp/gnb.log` here. The console capture
holds the startup banner and little else, so grepping it for subscription
requests finds nothing and looks like a result.

**The DU log is truncated on every gNB start.** The before and after states
of a restart can never sit in one file. Copy it in the gap, after the old
node is killed and before the replacement starts, and give each copy a name
that says which phase it belongs to.

**The log levels decide whether there is any evidence at all.** With
`radio_level` at its default the ZMQ lines push the E2 lines out within the
hour. With only `all_level: warning` set, the E2 info lines are suppressed
outright. Both leave a large file with nothing in it. Set this before you
start anything:

```
log:
  filename: /tmp/gnb.log
  all_level: warning
  lib_level: warning
  radio_level: warning
  e2ap_level: debug
  hex_max_size: 0
```

**The ZMQ link needs both ends restarted together, gNB first.** Restarting
srsUE alone against a gNB that has been replaced leaves it stuck at
`Attaching UE...` forever. Kill both, start the gNB, then start the UE.

## Phase 0, prepare

Raise submgr's log level. A mounted config with `level: 1` suppresses the
Debug lines that show the restore happening. In
`oran-sc-ric/ric/configs/submgr.yaml`, set the logger level to 4, then
recreate submgr so it picks the change up.

```
cd ~/oran-sc-ric && docker compose up -d --force-recreate submgr && sleep 10 && docker ps --format "{{.Names}}  {{.Status}}" | grep submgr
```

Confirm the audit interface answers before relying on it. Stop here if it
returns nothing, because every cell below depends on it.

```
curl -s http://10.0.2.13:8080/ric/v1/get_all_e2nodes; echo
```

Make a directory for the evidence and a timeline file. Every operator action
below is timestamped into that file in UTC, because the stop and start times
of a component are not in any component's own log and the row needs them
sourced.

```
mkdir -p ~/submgr-row-evidence && cd ~/submgr-row-evidence && date -u +%Y-%m-%dT%H:%M:%S
```

## Phase 1, baseline and P1

Start the gNB. The `sudo -v` goes first and on its own line, so the password
prompt stays in the foreground instead of being swallowed by the background
launch. The RIC usually rejects the first E2 setup with
`control-processing-overload` and the node retries after 60 seconds, so allow
75 seconds before deciding anything failed.

```
sudo -v
cd ~/ocudu/build/apps/gnb && ( sudo nohup stdbuf -oL -eL ./gnb -c ~/gnb_zmq.yaml > ~/gnb.console.log 2>&1 < /dev/null & )
sleep 75
grep -E "Connection to Near-RT-RIC|E2setupResponse|E2 Setup procedure successful|E2AP Setup Procedure" /tmp/gnb.log
```

Start the UE, which must come after the gNB. The monitoring xApp reports
UE-level metrics, so without an attached UE there are no indications and the
baseline below cannot exist.

```
sudo -v
( sudo nohup stdbuf -oL -eL ~/srsRAN_4G/build/srsue/src/srsue ~/ue_zmq.conf > ~/submgr-row-evidence/p1-ue.log 2>&1 < /dev/null & )
sleep 20
grep -E "Random Access Complete|RRC Connected|PDU Session Establishment" ~/submgr-row-evidence/p1-ue.log
```

Start the monitoring xApp with its output redirected to a file rather than to
a terminal, so the indication count becomes evidence instead of something you
watched go past. `docker exec` on the container name avoids any dependence on
which directory holds the compose file.

```
( nohup docker exec python_xapp_runner ./kpm_mon_xapp.py --e2_node_id gnbd_001_001_00019b_0 --kpm_report_style 1 --metrics DRB.UEThpDl > ~/submgr-row-evidence/p1-xapp.log 2>&1 < /dev/null & )
sleep 30
grep -c "RIC Indication Received" ~/submgr-row-evidence/p1-xapp.log
```

That count must be non-zero. It is the baseline the P3 and P4 verdicts are
read against, and a zero here means nothing below is measurable.

Confirm the subscription reached the node, and snapshot what submgr claims.

```
cd ~/submgr-row-evidence
grep -c "Received RIC Subscription Request" /tmp/gnb.log
python3 ~/fidelity.py snapshot --base http://10.0.2.13:8080/ric/v1 --out p1-before.json
curl -s http://10.0.2.13:8080/ric/v1/restsubscriptions; echo
```

Capture the live per-subscription record, using the REST id from that last
output. This is what a working record looks like, and P3 is read against it.

```
cd ~/submgr-row-evidence && curl -s http://10.0.2.13:8080/ric/v1/get_e2subscriptions/REST_ID_HERE > p1-e2sub-live.json && python3 -m json.tool p1-e2sub-live.json | grep -E "SubRespRcvd|RMRRouteCreated|InstanceId"
```

P1 control. Restart submgr only, leaving the gNB up, then snapshot and
compare. P1 passes if submgr kept the record and indications continue.

```
cd ~/submgr-row-evidence
docker restart ric_submgr >/dev/null && echo "$(date -u +%Y-%m-%dT%H:%M:%S) submgr restarted, node up" | tee -a timeline.txt
sleep 25
python3 ~/fidelity.py snapshot --base http://10.0.2.13:8080/ric/v1 --out p1-after.json && python3 ~/fidelity.py compare p1-before.json p1-after.json
grep -c "RIC Indication Received" ~/submgr-row-evidence/p1-xapp.log
```

## Phase 2, P2 control

Copy the DU log before the node is replaced, or the before state is lost.

```
cd ~/submgr-row-evidence && cp /tmp/gnb.log p1-gnb.log && grep -c "Received RIC Subscription Request" p1-gnb.log
```

Restart the node while submgr stays up. Kill the UE as well, since the pair
has to come back together.

```
sudo -v
sudo pkill -9 -f srsue; sudo pkill -9 -x gnb; sleep 3
echo "$(date -u +%Y-%m-%dT%H:%M:%S) node and UE killed, submgr up" | tee -a ~/submgr-row-evidence/timeline.txt
cd ~/ocudu/build/apps/gnb && ( sudo nohup stdbuf -oL -eL ./gnb -c ~/gnb_zmq.yaml > ~/gnb.console.log 2>&1 < /dev/null & )
sleep 75
grep -E "E2setupResponse|E2 Setup procedure successful" /tmp/gnb.log
```

Snapshot and compare. P2 passes if submgr purged the record. That is the E2
restart handling from commit `c7da4ee` working as designed.

```
cd ~/submgr-row-evidence && python3 ~/fidelity.py snapshot --base http://10.0.2.13:8080/ric/v1 --out p2-after.json && python3 ~/fidelity.py compare p1-after.json p2-after.json
```

Confirm the purge on submgr's own side as well, which is the mechanism rather
than the symptom.

```
docker logs ric_submgr 2>&1 | grep -c "DeleteAllE2Subscriptions"
```

## Phase 3, P3, the row

P2 purged the subscription, so re-establish one first. Bring the UE back,
restart the xApp, confirm all three channels, and snapshot.

```
sudo -v
( sudo nohup stdbuf -oL -eL ~/srsRAN_4G/build/srsue/src/srsue ~/ue_zmq.conf > ~/submgr-row-evidence/p3-ue.log 2>&1 < /dev/null & )
sleep 20
grep -E "PDU Session Establishment" ~/submgr-row-evidence/p3-ue.log
```

```
cd ~/submgr-row-evidence
sudo pkill -9 -f kpm_mon_xapp; sleep 4
( nohup docker exec python_xapp_runner ./kpm_mon_xapp.py --e2_node_id gnbd_001_001_00019b_0 --kpm_report_style 1 --metrics DRB.UEThpDl > p3-xapp.log 2>&1 < /dev/null & )
sleep 30
grep -c "RIC Indication Received" p3-xapp.log
grep -c "Received RIC Subscription Request" /tmp/gnb.log
python3 ~/fidelity.py snapshot --base http://10.0.2.13:8080/ric/v1 --out p3-before.json
```

Capture the live record for this subscription too, with its new REST id.

```
cd ~/submgr-row-evidence && curl -s http://10.0.2.13:8080/ric/v1/get_e2subscriptions/REST_ID_HERE > p3-e2sub-live.json
```

Copy the DU log, then stop submgr. The order matters: submgr must be down
before the node goes, or it witnesses the disconnect and the cell becomes P2.

```
cd ~/submgr-row-evidence
cp /tmp/gnb.log p3-1-before-gnb.log && grep -c "Received RIC Subscription Request" p3-1-before-gnb.log
docker stop ric_submgr >/dev/null && echo "$(date -u +%Y-%m-%dT%H:%M:%S) submgr stopped" | tee -a timeline.txt
```

With submgr down, restart the node and the UE.

```
sudo -v
sudo pkill -9 -f srsue; sudo pkill -9 -x gnb; sleep 3
echo "$(date -u +%Y-%m-%dT%H:%M:%S) node and UE killed while submgr is down" | tee -a ~/submgr-row-evidence/timeline.txt
cd ~/ocudu/build/apps/gnb && ( sudo nohup stdbuf -oL -eL ./gnb -c ~/gnb_zmq.yaml > ~/gnb.console.log 2>&1 < /dev/null & )
sleep 75
echo "$(date -u +%Y-%m-%dT%H:%M:%S) replacement node up" | tee -a ~/submgr-row-evidence/timeline.txt
grep -E "E2setupResponse|E2 Setup procedure successful" /tmp/gnb.log
```

```
sudo -v
( sudo nohup stdbuf -oL -eL ~/srsRAN_4G/build/srsue/src/srsue ~/ue_zmq.conf > ~/submgr-row-evidence/p3-ue2.log 2>&1 < /dev/null & )
sleep 25
grep -E "PDU Session Establishment" ~/submgr-row-evidence/p3-ue2.log
```

If the UE stays at `Attaching UE...`, kill both and start the gNB and then
the UE again. It will not attach to a gNB it did not come up with.

Start submgr and let the restore run.

```
cd ~/submgr-row-evidence
docker start ric_submgr >/dev/null && echo "$(date -u +%Y-%m-%dT%H:%M:%S) submgr started" | tee -a timeline.txt
sleep 25
python3 ~/fidelity.py snapshot --base http://10.0.2.13:8080/ric/v1 --out p3-stale.json
curl -s http://10.0.2.13:8080/ric/v1/restsubscriptions; echo
```

Now all three channels. The cell is **stale** only if submgr lists the
subscription, the DU log for the replacement instance shows zero subscription
requests across its whole life, and no indications are arriving.

```
cd ~/submgr-row-evidence
cp /tmp/gnb.log p3-2-after-gnb.log
echo "subscription requests on the replacement instance: $(grep -c 'Received RIC Subscription Request' p3-2-after-gnb.log)"
echo "setup on the replacement instance:"; grep -E "E2 Setup procedure successful" p3-2-after-gnb.log
echo "indications since the restore: $(grep -c 'RIC Indication Received' p3-xapp.log)"
```

That the DU log contains the replacement instance's own connection setup is
what makes the zero conclusive. If the setup lines are missing, the log does
not cover the instance's whole life and the cell is **error**, not a finding.

Check submgr's side for what it did and did not see. The absence of a
disconnect notification between the subscription and the restore is the
mechanism.

```
cd ~/submgr-row-evidence && docker logs ric_submgr > p3-submgr.log 2>&1
python3 - p3-submgr.log <<'EOF'
import json
import sys
for line in open(sys.argv[1], errors='replace'):
    line = line.strip()
    if not line.startswith('{'):
        continue
    try:
        rec = json.loads(line)
    except Exception:
        continue
    msg = rec.get('msg', '')
    if any(t in msg for t in ('DISCONNECTED', 'ToDb()', 'ReadRESTSubscriptions', 'connection CONNECTED')):
        print(rec.get('mdc', {}).get('time', ''), '|', msg[:95])
EOF
```

Capture the restored record and compare it with the live one from Phase 3.
`RMRRouteCreated` is the field that differs, false on the restored record
against true on the live one. Do not read that as a staleness signal: it also
goes false after a P1 restore where the node never moved and the record is
still valid, so it marks a record as restored from SDL and nothing more.

```
cd ~/submgr-row-evidence && curl -s http://10.0.2.13:8080/ric/v1/get_e2subscriptions/REST_ID_HERE > p3-e2sub-stale.json
python3 -c "
import json
for name in ('p3-e2sub-live.json','p3-e2sub-stale.json'):
    for r in json.load(open(name)):
        print(name,'| SubRespRcvd',r['SubRespRcvd'],'| RMRRouteCreated',r['RMRRouteCreated'],'| InstanceId',r['ReqId']['InstanceId'],'| admitted',r['SubRFMsg']['ActionAdmittedList']['Items'])
"
```

## Phase 4, P4, the consequence

Leave the stale record alone and have the xApp subscribe again from the same
endpoint with the same request.

Kill the xApp with SIGKILL, not Ctrl+C. An interrupt lets it unsubscribe,
which clears the very record under test and destroys the cell.

```
cd ~/submgr-row-evidence
sudo pkill -9 -f kpm_mon_xapp; sleep 4
echo "$(date -u +%Y-%m-%dT%H:%M:%S) xapp SIGKILLed, no unsubscribe sent" | tee -a timeline.txt
( nohup docker exec python_xapp_runner ./kpm_mon_xapp.py --e2_node_id gnbd_001_001_00019b_0 --kpm_report_style 1 --metrics DRB.UEThpDl > p4-xapp.log 2>&1 < /dev/null & )
sleep 30
curl -s http://10.0.2.13:8080/ric/v1/restsubscriptions; echo
```

Two REST ids pointing at the same instance id is the symptom. Then check
whether anything reached the node, and whether anything reaches the xApp.

```
cd ~/submgr-row-evidence
cp /tmp/gnb.log p4-absorb-gnb.log
echo "subscription requests on the live instance: $(grep -c 'Received RIC Subscription Request' p4-absorb-gnb.log)"
echo "indications at the new xApp: $(grep -c 'RIC Indication Received' p4-xapp.log)"
python3 ~/fidelity.py snapshot --base http://10.0.2.13:8080/ric/v1 --out p4-absorbed.json
curl -s http://10.0.2.13:8080/ric/v1/get_e2subscriptions/NEW_REST_ID_HERE > p4-e2sub-absorbed.json
```

The cell is **absorbed** if the xApp was told the subscription succeeded, the
subscription request count did not increase, and no indications arrive. The
mechanism is visible on submgr's side as well: a genuinely new subscription
writes both `WriteRESTSubscriptionToDb` and `WriteSubscriptionToDb`, while an
absorbed one writes only the former.

```
docker logs ric_submgr 2>&1 | grep -o "Write[A-Za-z]*ToDb()" | sort | uniq -c
```

## Phase 5, recovery

Optional, and worth doing once: establish whether anything can clear the
stale record. The xApp cannot. submgr's admin route can.

```
curl -s -X DELETE http://10.0.2.13:8080/ric/v1/delete_all_e2node_subscriptions/gnbd_001_001_00019b_0; echo
sleep 5
curl -s http://10.0.2.13:8080/ric/v1/restsubscriptions; echo
grep -nE "Received RIC Subscription Delete Request|Sending subscription delete failure" /tmp/gnb.log | tail -6
```

The node answers each delete with a failure, since it holds no such
subscription, and submgr removes its own record regardless. The retry
interval follows `e2tSubDelReqTime_ms` and the count follows
`e2tMaxSubDelReqTryCount`, both in submgr's config.

## Trim and publish

The raw set runs to tens of megabytes and none of it belongs in git.

```
docker logs ric_submgr > ~/submgr-row-evidence/final-submgr.log 2>&1
python3 ~/submgr_row_trim.py ~/submgr-row-evidence ~/submgr-row-trimmed
```

Only one `docker logs` dump needs publishing, because the container keeps its
history across restarts and the latest dump is a superset of the earlier
ones. Move the earlier dumps into a `superseded/` subdirectory so the trim
does not stack duplicate sections into one file.

## Stop conditions

- The audit interface not answering in Phase 0. Nothing is measurable.
- P1 or P2 not matching the expected column. The method is wrong, not the
  platform. Post the output and stop.
- Indications never arriving at the Phase 1 baseline. The baseline does not
  exist, so P3 and P4 have nothing to be read against.
- A DU log that does not contain its own instance's connection setup. It does
  not cover the instance's whole life, so a zero count proves nothing.
- Any cell where the channels disagree. That is **error**, and it gets
  re-measured rather than published.
