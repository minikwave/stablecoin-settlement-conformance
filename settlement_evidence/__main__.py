import argparse,json,sys
from pathlib import Path
from .payout_close import compare_close
from .core import decode,reconcile,verify,InputError,MAX_BYTES
def read(p):
    with Path(p).open("rb") as f:return decode(f.read(MAX_BYTES+1))
def main():
    p=argparse.ArgumentParser(description="Offline evidence comparison; never authorizes payment")
    s=p.add_subparsers(dest="cmd",required=True)
    c=s.add_parser("compare");c.add_argument("input")
    x=s.add_parser("compare-close");x.add_argument("input")
    v=s.add_parser("verify");v.add_argument("input");v.add_argument("report")
    a=p.parse_args()
    try:
        d=read(a.input)
        if a.cmd=="compare-close":print(json.dumps(compare_close(d),sort_keys=True,indent=2));return 0
        if a.cmd=="compare":print(json.dumps(reconcile(d),sort_keys=True,indent=2));return 0
        if verify(d,read(a.report)):print("REPRODUCED_REPORT (arithmetic only)");return 0
        print("REPORT_MISMATCH",file=sys.stderr);return 1
    except (InputError,OSError) as e:print("INPUT_REJECTED: "+str(e),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
