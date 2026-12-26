"""Offline smoke tests only. No imports from the worker implementations."""
from pathlib import Path
import argparse, json, struct, csv
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--reference',type=Path)
args=parser.parse_args()
def check(ok,reason):
    if not ok: raise SystemExit(reason)
v=json.loads((root/'fixtures/gain.json').read_text())
check(v['schema']=='lab.gain.v1' and len(v['rows'])==5,'fixture mismatch')
def f(s): return struct.unpack('>f',bytes.fromhex(s))[0]
for x,g,y in v['rows']:
    check(struct.pack('>f',f(x)*f(g)).hex()==y,'gain mismatch')
print('PASS: five synthetic float32 reference products. No ISA execution.')
if args.reference:
    def get(n):
        a=json.loads((args.reference/(n+'.json')).read_text())
        check(a['ok'] is True,n)
        return a
    m=get('dsp-catalog')['modules']
    d=get('device-catalog')['devices']
    b=get('baseline-status')
    pads=sum(len(x['inputs'])+len(x['outputs']) for x in m)
    with (args.reference/'fundamental.csv').open(encoding='utf-8-sig') as file:
        models=list(csv.DictReader(file))
    check((len(m),pads,len(d),len(b['dsps']),b['rate'],len(models))==(1098,17974,35,6,48000,39),'Unexpected archive snapshot')
    print('PASS: archived STUDIOPC inventory, not a live check')
