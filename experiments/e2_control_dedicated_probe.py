#!/usr/bin/env python3
#
# ricproof probe: E2SM-CCC O-RRMPolicyRatio, dedicated-ratio apply check.
#
# Sends four control requests against one cell and one policy member.
#   step 1  min=10 max=50 ded=20   min/max differ from the running config, so the
#                                  policy is pushed toward the scheduler
#   step 2  min=10 max=50 ded=80   min/max identical to step 1, only the dedicated
#                                  ratio differs, so nothing is pushed
#   step 3  min=10 max=50 ded=30   same again, with a third dedicated value
#   step 4  min=20 max=60 ded=30   min/max differ again, so the policy is pushed
#
# Steps 2 and 3 are the measurement. Step 4 is the control.

import time
import argparse
import signal
from lib.xAppBase import xAppBase

STEPS = [
    (1, 10, 50, 20, "min/max changed, expect a scheduler push"),
    (2, 10, 50, 80, "min/max unchanged, only dedicated differs"),
    (3, 10, 50, 30, "min/max unchanged, only dedicated differs"),
    (4, 20, 60, 30, "min/max changed, expect a scheduler push"),
]


class ProbeXapp(xAppBase):
    def __init__(self, config, http_server_port, rmr_port):
        super(ProbeXapp, self).__init__(config, http_server_port, rmr_port)

    @xAppBase.start_function
    def start(self, e2_node_id, gap):
        for step, min_ratio, max_ratio, ded_ratio, note in STEPS:
            if not self.running:
                break
            print("PROBE step {} min={} max={} dedicated={}  [{}]".format(
                step, min_ratio, max_ratio, ded_ratio, note), flush=True)
            self.e2sm_ccc.control_o_rrm_policy_ratio(
                e2_node_id, min_ratio, max_ratio, dedicated_prb_ratio=ded_ratio, ack_request=1)
            time.sleep(gap)
        print("PROBE COMPLETE", flush=True)
        time.sleep(2)
        self.running = False


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='ricproof dedicated-ratio probe')
    parser.add_argument("--config", type=str, default='', help="xApp config file path")
    parser.add_argument("--http_server_port", type=int, default=8092, help="HTTP server listen port")
    parser.add_argument("--rmr_port", type=int, default=4560, help="RMR port")
    parser.add_argument("--e2_node_id", type=str, default='gnbd_001_001_00019b_0', help="E2 Node ID")
    parser.add_argument("--ran_func_id", type=int, default=4, help="E2SM-CCC RAN function ID")
    parser.add_argument("--gap", type=float, default=4.0, help="Seconds between steps")

    args = parser.parse_args()

    probe = ProbeXapp(args.config, args.http_server_port, args.rmr_port)
    probe.e2sm_ccc.set_ran_func_id(args.ran_func_id)

    signal.signal(signal.SIGQUIT, probe.signal_handler)
    signal.signal(signal.SIGTERM, probe.signal_handler)
    signal.signal(signal.SIGINT, probe.signal_handler)

    probe.start(args.e2_node_id, args.gap)
