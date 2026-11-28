#!/usr/bin/env python3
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

Usage:
    submgr_subscription_audit.py snapshot --out before.json
    submgr_subscription_audit.py snapshot --out after.json
    submgr_subscription_audit.py compare before.json after.json
"""

import argparse
import json
import sys
import urllib.error
import urllib.request

DEFAULT_BASE = "http://10.0.2.13:8080/ric/v1"
TIMEOUT_S = 10


def get_json(url):
    """Fetch one endpoint. Returns (parsed, error_string)."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_S) as resp:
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


def take_snapshot(base):
    """Collect every audit view submgr offers, plus per-node detail."""
    snap = {"base": base, "errors": []}

    rest_subs, err = get_json(base + "/restsubscriptions")
    if err is not None:
        snap["errors"].append(err)
    snap["rest_subscriptions"] = rest_subs

    nodes, err = get_json(base + "/get_all_e2nodes")
    if err is not None:
        snap["errors"].append(err)
    snap["e2_nodes"] = nodes

    xapps, err = get_json(base + "/get_all_xapps")
    if err is not None:
        snap["errors"].append(err)
    snap["xapps"] = xapps

    per_node = {}
    node_names = []
    if isinstance(nodes, dict):
        node_names = sorted(nodes.keys())
    elif isinstance(nodes, list):
        node_names = [str(n) for n in nodes]

    for name in node_names:
        detail, err = get_json(base + "/get_e2node_rest_subscriptions/" + name)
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


def cmd_snapshot(args):
    snap = take_snapshot(args.base.rstrip("/"))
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
    ids = subscription_ids(snap)
    print("\nsubmgr reports {} REST subscription(s) across {} node(s)".format(
        len(ids), len(node_names(snap))))
    return 0


def cmd_compare(args):
    with open(args.before, encoding="utf-8") as handle:
        before = json.load(handle)
    with open(args.after, encoding="utf-8") as handle:
        after = json.load(handle)

    before_ids = subscription_ids(before)
    after_ids = subscription_ids(after)

    print("before: {} subscription(s), nodes {}".format(
        len(before_ids), sorted(node_names(before))))
    print("after:  {} subscription(s), nodes {}".format(
        len(after_ids), sorted(node_names(after))))

    survived = sorted(before_ids & after_ids)
    dropped = sorted(before_ids - after_ids)
    added = sorted(after_ids - before_ids)

    print("\nsurvived: {}".format(survived if survived else "none"))
    print("dropped:  {}".format(dropped if dropped else "none"))
    print("added:    {}".format(added if added else "none"))

    print("\nreading:")
    if survived and not dropped:
        print("  submgr still claims every subscription it claimed before.")
        print("  Whether that is correct depends on the node: compare against")
        print("  the DU log for 'Received RIC Subscription Request' and against")
        print("  whether indications are arriving at the xApp.")
    elif dropped and not survived:
        print("  submgr dropped every subscription it had.")
    elif dropped and survived:
        print("  submgr dropped some and kept others.")
    else:
        print("  submgr had no subscriptions to keep or drop.")
    return 0


def main():
    parser = argparse.ArgumentParser(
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

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
