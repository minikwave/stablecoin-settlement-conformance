"""Fixed-fixture HTTP demo only: no uploads, credentials, RPC, live data."""
import html,json,os
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .core import reconcile,decode
from .payout_close import compare_close
root=Path(__file__).resolve().parents[1]/"fixtures"
CASES={}
for p in sorted(root.glob("*.json")):
    d=decode(p.read_bytes())
    if d["synthetic"] is not True:raise RuntimeError("non-synthetic fixture refused")
    CASES[p.stem]=reconcile(d)
CLOSE_CASES={p.stem:compare_close(decode(p.read_bytes())) for p in sorted((root/"payout-close").glob("*.json"))}
def page():
    rows=[]
    for n,result in CASES.items():
        for o in result["orders"]:
            vals=(n,o["asset"],o["expected_display"],o["observed_display"],o["difference_display"],o["status"],", ".join(o["reasons"]))
            rows.append("<tr>"+"".join("<td>"+html.escape(str(v))+"</td>" for v in vals)+"</tr>")
    close_rows=[]
    for n,r in CLOSE_CASES.items():
        vals=(n,r["receipt_amount_display"],r["total_only_check"],r["merchant_aware_check"],", ".join(r["reason_codes"]))
        close_rows.append("<tr>"+"".join("<td>"+html.escape(str(v))+"</td>" for v in vals)+"</tr>")
    close_table="<h2>Portable payout-close conformance</h2><p>Same 190 USDC fixture receipt; different merchant allocation outcomes. No actual USDC or chain connection.</p><table><tr><th>Case</th><th>Receipt (USDC)</th><th>Total-only</th><th>Merchant-aware</th><th>Reasons</th></tr>"+"".join(close_rows)+"</table>"
    return ("""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Settlement Evidence Lab</title><style>body{font:16px system-ui;max-width:1100px;margin:32px auto;padding:0 16px;color:#17243d;background:#f6f8fb}h1{font-size:36px;letter-spacing:-.03em}p{max-width:72ch;line-height:1.5}table{width:100%;border-collapse:collapse;background:white}td,th{padding:12px;vertical-align:top;text-align:left;border-bottom:1px solid #ccd8e8}.wrap{overflow:auto}</style><h1>Settlement Evidence Lab</h1><p><b>Payment movement is not merchant settlement.</b> Expected ledger versus independent payout statement. Every case is synthetic. PayChain receipt and anchor fields are informational and unverified.</p><p>No accounts, wallets, uploads, RPC, or financial actions.</p>"""+close_table+"""<h2>Supporting arithmetic examples</h2><div class="wrap"><table><thead><tr><th>Scenario</th><th>Asset</th><th>Expected</th><th>Observed</th><th>Difference</th><th>Status</th><th>Reason codes</th></tr></thead><tbody>"""+"".join(rows)+"""</tbody></table></div><p><a href="/api/demo">Fixed JSON</a> · <a href="/health">Health</a></p><p>Arithmetic agreement does not establish source authenticity, chain finality or actual settlement.</p></html>""").encode()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):return
    def send(self,code,typ,body):
        self.send_response(code);self.send_header("Content-Type",typ);self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.path=="/health":self.send(200,"application/json",b'{"status":"ok","mode":"synthetic-only"}')
        elif self.path=="/api/demo":self.send(200,"application/json",json.dumps({"arithmetic":CASES,"payout_close":CLOSE_CASES},sort_keys=True).encode())
        elif self.path=="/":self.send(200,"text/html; charset=utf-8",page())
        else:self.send(404,"text/plain",b"Not found")
    def do_POST(self):self.send(405,"text/plain",b"Read-only fixture demo")
if __name__=="__main__":
    ThreadingHTTPServer((os.getenv("HOST","127.0.0.1"),int(os.getenv("PORT","8080"))),Handler).serve_forever()
