#!/usr/bin/env python3
"""Cut the raw submgr-row evidence down to what belongs in the repo.

The raw set is a few tens of megabytes: full DU logs, full submgr logs in
JSON-per-line form, xApp console output and pcaps. None of that belongs in
git. This pulls out the lines that carry the result and writes them as small
readable files, the same way the e2-control-applied row was published.

Run it on the measuring host:

    submgr_row_trim.py ~/submgr-row-evidence ~/submgr-row-trimmed
"""

import argparse
import json
import pathlib
import sys

# DU-side lines that carry the result. Substring match, case sensitive.
DU_KEEP = (
    "E2 Setup procedure successful",
    "E2AP Setup Procedure",
    "E2AP msg",
    "E2 Setup: node component config",
    "Trying to establish E2 connection",
    "Received RIC Subscription Request",
    "Received RIC Subscription Delete Request",
    "Sending subscription delete failure",
    "Subscription Setup Procedure",
    "Subscription Delete Procedure",
    "RIC Connection Setup Routine",
    "Connection to Near-RT-RIC",
    "Added supported RAN function",
    "Added RAN function OID",
    "Generate RAN function definition",
    "Indication",
)

# submgr-side messages that carry the result.
SUBMGR_KEEP = (
    "E2 connection CONNECTED",
    "E2 DISCONNECTED",
    "E2 CONNECTED",
    "RAN_CONNECTION_STATUS_CHANGE",
    "DeleteAllE2Subscriptions",
    "readSubsFromDb",
    "ReadRESTSubscriptions",
    "ReadE2Subscriptions",
    "WriteRESTSubscriptionToDb",
    "WriteSubscriptionToDb",
    "Sending successful REST notification",
    "Releasing transaction duplicate blocker",
    "Storing md5sum for a processed request",
    "Attempted to delete a cached md5sum",
    "Subscription route delete",
    "Deleteting instanceId",
    "Deleted REST subscription successfully",
)

# xApp console lines worth keeping verbatim. Indications are counted rather
# than kept, because one run produces hundreds of identical metric blocks.
XAPP_KEEP = (
    "RMR",
    "Subscription",
    "subscription",
    "SUCCESS",
    "FAIL",
    "rror",
    "xception",
)

INDICATION_MARK = "RIC Indication Received"

# Fields of the per-subscription records that carry the result. The full
# records hold base64 ASN.1 blobs that add nothing a reader can check.
E2SUB_FIELDS = (
    "SubRespRcvd",
    "RMRRouteCreated",
    "OngoingReqCount",
    "OngoingDelCount",
    "RetryFromXapp",
    "DeleteFromDb",
)


def trim_du_log(path, out_handle, label):
    """Keep only the DU lines named in DU_KEEP."""
    kept = 0
    out_handle.write("\n===== {} ({}) =====\n".format(label, path.name))
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if any(token in line for token in DU_KEEP):
                    out_handle.write(line.rstrip() + "\n")
                    kept += 1
    except OSError as exc:
        out_handle.write("could not read: {}\n".format(exc))
        return 0
    out_handle.write("-- {} line(s) kept --\n".format(kept))
    return kept


def trim_submgr_log(path, out_handle, label):
    """Flatten submgr's JSON-per-line log to time | level | message."""
    kept = 0
    out_handle.write("\n===== {} ({}) =====\n".format(label, path.name))
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                msg = rec.get("msg", "")
                if not any(token in msg for token in SUBMGR_KEEP):
                    continue
                stamp = rec.get("mdc", {}).get("time", "")
                level = rec.get("crit", "")
                out_handle.write("{} | {:<5} | {}\n".format(stamp, level, msg))
                kept += 1
    except OSError as exc:
        out_handle.write("could not read: {}\n".format(exc))
        return 0
    out_handle.write("-- {} line(s) kept --\n".format(kept))
    return kept


def trim_xapp_log(path, out_handle, label):
    """Keep the xApp's own lines and count indications rather than keep them.

    Whether indications arrived at all is the point of this channel. Keeping
    hundreds of identical metric blocks would bury it.
    """
    out_handle.write("\n===== {} ({}) =====\n".format(label, path.name))
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        out_handle.write("could not read: {}\n".format(exc))
        return 0

    indications = sum(1 for line in lines if INDICATION_MARK in line)
    out_handle.write("total lines: {}\n".format(len(lines)))
    out_handle.write("{} count: {}\n".format(INDICATION_MARK, indications))
    out_handle.write("-- the xApp's own lines --\n")
    kept = 0
    for line in lines:
        if INDICATION_MARK in line:
            continue
        if any(token in line for token in XAPP_KEEP):
            out_handle.write(line.rstrip() + "\n")
            kept += 1
    if indications:
        first = next(line for line in lines if INDICATION_MARK in line)
        out_handle.write("-- first indication, verbatim --\n")
        out_handle.write(first.rstrip() + "\n")
    out_handle.write("-- {} own line(s) kept --\n".format(kept))
    return indications


def collect_snapshots(src, out_path):
    """Gather the registry snapshot JSONs into one labelled document."""
    bundle = {}
    for path in sorted(src.glob("*.json")):
        if "e2sub" in path.name:
            continue
        try:
            with path.open(encoding="utf-8") as handle:
                bundle[path.name] = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            bundle[path.name] = {"error": str(exc)}
    with out_path.open("w", encoding="utf-8") as handle:
        json.dump(bundle, handle, indent=1, sort_keys=True)
        handle.write("\n")
    return len(bundle)


def collect_e2sub_records(src, out_path):
    """Reduce the per-subscription records to the fields a reader can check."""
    bundle = {}
    for path in sorted(src.glob("*e2sub*.json")):
        try:
            with path.open(encoding="utf-8") as handle:
                records = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            bundle[path.name] = {"error": str(exc)}
            continue
        if not isinstance(records, list):
            bundle[path.name] = {"error": "expected a list of records"}
            continue
        reduced = []
        for rec in records:
            if not isinstance(rec, dict):
                continue
            item = {key: rec.get(key) for key in E2SUB_FIELDS}
            req = rec.get("ReqId") or {}
            item["ReqId.Id"] = req.get("Id")
            item["ReqId.InstanceId"] = req.get("InstanceId")
            meid = rec.get("Meid") or {}
            item["Meid.RanName"] = meid.get("RanName")
            subrf = rec.get("SubRFMsg") or {}
            admitted = (subrf.get("ActionAdmittedList") or {}).get("Items")
            item["ActionAdmittedList.Items"] = admitted
            subreq = rec.get("SubReqMsg") or {}
            item["SubReqMsg.FunctionId"] = subreq.get("FunctionId")
            setups = subreq.get("ActionSetups") or []
            item["SubReqMsg.ActionSetupCount"] = len(setups)
            reduced.append(item)
        bundle[path.name] = reduced
    with out_path.open("w", encoding="utf-8") as handle:
        json.dump(bundle, handle, indent=1, sort_keys=True)
        handle.write("\n")
    return len(bundle)


def copy_timeline(src, out_path):
    """Copy the operator timeline, labelled for what it is."""
    sources = sorted(src.glob("*timeline.txt"))
    if not sources:
        return 0
    with out_path.open("w", encoding="utf-8") as handle:
        handle.write("Operator actions, recorded in UTC as each one was run.\n")
        handle.write("This is a record of what was done to the system, not\n")
        handle.write("output from any component. Every component timestamp\n")
        handle.write("quoted in the row comes from the DU or submgr logs.\n")
        for path in sources:
            handle.write("\n===== {} =====\n".format(path.name))
            handle.write(path.read_text(encoding="utf-8", errors="replace"))
    return len(sources)


def main():
    parser = argparse.ArgumentParser(
        description="trim raw submgr-row evidence to publishable size")
    parser.add_argument("src", help="directory holding the raw evidence")
    parser.add_argument("dst", help="directory to write the trimmed files to")
    args = parser.parse_args()

    src = pathlib.Path(args.src).expanduser()
    dst = pathlib.Path(args.dst).expanduser()
    if not src.is_dir():
        sys.exit("no such directory: {}".format(src))
    dst.mkdir(parents=True, exist_ok=True)

    stem = "submgr-subscription-applied"
    du_out = dst / "{}-du-log.txt".format(stem)
    submgr_out = dst / "{}-submgr-log.txt".format(stem)
    xapp_out = dst / "{}-xapp-log.txt".format(stem)
    snap_out = dst / "{}-snapshots.json".format(stem)
    e2sub_out = dst / "{}-e2sub-records.json".format(stem)
    timeline_out = dst / "{}-timeline.txt".format(stem)

    du_total = 0
    with du_out.open("w", encoding="utf-8") as handle:
        handle.write("DU-side evidence, OCUDU gNB, E2 lines only.\n")
        for path in sorted(src.glob("*gnb.log")):
            du_total += trim_du_log(path, handle, path.stem)

    submgr_total = 0
    with submgr_out.open("w", encoding="utf-8") as handle:
        handle.write("submgr-side evidence, ric-plt-submgr 0.10.1.\n")
        handle.write("Times are UTC as logged by submgr.\n")
        for path in sorted(src.glob("*submgr.log")):
            submgr_total += trim_submgr_log(path, handle, path.stem)

    xapp_files = sorted(src.glob("*xapp*.log"))
    with xapp_out.open("w", encoding="utf-8") as handle:
        handle.write("xApp-side evidence, kpm_mon_xapp.py console output.\n")
        handle.write("Indications are counted, not reproduced.\n")
        for path in xapp_files:
            trim_xapp_log(path, handle, path.stem)
    if not xapp_files:
        xapp_out.unlink(missing_ok=True)

    snap_count = collect_snapshots(src, snap_out)
    e2sub_count = collect_e2sub_records(src, e2sub_out)
    if not e2sub_count:
        e2sub_out.unlink(missing_ok=True)
    timeline_count = copy_timeline(src, timeline_out)
    if not timeline_count:
        timeline_out.unlink(missing_ok=True)

    print("wrote {}  ({} lines)".format(du_out, du_total))
    print("wrote {}  ({} lines)".format(submgr_out, submgr_total))
    if xapp_files:
        print("wrote {}  ({} file(s))".format(xapp_out, len(xapp_files)))
    print("wrote {}  ({} snapshots)".format(snap_out, snap_count))
    if e2sub_count:
        print("wrote {}  ({} record set(s))".format(e2sub_out, e2sub_count))
    if timeline_count:
        print("wrote {}".format(timeline_out))
    print()
    for path in sorted(dst.iterdir()):
        print("{:>9}  {}".format(path.stat().st_size, path.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
