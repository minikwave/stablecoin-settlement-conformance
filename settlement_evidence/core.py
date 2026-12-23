"""Deterministic, local read-only arithmetic comparison; never payment authorization."""
import json, hashlib, re
from collections import defaultdict
V="settlement-evidence/v1"
MAX_BYTES=2_000_000
ID=re.compile(r"^[A-Za-z0-9_.:/-]{1,128}$")
AMOUNT=re.compile(r"^(0|[1-9][0-9]{0,37})$")
ASSET=re.compile(r"^[A-Z0-9]{2,12}$")
SOURCES={"charge":"order_ledger","refund":"order_ledger","fee":"order_ledger",
         "payout":"payout_statement","receipt":"paychain_fixture","anchor":"paychain_fixture"}
class InputError(ValueError): pass
def canonical(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def digest(v): return hashlib.sha256(canonical(v)).hexdigest()
def unique_pairs(pairs):
    o={}
    for k,v in pairs:
        if k in o: raise InputError("duplicate JSON key")
        o[k]=v
    return o
def decode(raw):
    if len(raw)>MAX_BYTES: raise InputError("input too large")
    try: return json.loads(raw,object_pairs_hook=unique_pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(InputError("nonfinite")))
    except (ValueError, UnicodeError, RecursionError) as e:
        raise InputError("invalid JSON or duplicate keys") from None
def shape(o,keys):
    if not isinstance(o,dict) or set(o)!=set(keys): raise InputError("unexpected/missing fields")
def ident(v,nullable=False):
    if nullable and v is None: return
    if not isinstance(v,str) or not ID.fullmatch(v): raise InputError("invalid ID")
def money(asset,scale,amount):
    if not isinstance(asset,str) or not ASSET.fullmatch(asset): raise InputError("invalid asset")
    if type(scale) is not int or not 0<=scale<=18: raise InputError("invalid scale")
    if not isinstance(amount,str) or not AMOUNT.fullmatch(amount): raise InputError("invalid amount string")
def display(n,scale):
    sign="-" if n<0 else "";s=str(abs(n)).zfill(scale+1)
    return sign+(s if scale==0 else s[:-scale]+"."+s[-scale:])
def reconcile(doc):
    shape(doc,{"schema","synthetic","orders","records"})
    if doc["schema"]!=V or type(doc["synthetic"]) is not bool:raise InputError("unsupported schema")
    orders,records=doc["orders"],doc["records"]
    if not isinstance(orders,list) or not 1<=len(orders)<=1000:raise InputError("order count")
    if not isinstance(records,list) or len(records)>10000:raise InputError("record count")
    for o in orders:
        shape(o,{"id","asset","scale"});ident(o["id"]);money(o["asset"],o["scale"],"0")
    if len({o["id"] for o in orders})!=len(orders):raise InputError("duplicate order ID")
    for e in records:
        shape(e,{"source","id","order_ref","kind","asset","scale","amount_minor"})
        ident(e["source"]);ident(e["id"],True);ident(e["order_ref"],True)
        k=e["kind"]
        if not isinstance(k,str) or k not in SOURCES or e["source"]!=SOURCES[k]:raise InputError("invalid kind/source")
        if k in ("receipt","anchor"):
            if any(e[x] is not None for x in ("asset","scale","amount_minor")):raise InputError("fixture only; no amounts")
        else:money(e["asset"],e["scale"],e["amount_minor"])
    orders=sorted(orders,key=lambda o:o["id"]);records=sorted(records,key=canonical)
    indexed={o["id"]:o for o in orders};groups=defaultdict(list);assigned=defaultdict(list)
    flags=defaultdict(set);unresolved=[];duplicates=0
    for e in records:
        ref=e["order_ref"]
        if ref not in indexed:unresolved.append({"source":e["source"],"id":e["id"],"reason":"UNMATCHED_ORDER_REF"})
        if e["id"] is None:
            if ref in indexed:flags[ref].add("MISSING_SOURCE_ID")
            unresolved.append({"source":e["source"],"id":None,"reason":"MISSING_SOURCE_ID"});continue
        groups[e["source"],e["id"]].append(e)
    for key,g in sorted(groups.items()):
        refs={e["order_ref"] for e in g if e["order_ref"] in indexed}
        if len({canonical(e) for e in g})!=1:
            for ref in refs:flags[ref].add("CONFLICTING_RECORD")
            unresolved.append({"source":key[0],"id":key[1],"reason":"CONFLICTING_RECORD"});continue
        e=g[0];ref=e["order_ref"]
        if len(g)>1:
            duplicates+=len(g)-1
            if ref in indexed:flags[ref].add("EXACT_DUPLICATE_IGNORED")
        if ref in indexed:assigned[ref].append(e)
    reports=[]
    for o in orders:
        ref,asset,scale=o["id"],o["asset"],o["scale"]
        sums=dict.fromkeys(("charge","refund","fee","payout"),0);counts=dict.fromkeys(sums,0)
        receipt=anchor=False;source_refs=[];r=flags[ref]
        for e in assigned[ref]:
            k=e["kind"];source_refs.append({"source":e["source"],"id":e["id"],"kind":k})
            if k=="receipt":receipt=True
            elif k=="anchor":anchor=True
            elif (e["asset"],e["scale"])!=(asset,scale):r.add("ASSET_OR_SCALE_MISMATCH")
            else:sums[k]+=int(e["amount_minor"]);counts[k]+=1
        if counts["charge"]!=1:r.add("MISSING_CHARGE" if counts["charge"]==0 else "MULTIPLE_CHARGES")
        expected=sums["charge"]-sums["refund"]-sums["fee"];observed=sums["payout"];gap=expected-observed
        if expected<0:r.add("ADJUSTMENTS_EXCEED_CHARGE")
        if not counts["payout"]:r.add("MISSING_PAYOUT_STATEMENT")
        if not receipt:r.add("NO_FIXTURE_RECEIPT")
        if anchor and not receipt:r.add("ANCHOR_WITHOUT_RECEIPT")
        if unresolved:r.add("UNRESOLVED_INPUT_RECORDS")
        if r-{"NO_FIXTURE_RECEIPT","EXACT_DUPLICATE_IGNORED"}:status="REVIEW"
        elif gap:status="DIFFERENCE";r.add("PAYOUT_DIFFERENCE")
        else:status="ARITHMETIC_MATCH"
        reports.append({"order_id":ref,"asset":asset,"scale":scale,"status":status,
          "expected_minor":str(expected),"observed_minor":str(observed),"difference_minor":str(gap),
          "expected_display":display(expected,scale),"observed_display":display(observed,scale),
          "difference_display":display(gap,scale),"components_minor":{k:str(v) for k,v in sums.items()},
          "reasons":sorted(r),"source_refs":sorted(source_refs,key=canonical),
          "fixture_receipt_status":"PRESENT_UNVERIFIED" if receipt else "ABSENT",
          "fixture_anchor_status":"PRESENT_UNVERIFIED" if anchor else "ABSENT",
          "payout_status":"STATEMENT_PRESENT_UNVERIFIED" if counts["payout"] else "NO_STATEMENT",
          "finality":"NOT_ESTABLISHED"})
    out={"schema":V+"/report","synthetic":doc["synthetic"],
      "input_sha256":digest({"schema":V,"synthetic":doc["synthetic"],"orders":orders,"records":records}),
      "canonicalization":"restricted deterministic JSON v1 (not RFC8785)",
      "exact_duplicates_ignored":duplicates,"unresolved_records":sorted(unresolved,key=canonical),
      "orders":reports,"payment_authorization":False,"note":"Arithmetic comparison only; no source authentication or final settlement."}
    out["report_sha256"]=digest(out)
    return out
def verify(doc,report):return canonical(reconcile(doc))==canonical(report)
