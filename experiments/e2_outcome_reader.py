import json, re, sys

def objs(blob, startkey):
    out = []
    for m in re.finditer(('{"%s"' % startkey).encode(), blob):
        s = m.start(); d = 0; q = False; e = False
        for i in range(s, len(blob)):
            c = blob[i:i+1]
            if e: e = False; continue
            if c == b'\\': e = True; continue
            if c == b'"': q = not q; continue
            if q: continue
            if c == b'{': d += 1
            elif c == b'}':
                d -= 1
                if d == 0:
                    try: out.append(json.loads(blob[s:i+1]))
                    except Exception: pass
                    break
    return out

blob = open(sys.argv[1] if len(sys.argv) > 1 else '/tmp/gnb_du_e2ap.pcap', 'rb').read()
last = int(sys.argv[2]) if len(sys.argv) > 2 else 4

reqs = objs(blob, 'controlMessageFormat')
outs = objs(blob, 'listOfCellsForControlOutcome')
print('requests=%d outcomes=%d' % (len(reqs), len(outs)))

def r(s): return (s.get('rRMPolicyMinRatio'), s.get('rRMPolicyMaxRatio'),
                  s.get('rRMPolicyDedicatedRatio'), s.get('resourceType'))

print('\nREQUESTED (newValuesOfAttributes)')
for n, x in enumerate(reqs[-last:], 1):
    for c in x['controlMessageFormat'].get('listOfCellsControlled', []):
        for s in c.get('listOfConfigurationStructures', []):
            mn, mx, dd, rt = r(s.get('newValuesOfAttributes', {}).get('ranConfigurationStructure', {}))
            print('  req %d  min=%s max=%s dedicated=%s rt=%s' % (n, mn, mx, dd, rt))

print('\nREPORTED BACK (currentValuesOfAttributes)')
for n, x in enumerate(outs[-last:], 1):
    for c in x.get('listOfCellsForControlOutcome', []):
        for s in c.get('ranConfigurationStructuresAcceptedList', []) or []:
            mn, mx, dd, rt = r(s.get('currentValuesOfAttributes', {}).get('ranConfigurationStructure', {}))
            print('  out %d  ACCEPTED %s  min=%s max=%s dedicated=%s rt=%s'
                  % (n, s.get('ranConfigurationStructureName'), mn, mx, dd, rt))
        for s in c.get('ranConfigurationStructuresFailedList', []) or []:
            print('  out %d  FAILED %s' % (n, s.get('ranConfigurationStructureName')))

if outs:
    print('\nMOST RECENT OUTCOME, VERBATIM')
    print(json.dumps(outs[-1], indent=1))
