# ricproof: RIC control-loop evidence conformance suite
# Copyright (c) 2026 Yasha Khandelwal <yasha.khandelwal@tech4biz.io>
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the submgr subscription fidelity tool.

These need no lab and talk to no submgr. They cover two things:

  1. That the response shapes submgr's audit endpoints actually return
     are parsed the way this tool claims to parse them. The fixtures are
     copied from what the handlers in ric-plt/submgr marshal
     (pkg/control: registry.go, e2if_state.go, debug_rest_if.go), not
     from a convenience form.
  2. That compare() reaches the right reading for the situations the
     submgr row turns on:

       stale  - the E2 node restarted and lost the subscription, and
                submgr still lists it. The reading is all_survived,
                which means nothing until it is read against the DU log
                and the xApp.
       purged - submgr dropped the record because the node lost it.
                The reading is all_dropped.

What these tests do not do is detect a change upstream. The fixtures are
frozen copies, so a submgr release that changes a response shape will
not fail anything here; it will make these fixtures stale. The live
check is the runbook in experiments/, run against a deployed RIC, and
the shapes are re-read from submgr when the row is re-measured.
"""

from __future__ import annotations

import json

import pytest

from ricproof.fidelity import (
    READINGS,
    compare,
    format_comparison,
    node_names,
    subscription_ids,
    take_snapshot,
)

RAN_NAME = "gnbd_001_001_00019b_0"

# GET /ric/v1/restsubscriptions returns json.Marshal of
# map[string]*RESTSubscription. Go marshals exported fields only, so
# xAppServiceName, xAppRmrEndPoint, xAppIdToE2Id and lastReqMd5sum of
# that struct do not appear in the body. Created is written by submgr
# with the layout "2006-01-02 15:04:05.000" in its own local time.
REST_SUBS_TWO = {
    "restsub-1": {
        "Created": "2026-11-02 11:20:41.113",
        "Meid": RAN_NAME,
        "InstanceIds": [1],
        "SubReqOngoing": False,
        "SubDelReqOngoing": False,
    },
    "restsub-2": {
        "Created": "2026-11-02 11:21:08.902",
        "Meid": RAN_NAME,
        "InstanceIds": [2],
        "SubReqOngoing": False,
        "SubDelReqOngoing": False,
    },
}

# GET /ric/v1/get_all_e2nodes returns json.Marshal of a []string built
# from E2IfState.NbIdMap. The slice is declared and never initialised,
# so with no connected node the body is the literal null, not [].
NODES_ONE = [RAN_NAME]
NODES_NONE = None

# GET /ric/v1/get_all_xapps returns json.Marshal of a map[string]string
# keyed and valued by the xApp service name.
XAPPS_ONE = {"localhost": "localhost"}


def snapshot_of(rest, nodes):
    """Build a snapshot the way take_snapshot would, without a submgr."""
    return {
        "base": "http://submgr.test/ric/v1",
        "errors": [],
        "rest_subscriptions": rest,
        "e2_nodes": nodes,
        "xapps": XAPPS_ONE,
        "per_node_rest_subscriptions": {},
    }


def test_subscription_ids_reads_the_map_submgr_returns():
    assert subscription_ids(snapshot_of(REST_SUBS_TWO, NODES_ONE)) == {"restsub-1", "restsub-2"}


def test_subscription_ids_reads_a_list_response_too():
    """Defensive: submgr returns a map today, so this covers the other branch."""
    listed = [{"SubscriptionID": "restsub-1"}, {"subscriptionId": "restsub-2"}, {"RestSubsId": "restsub-3"}]
    assert subscription_ids(snapshot_of(listed, NODES_ONE)) == {"restsub-1", "restsub-2", "restsub-3"}


def test_subscription_ids_of_an_empty_or_absent_body_is_empty():
    assert subscription_ids(snapshot_of(None, NODES_NONE)) == set()
    assert subscription_ids(snapshot_of({}, NODES_ONE)) == set()
    assert subscription_ids({}) == set()


def test_node_names_reads_the_list_submgr_returns():
    assert node_names(snapshot_of(None, NODES_ONE)) == {RAN_NAME}
    assert node_names(snapshot_of(None, ["gnb_a", "gnb_b"])) == {"gnb_a", "gnb_b"}


def test_node_names_of_the_null_body_is_empty():
    """No connected E2 node: submgr marshals a nil slice, so the body is null."""
    assert node_names(snapshot_of(None, NODES_NONE)) == set()


def test_node_names_reads_a_map_response_too():
    """Defensive: submgr returns a list today, so this covers the other branch."""
    assert node_names(snapshot_of(None, {"gnb_a": "gnb_a", "gnb_b": "gnb_b"})) == {"gnb_a", "gnb_b"}


def test_take_snapshot_reads_every_endpoint_and_follows_each_node():
    calls = []

    # GET /ric/v1/get_e2node_rest_subscriptions/{ranName} returns the same
    # RESTSubscription objects, filtered on Meid.
    per_node_body = {"restsub-1": REST_SUBS_TWO["restsub-1"], "restsub-2": REST_SUBS_TWO["restsub-2"]}

    def fetch(url, timeout=None):
        calls.append(url)
        if url.endswith("/restsubscriptions"):
            return REST_SUBS_TWO, None
        if url.endswith("/get_all_e2nodes"):
            return NODES_ONE, None
        if url.endswith("/get_all_xapps"):
            return XAPPS_ONE, None
        if url.endswith("/get_e2node_rest_subscriptions/" + RAN_NAME):
            return per_node_body, None
        raise AssertionError("unexpected endpoint " + url)

    snap = take_snapshot("http://submgr.test/ric/v1/", fetch=fetch)

    assert snap["base"] == "http://submgr.test/ric/v1"
    assert snap["errors"] == []
    assert snap["rest_subscriptions"] == REST_SUBS_TWO
    assert snap["per_node_rest_subscriptions"] == {RAN_NAME: per_node_body}
    assert calls == [
        "http://submgr.test/ric/v1/restsubscriptions",
        "http://submgr.test/ric/v1/get_all_e2nodes",
        "http://submgr.test/ric/v1/get_all_xapps",
        "http://submgr.test/ric/v1/get_e2node_rest_subscriptions/" + RAN_NAME,
    ]
    assert json.loads(json.dumps(snap)) == snap


def test_take_snapshot_follows_no_node_when_the_body_is_null():
    def fetch(url, timeout=None):
        if url.endswith("/get_all_e2nodes"):
            return NODES_NONE, None
        if url.endswith("/restsubscriptions"):
            return REST_SUBS_TWO, None
        return XAPPS_ONE, None

    snap = take_snapshot("http://submgr.test/ric/v1", fetch=fetch)

    assert snap["e2_nodes"] is None
    assert snap["per_node_rest_subscriptions"] == {}
    assert subscription_ids(snap) == {"restsub-1", "restsub-2"}


def test_take_snapshot_records_endpoint_errors_instead_of_raising():
    def fetch(url, timeout=None):
        if url.endswith("/get_all_e2nodes"):
            return None, "unreachable {} (timed out)".format(url)
        return None, None

    snap = take_snapshot("http://submgr.test/ric/v1", fetch=fetch)

    assert len(snap["errors"]) == 1
    assert snap["errors"][0].startswith("unreachable ")
    assert snap["e2_nodes"] is None
    assert snap["per_node_rest_subscriptions"] == {}


def test_stale_pair_reads_all_survived():
    """The node restarted and lost the subscriptions; submgr still lists them."""
    result = compare(snapshot_of(REST_SUBS_TWO, NODES_ONE), snapshot_of(REST_SUBS_TWO, NODES_ONE))

    assert result["reading"] == "all_survived"
    assert result["survived"] == ["restsub-1", "restsub-2"]
    assert result["dropped"] == []
    assert result["added"] == []
    assert result["before_count"] == 2
    assert result["after_count"] == 2


def test_purged_pair_reads_all_dropped():
    """submgr dropped the records because the node lost them."""
    result = compare(snapshot_of(REST_SUBS_TWO, NODES_ONE), snapshot_of({}, NODES_ONE))

    assert result["reading"] == "all_dropped"
    assert result["dropped"] == ["restsub-1", "restsub-2"]
    assert result["survived"] == []


def test_one_kept_one_dropped_reads_partial():
    after = {"restsub-2": REST_SUBS_TWO["restsub-2"]}
    result = compare(snapshot_of(REST_SUBS_TWO, NODES_ONE), snapshot_of(after, NODES_ONE))

    assert result["reading"] == "partial"
    assert result["survived"] == ["restsub-2"]
    assert result["dropped"] == ["restsub-1"]


def test_nothing_before_or_after_reads_empty():
    result = compare(snapshot_of({}, NODES_ONE), snapshot_of({}, NODES_ONE))

    assert result["reading"] == "empty"
    assert result["survived"] == [] and result["dropped"] == []


def test_a_resubscription_after_a_purge_is_added_not_survived():
    """The xApp subscribes again after a purge and submgr issues a new id."""
    after = {"restsub-9": dict(REST_SUBS_TWO["restsub-1"], InstanceIds=[9])}
    result = compare(snapshot_of(REST_SUBS_TWO, NODES_ONE), snapshot_of(after, NODES_ONE))

    assert result["reading"] == "all_dropped"
    assert result["added"] == ["restsub-9"]
    assert result["survived"] == []


def test_node_lists_are_carried_into_the_result():
    before = snapshot_of(REST_SUBS_TWO, ["gnb_b", "gnb_a"])
    after = snapshot_of(REST_SUBS_TWO, ["gnb_a"])

    result = compare(before, after)

    assert result["before_nodes"] == ["gnb_a", "gnb_b"]
    assert result["after_nodes"] == ["gnb_a"]


@pytest.mark.parametrize("reading", sorted(READINGS))
def test_every_reading_has_wording_and_formats(reading):
    result = compare(snapshot_of({}, NODES_NONE), snapshot_of({}, NODES_NONE))
    result["reading"] = reading
    text = format_comparison(result)
    assert READINGS[reading].splitlines()[0] in text
