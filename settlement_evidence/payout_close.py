"""Portable synthetic-only payout-close oracle; does not authenticate evidence."""
from .core import shape, ident, money, digest, display, InputError

SCHEMA="payout-close-fixture/v1"
def compare_close(d):
    shape(d,{"schema","synthetic","case_id","receipt","merchant_ledger","allocation"})
    if d["schema"]!=SCHEMA or d["synthetic"] is not True: raise InputError("synthetic close fixture required")
    ident(d["case_id"])
    r=d["receipt"];shape(r,{"fixture_ref","network_hint","asset","scale","amount_minor"})
    ident(r["fixture_ref"])
    if r["network_hint"]!="paychain-testnet-fixture":raise InputError("fixture hint only")
    money(r["asset"],r["scale"],r["amount_minor"])
    asset,scale=r["asset"],r["scale"]
    expected={}; actual={}; reasons=[]
    if not isinstance(d["merchant_ledger"],list) or not 1<=len(d["merchant_ledger"])<=1000:raise InputError("merchant count")
    for m in d["merchant_ledger"]:
        shape(m,{"merchant_ref","gross_minor","prior_refund_minor"});ident(m["merchant_ref"])
        for k in ("gross_minor","prior_refund_minor"):money(asset,scale,m[k])
        ref=m["merchant_ref"]
        if ref in expected:raise InputError("duplicate merchant ledger row")
        expected[ref]=int(m["gross_minor"])-int(m["prior_refund_minor"])
        if expected[ref]<0:reasons.append("NEGATIVE_EXPECTED_AMOUNT")
    a=d["allocation"]
    if a is not None:
        if not isinstance(a,list) or len(a)>1000:raise InputError("allocation count")
        for row in a:
            shape(row,{"merchant_ref","receipt_ref","amount_minor"});ident(row["merchant_ref"]);ident(row["receipt_ref"])
            money(asset,scale,row["amount_minor"])
            ref=row["merchant_ref"]
            if ref in actual:raise InputError("duplicate merchant allocation row")
            if row["receipt_ref"]!=r["fixture_ref"]:reasons.append("ALLOCATION_RECEIPT_MISMATCH")
            actual[ref]=int(row["amount_minor"])
    total=int(r["amount_minor"]);target=sum(expected.values())
    if target!=total:reasons.append("OMNIBUS_TOTAL_MISMATCH")
    missing=set(expected)-set(actual);extra=set(actual)-set(expected)
    if extra:reasons.append("UNKNOWN_MERCHANT")
    if a is not None and sum(actual.values())!=total:reasons.append("ALLOCATION_TOTAL_MISMATCH")
    rows=[]
    for ref in sorted(expected):
        amt=actual.get(ref)
        if amt is not None and amt!=expected[ref]:reasons.append("MERCHANT_ALLOCATION_MISMATCH")
        rows.append({"merchant_ref":ref,"expected_minor":str(expected[ref]),"allocated_minor":None if amt is None else str(amt)})
    if reasons:status="BLOCK"
    elif missing:status="INCONCLUSIVE"
    else:status="FIXTURE_MATCH"
    if missing:reasons.append("MISSING_MERCHANT_ALLOCATION")
    return {"schema":"payout-close-report/v1","case_id":d["case_id"],"asset":asset,"scale":scale,
            "receipt_fixture_ref":r["fixture_ref"],"receipt_amount_display":display(total,scale),
            "total_only_check":"MATCH" if target==total else "MISMATCH","merchant_aware_check":status,
            "reason_codes":sorted(set(reasons)),"merchants":rows,
            "receipt_authentication":"NOT_PERFORMED","production_authorization":False}
