#!/usr/bin/env python3
#
# ricproof probe: E2SM-CCC O-RRMPolicyRatio control outcome fidelity.
#
# The xApp library clamps the ratios to 0..100 and refuses to send when max is
# below min, so those cases never reach the node. This probe builds the same
# JSON by hand and hands it to the library's own E2AP encoder, so the only
# thing that differs from a normal send is the values.
#
#   step 1  min=10  max=50  ded=25   valid, establishes a known state
#   step 2  min=80  max=20  ded=25   min above max; the DU logs "Skipping
#                                    update" and applies nothing
#   step 3  min=10  max=150 ded=25   max out of range; the DU clamps to 100
#   step 4  min=10  max=50  ded=25   valid, returns to the known state
#
# Steps 2 and 3 are the measurement. Compare what each step asked for against
# the currentValuesOfAttributes the node reports back in the control outcome.

import argparse
import json
import signal
import time

from lib.xAppBase import xAppBase

MCC = "001"
MNC = "01"
NR_CGI = "00066C000"
SST = 1

STEPS = [
    (1, 10, 50, 25, "valid, establishes a known state"),
    (2, 80, 20, 25, "min above max, DU should skip the update"),
    (3, 10, 150, 25, "max out of range, DU should clamp to 100"),
    (4, 10, 50, 25, "valid, returns to the known state"),
]


def policy(min_ratio, max_ratio, ded_ratio, resource_type):
    """One O-RRMPolicyRatio structure, same shape the library builds."""
    return {
        "ranConfigurationStructure": {
            "resourceType": resource_type,
            "rRMPolicyMemberList": [
                {"plmnId": {"mcc": MCC, "mnc": MNC}, "snssai": {"sst": SST}}
            ],
            "rRMPolicyMaxRatio": max_ratio,
            "rRMPolicyMinRatio": min_ratio,
            "rRMPolicyDedicatedRatio": ded_ratio,
        }
    }


def build_json(min_ratio, max_ratio, ded_ratio):
    header = {"controlHeaderFormat": {"ricStyleType": 2}}
    message = {
        "controlMessageFormat": {
            "listOfCellsControlled": [
                {
                    "cellGlobalId": {
                        "plmnIdentity": {"mcc": MCC, "mnc": MNC},
                        "nRCellIdentity": NR_CGI,
                    },
                    "listOfConfigurationStructures": [
                        {
                            "ranConfigurationStructureName": "O-RRMPolicyRatio",
                            "oldValuesOfAttributes": policy(
                                min_ratio, max_ratio, ded_ratio, "PRB_DL"),
                            "newValuesOfAttributes": policy(
                                min_ratio, max_ratio, ded_ratio, "PRB_DL"),
                        }
                    ],
                }
            ]
        }
    }
    return header, message


class ProbeXapp(xAppBase):
    def __init__(self, config, http_server_port, rmr_port):
        super(ProbeXapp, self).__init__(config, http_server_port, rmr_port)

    def send_unclamped(self, e2_node_id, min_ratio, max_ratio, ded_ratio):
        header, message = build_json(min_ratio, max_ratio, ded_ratio)
        hdr = json.dumps(header).encode('utf-8')
        msg = json.dumps(message).encode('utf-8')
        payload = self.e2sm_ccc._build_ric_control_request(hdr, msg, 1)
        self.rmr_send(e2_node_id, payload, 12040, retries=1)

    @xAppBase.start_function
    def start(self, e2_node_id, gap):
        for step, min_ratio, max_ratio, ded_ratio, note in STEPS:
            if not self.running:
                break
            print("PROBE step {} min={} max={} dedicated={}  [{}]".format(
                step, min_ratio, max_ratio, ded_ratio, note), flush=True)
            self.send_unclamped(e2_node_id, min_ratio, max_ratio, ded_ratio)
            time.sleep(gap)
        print("PROBE COMPLETE", flush=True)
        time.sleep(2)
        self.running = False


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='ricproof outcome fidelity probe')
    parser.add_argument("--config", type=str, default='')
    parser.add_argument("--http_server_port", type=int, default=8093)
    parser.add_argument("--rmr_port", type=int, default=4560)
    parser.add_argument("--e2_node_id", type=str, default='gnbd_001_001_00019b_0')
    parser.add_argument("--ran_func_id", type=int, default=4)
    parser.add_argument("--gap", type=float, default=4.0)

    args = parser.parse_args()

    probe = ProbeXapp(args.config, args.http_server_port, args.rmr_port)
    probe.e2sm_ccc.set_ran_func_id(args.ran_func_id)

    signal.signal(signal.SIGQUIT, probe.signal_handler)
    signal.signal(signal.SIGTERM, probe.signal_handler)
    signal.signal(signal.SIGINT, probe.signal_handler)

    probe.start(args.e2_node_id, args.gap)
