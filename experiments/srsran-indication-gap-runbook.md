# Runbook: measuring the srsRAN oran-sc-ric indication gap

## What this measures

The `srsran/oran-sc-ric` README records an open issue against its example
xApp: sometimes the xApp has to be restarted before it correctly receives
and displays `RIC_INDICATION` content, and in most cases the E2
subscription procedure executes correctly and the indications do arrive in
the xApp container, confirmed with Wireshark. The README says the issue
will be investigated and fixed.

That is a gap between what the subscription claims and what the xApp
receives, which is the third scorecard's subject. This runbook measures
it on three channels at once, so that no single reading carries a
conclusion:

1. submgr's own record, read through `ricproof-fidelity`.
2. What arrives at the xApp container, read with a capture.
3. What the xApp process prints.

## What was read from the repository first

Read at commit 621ade2 of `srsran/oran-sc-ric`, which pins
`SUBMGR_VER=0.10.1` at `10.0.2.13` and `XAPP_PY_RUNNER_IP=10.0.2.20` in
its `.env`.

Its seed route table, `ric/configs/routes.rtg`, carries this line for
`RIC_INDICATION`:

    rte|12050|10.0.2.20:4560;10.0.2.20:4561;10.0.2.20:4562

RMR's own documentation (`docs/rt_tables.rst` in `ric-plt-lib-rmr`) states
that endpoints inside a group are comma separated and one is chosen
round-robin, while semicolons separate groups, and that a message is sent
to a member selected from each group, so three groups mean three messages
sent. Those three groups are three ports on one container.

`xApps/python/simple_mon_xapp.py` defaults `--rmr_port` to 4561.
`xApps/python/lib/xAppBase.py` defaults `rmr_port` to 4560.

So with one xApp running, every indication is sent three times and two of
the three copies go to ports with no listener.

## The two readings this can support

- **Startup ordering.** The xApp subscribes before the route table is in
  place, so early indications are sent against a table that does not yet
  carry the xApp's line. A restart happens after the table is pushed, so
  it appears to cure the problem.
- **Dead endpoints in the group list.** The sends to the two ports with no
  listener affect the copy that would have reached the xApp.

Both are testable. Neither is assumed below, and the runbook is written so
that a null result is still a result.

## Prerequisites

The lab VM, with `srsran/oran-sc-ric` cloned, plus `srsRAN_Project` and
`srsRAN_4G` built with ZeroMQ support and Open5GS, as that repository's
README describes. `ricproof-fidelity` available, either installed from
ricproof or as `~/fidelity.py`.

Six terminals on the lab VM. T1 holds the RIC, T2 the core network, T3 the
gNB, T4 the UE and T5 the ping that gives the metric a subject. Each of
those five stays occupied by a running process. T6 is where every other
command below is typed, including the xApp.

The submgr REST base used below, `http://10.0.2.13:8080/ric/v1`, is from
`ric/configs/submgr.yaml` in that repository, which sets `local.host` to
`10.0.2.13:8080`.

## Phase 0. Bring the stack up

T1, start the RIC. Watch it reach a steady state before going on.

```
cd ~/oran-sc-ric
docker compose up
```

T2, start the core network.

```
cd ~/srsRAN_Project/docker/
docker compose up --build 5gc
```

T3, start the gNB.

```
cd ~/srsRAN_Project/build/apps/gnb/
sudo ./gnb -c ~/oran-sc-ric/e2-agents/srsRAN/gnb_zmq.yaml
```

Stop condition: if the gNB does not report a connection to both the core
and the RIC, stop here. The RIC uses a 60 second time-to-wait, so after a
disconnection the E2 agent has to wait 60 seconds before it can connect
again.

T4, start the UE.

```
sudo ip netns add ue1
cd ~/srsRAN_4G/build/srsue/src/
sudo ./srsue ~/oran-sc-ric/e2-agents/srsRAN/ue_zmq.conf
```

T5, once the UE has an address, generate traffic so the metric has a
subject. Leave this running for the whole measurement.

```
sudo ip netns exec ue1 ping -i 0.1 10.45.1.1
```

Stop condition: no IP on the UE, usually 10.45.1.2, means the ZMQ link did
not come up. Restart the gNB first and then the UE.

## Phase 1. Record the baseline, before the xApp

Take a snapshot of what submgr holds with no xApp subscribed.

```
mkdir -p ~/srsran-gap-evidence && cd ~/srsran-gap-evidence
ricproof-fidelity snapshot --base http://10.0.2.13:8080/ric/v1 --out p0-no-xapp.json
```

Record which ports have a listener inside the xApp container.

```
docker compose exec python_xapp_runner bash -c "ss -lntup | grep -E '456[012]' || echo 'nothing on 4560-4562'"
```

Write down what that prints. With no xApp running it should print the
fallback line.

## Phase 2. Start the xApp and count both sides

Start the capture first, so nothing is missed.

```
docker compose exec python_xapp_runner bash -c "mkdir -p /opt/xApps/cap"
docker compose exec -d python_xapp_runner bash -c "tcpdump -i any -w /opt/xApps/cap/p2.pcap -U tcp portrange 4560-4562"
```

The capture lands in `xApps/python/cap/` on the host, because that
directory is bind mounted into the container.

If `tcpdump` is absent in the container, capture on the host bridge
instead and note that you did:

```
sudo tcpdump -i any -w ~/srsran-gap-evidence/p2.pcap -U 'host 10.0.2.20 and tcp portrange 4560-4562'
```

In T6, start the xApp exactly as their README gives it, and keep its
output.

```
cd ~/oran-sc-ric
docker compose exec python_xapp_runner ./simple_mon_xapp.py --metrics=DRB.UEThpDl,DRB.UEThpUl 2>&1 | tee ~/srsran-gap-evidence/p2-xapp.log
```

Let it run for five minutes by the clock. Then take the snapshot while it
is still running.

```
cd ~/srsran-gap-evidence
ricproof-fidelity snapshot --base http://10.0.2.13:8080/ric/v1 --out p2-running.json
ricproof-fidelity compare p0-no-xapp.json p2-running.json
```

Then, with the REST id from that snapshot, read the per-subscription
record, which is where `SubRespRcvd` and `RMRRouteCreated` live.

```
curl -s http://10.0.2.13:8080/ric/v1/get_e2subscriptions/REST_ID_HERE > p2-e2sub.json && python3 -m json.tool p2-e2sub.json
```

Stop the xApp with Ctrl+C, then stop the capture and collect it.

```
cd ~/oran-sc-ric
docker compose exec python_xapp_runner pkill tcpdump
cp xApps/python/cap/p2.pcap ~/srsran-gap-evidence/
```

Then count the three channels.

```
cd ~/srsran-gap-evidence
echo "indications the xApp printed:"; grep -c "RIC Indication Received" p2-xapp.log
echo "packets per destination port:"; tshark -r p2.pcap -T fields -e tcp.dstport 2>/dev/null | sort | uniq -c
```

If `tshark` is not installed, `tcpdump -r p2.pcap -nn | awk '{print $5}' | sort | uniq -c` gives the same shape.

## Phase 3. The decisive test

Occupy the two ports that normally have no listener, so that all three
groups in the route line have somewhere to deliver. Leave the xApp's own
port alone.

```
docker compose exec -d python_xapp_runner bash -c "nc -lk -p 4560 > /dev/null"
docker compose exec -d python_xapp_runner bash -c "nc -lk -p 4562 > /dev/null"
docker compose exec python_xapp_runner bash -c "ss -lntup | grep -E '456[012]'"
```

If `nc` is absent, any process that binds and holds the port will do, for
example `python3 -c "import socket;s=socket.socket();s.bind(('0.0.0.0',4560));s.listen(1);input()"`.

Now repeat phase 2 exactly, into a second set of files: start the capture
as `p3.pcap`, run the xApp into `p3-xapp.log`, take a `p3-running.json`
snapshot while it runs, and stop and collect the capture the same way.

```
cd ~/oran-sc-ric
docker compose exec -d python_xapp_runner bash -c "tcpdump -i any -w /opt/xApps/cap/p3.pcap -U tcp portrange 4560-4562"
docker compose exec python_xapp_runner ./simple_mon_xapp.py --metrics=DRB.UEThpDl,DRB.UEThpUl 2>&1 | tee ~/srsran-gap-evidence/p3-xapp.log
```

Five minutes again, same clock, same traffic running. Then count the same
way.

## Phase 4. Repeat the symptom deliberately

Their README says the symptom is intermittent, so one pass of each proves
nothing on its own. Run phase 2 and phase 3 three times each, alternating,
and record the printed indication count for all six runs in a table. The
comparison that matters is the phase 2 counts against the phase 3 counts,
not any single run.

Going back to phase 2 conditions means releasing the two held ports
first, and confirming they are free before the next run.

```
cd ~/oran-sc-ric
docker compose exec python_xapp_runner pkill -f "nc -lk"
docker compose exec python_xapp_runner bash -c "ss -lntup | grep -E '456[012]' || echo 'nothing on 4560-4562'"
```

## How to read the result

- Phase 2 prints few or no indications while the capture shows them
  arriving on 4561, and phase 3 prints them steadily: the dead endpoints
  in the group list are implicated, and the route line is the thing to
  report.
- Both phases print them steadily and the symptom never appears: the
  symptom needs a different trigger, and what you have is a measurement of
  the route line's behaviour rather than a cause. Report that honestly or
  not at all.
- The snapshots show submgr's record intact across every run: that is the
  point worth stating either way, because it separates a subscription that
  submgr still holds from indications a subscriber actually receives.

## What goes in the issue

Nothing until the six runs are in. The issue then carries the counts, the
capture summary per port, the snapshot pair showing submgr's record was
intact throughout, and the route table line with the RMR documentation
reference. It states what was measured and asks the maintainers whether
the three groups are intended, rather than asserting a cause.
