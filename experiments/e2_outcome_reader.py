#!/usr/bin/env python3
"""Read E2SM-CCC control requests and control outcomes out of a capture.

E2SM-CCC is JSON-encoded, so the payloads sit in a packet capture as literal
text. Each object is located by the name of its first member, and its end is
found by balancing braces rather than by guessing a terminator.

The outcome object on the wire begins at listOfCellsForControlOutcome: the DU
omits both optional timestamps and writes no CHOICE discriminator around the
format 2 body, so a reader keyed on receivedTimestamp, controlOutcomeFormat or
controlOutcome-Format2 finds nothing.

Usage:
    python experiments/e2_outcome_reader.py <capture.pcap> [how_many]
"""

import json
import re
import sys


def objects_starting_with(blob, first_key):
    """Return parsed JSON objects whose first member is first_key."""
    found = []
    needle = ('{"%s"' % first_key).encode()
    for match in re.finditer(needle, blob):
        start = match.start()
        depth = 0
        in_string = False
        escaped = False
        for i in range(start, len(blob)):
            char = blob[i:i + 1]
            if escaped:
                escaped = False
                continue
            if char == b'\\':
                escaped = True
                continue
            if char == b'"':
                in_string = not in_string
                continue
            if in_string:
                continue
            if char == b'{':
                depth += 1
            elif char == b'}':
                depth -= 1
                if depth == 0:
                    try:
                        found.append(json.loads(blob[start:i + 1]))
                    except ValueError:
                        pass
                    break
    return found


def ratios(structure):
    return (
        structure.get('rRMPolicyMinRatio'),
        structure.get('rRMPolicyMaxRatio'),
        structure.get('rRMPolicyDedicatedRatio'),
        structure.get('resourceType'),
    )


def show_requests(requests, how_many):
    print('\nREQUESTED (newValuesOfAttributes)')
    for n, request in enumerate(requests[-how_many:], 1):
        for cell in request['controlMessageFormat'].get('listOfCellsControlled', []):
            for structure in cell.get('listOfConfigurationStructures', []):
                new = structure.get('newValuesOfAttributes', {}).get('ranConfigurationStructure', {})
                minimum, maximum, dedicated, resource = ratios(new)
                print('  req %d  min=%s max=%s dedicated=%s rt=%s'
                      % (n, minimum, maximum, dedicated, resource))


def show_outcomes(outcomes, how_many):
    print('\nREPORTED BACK (currentValuesOfAttributes)')
    for n, outcome in enumerate(outcomes[-how_many:], 1):
        for cell in outcome.get('listOfCellsForControlOutcome', []):
            for structure in cell.get('ranConfigurationStructuresAcceptedList', []) or []:
                current = structure.get('currentValuesOfAttributes', {}).get('ranConfigurationStructure', {})
                minimum, maximum, dedicated, resource = ratios(current)
                print('  out %d  ACCEPTED %s  min=%s max=%s dedicated=%s rt=%s'
                      % (n, structure.get('ranConfigurationStructureName'),
                         minimum, maximum, dedicated, resource))
            for structure in cell.get('ranConfigurationStructuresFailedList', []) or []:
                print('  out %d  FAILED %s'
                      % (n, structure.get('ranConfigurationStructureName')))


def main(path, how_many):
    with open(path, 'rb') as handle:
        blob = handle.read()

    requests = objects_starting_with(blob, 'controlMessageFormat')
    outcomes = objects_starting_with(blob, 'listOfCellsForControlOutcome')
    print('requests=%d outcomes=%d' % (len(requests), len(outcomes)))

    if requests:
        show_requests(requests, how_many)
    if outcomes:
        show_outcomes(outcomes, how_many)
        print('\nMOST RECENT OUTCOME, VERBATIM')
        print(json.dumps(outcomes[-1], indent=1))


if __name__ == '__main__':
    capture = sys.argv[1] if len(sys.argv) > 1 else '/tmp/gnb_du_e2ap.pcap'
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    main(capture, count)
