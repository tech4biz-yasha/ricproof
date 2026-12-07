# ricproof: RIC control-loop evidence conformance suite
# Copyright (c) 2026 Yasha Khandelwal <yasha.khandelwal@tech4biz.io>
# SPDX-License-Identifier: Apache-2.0
"""Snapshot and compare what submgr believes its subscriptions are.

The near-RT RIC's subscription manager keeps subscription records in SDL and
restores them at startup. This reads its own audit endpoints so a snapshot
taken before an event can be compared with one taken after, which is what
turns "submgr still lists it" into evidence.

Endpoints are the ones submgr registers in pkg/control/control.go:

    GET /ric/v1/restsubscriptions
    GET /ric/v1/get_all_e2nodes
    GET /ric/v1/get_e2node_rest_subscriptions/{ranName}
    GET /ric/v1/get_e2subscriptions/{restId}

The comparison is a function, not a print, so that the reading a snapshot
pair supports can be asserted in a test rather than read off a terminal.

Usage:
    ricproof-fidelity snapshot --base http://HOST:8080/ric/v1 --out before.json
    ricproof-fidelity snapshot --base http://HOST:8080/ric/v1 --out after.json
    ricproof-fidelity compare before.json after.json
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

#: submgr's REST service as deployed in the O-RAN SC near-RT RIC. The host is
#: deployment specific, so this default only covers a port-forwarded or local
#: submgr; pass --base for anything else.
DEFAULT_BASE = "http://localhost:8080/ric/v1"
TIMEOUT_S = 10


def get_json(url, timeout=TIMEOUT_S):
    """Fetch one endpoint. Returns (parsed, error_string)."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as exc:
        return None, "HTTP {} {}".format(exc.code, url)
    except urllib.error.URLError as exc:
        return None, "unreachable {} ({})".format(url, exc.reason)
    except OSError as exc:
        return None, "error {} ({})".format(url, exc)

    if body == "":
        return None, None
    try:
        return json.loads(body), None
    except json.JSONDecodeError:
        return body, None


def take_snapshot(base, fetch=get_json):
    """Collect every audit view submgr offers, plus per-node detail.

    fetch is injectable so a test can drive this without a live submgr.
    """
    base = base.rstrip("/")
    snap = {"base": base, "errors": []}

    rest_subs, err = fetch(base + "/restsubscriptions")
    if err is not None:
        snap["errors"].append(err)
    snap["rest_subscriptions"] = rest_subs

    nodes, err = fetch(base + "/get_all_e2nodes")
    if err is not None:
        snap["errors"].append(err)
    snap["e2_nodes"] = nodes

    xapps, err = fetch(base + "/get_all_xapps")
    if err is not None:
        snap["errors"].append(err)
    snap["xapps"] = xapps

    per_node = {}
    for name in sorted(node_names({"e2_nodes": nodes})):
        detail, err = fetch(base + "/get_e2node_rest_subscriptions/" + name)
        if err is not None:
            snap["errors"].append(err)
        per_node[name] = detail
    snap["per_node_rest_subscriptions"] = per_node

    return snap


def subscription_ids(snap):
    """Pull a comparable set of REST subscription ids out of a snapshot."""
    ids = set()
    rest = snap.get("rest_subscriptions")
    if isinstance(rest, dict):
        for key in rest:
            ids.add(str(key))
    elif isinstance(rest, list):
        for item in rest:
            if isinstance(item, dict):
                for field in ("SubscriptionID", "subscriptionId", "RestSubsId"):
                    if field in item:
                        ids.add(str(item[field]))
                        break
            else:
                ids.add(str(item))
    return ids


def node_names(snap):
    nodes = snap.get("e2_nodes")
    if isinstance(nodes, dict):
        return set(nodes.keys())
    if isinstance(nodes, list):
        return {str(n) for n in nodes}
    return set()


#: What a before/after pair of snapshots supports saying, keyed by outcome.
#: Nothing here is a verdict on the platform: a surviving record is only
#: evidence once it is read against the node and the xApp.
READINGS = {
    "all_survived": (
        "submgr still claims every subscription it claimed before.\n"
        "  Whether that is correct depends on the node: compare against\n"
        "  the DU log for 'Received RIC Subscription Request' and against\n"
        "  whether indications are arriving at the xApp."
    ),
    "all_dropped": "submgr dropped every subscription it had.",
    "partial": "submgr dropped some and kept others.",
    "empty": "submgr had no subscriptions to keep or drop.",
}


def compare(before, after):
    """Compare two snapshots and return the reading, without printing it."""
    before_ids = subscription_ids(before)
    after_ids = subscription_ids(after)

    survived = sorted(before_ids & after_ids)
    dropped = sorted(before_ids - after_ids)
    added = sorted(after_ids - before_ids)

    if survived and not dropped:
        reading = "all_survived"
    elif dropped and not survived:
        reading = "all_dropped"
    elif dropped and survived:
        reading = "partial"
    else:
        reading = "empty"

    return {
        "before_count": len(before_ids),
        "after_count": len(after_ids),
        "before_nodes": sorted(node_names(before)),
        "after_nodes": sorted(node_names(after)),
        "survived": survived,
        "dropped": dropped,
        "added": added,
        "reading": reading,
    }


def format_comparison(result):
    lines = [
        "before: {} subscription(s), nodes {}".format(
            result["before_count"], result["before_nodes"]),
        "after:  {} subscription(s), nodes {}".format(
            result["after_count"], result["after_nodes"]),
        "",
        "survived: {}".format(result["survived"] or "none"),
        "dropped:  {}".format(result["dropped"] or "none"),
        "added:    {}".format(result["added"] or "none"),
        "",
        "reading:",
        "  " + READINGS[result["reading"]],
    ]
    return "\n".join(lines)


def cmd_snapshot(args):
    snap = take_snapshot(args.base)
    text = json.dumps(snap, indent=1, sort_keys=True)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text + "\n")
        print("wrote {}".format(args.out))
    else:
        print(text)

    if snap["errors"]:
        print("\nendpoint errors:", file=sys.stderr)
        for item in snap["errors"]:
            print("  " + item, file=sys.stderr)
        return 2
    print("\nsubmgr reports {} REST subscription(s) across {} node(s)".format(
        len(subscription_ids(snap)), len(node_names(snap))))
    return 0


def cmd_compare(args):
    with open(args.before, encoding="utf-8") as handle:
        before = json.load(handle)
    with open(args.after, encoding="utf-8") as handle:
        after = json.load(handle)
    print(format_comparison(compare(before, after)))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="ricproof-fidelity",
        description="snapshot and compare submgr's own subscription records")
    sub = parser.add_subparsers(dest="command", required=True)

    p_snap = sub.add_parser("snapshot", help="read submgr's audit endpoints")
    p_snap.add_argument("--base", default=DEFAULT_BASE,
                        help="submgr REST base (default {})".format(DEFAULT_BASE))
    p_snap.add_argument("--out", help="write the snapshot to this file")
    p_snap.set_defaults(func=cmd_snapshot)

    p_cmp = sub.add_parser("compare", help="compare two snapshots")
    p_cmp.add_argument("before")
    p_cmp.add_argument("after")
    p_cmp.set_defaults(func=cmd_compare)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
