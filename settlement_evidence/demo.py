"""Read-only web page over the bundled corpus.

Everything is computed once at start. The server takes no input beyond the path: no uploads, no
query, no credentials, no outgoing request, nothing stored.
"""

from __future__ import annotations

import json
import os
import signal
import sys
import threading
from functools import lru_cache
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import conformance, corpus
from .contracts import CLOSE_V1, CLOSE_V2, ORDER
from .core import decode, display
from .demo_text import ENGLISH, KOREAN

REPOSITORY = "https://github.com/minikwave/stablecoin-settlement-conformance"

ROOT = corpus.default_root()
CORPUS = corpus.load(ROOT)
RESULT = conformance.run(CORPUS, conformance.Reference())
if not RESULT.agrees_fully:
    raise RuntimeError("the oracle no longer reproduces the corpus, so there is nothing to show")


def _reports(contract: Any) -> dict[str, Any]:
    return {case.id.split("/")[-1]: case.expected for case in CORPUS.of(contract)}


CASES = _reports(ORDER)
CLOSE_CASES = _reports(CLOSE_V1)
CLOSE_V2_CASES = _reports(CLOSE_V2)
REASONS = {
    entry["code"]: entry for entry in decode((ROOT / "reason-codes.json").read_bytes())["codes"]
}

# Which of the four results a verdict belongs to, and how it is drawn.
STATE = {
    "FIXTURE_MATCH": "match",
    "ARITHMETIC_MATCH": "match",
    "DIFFERENCE": "difference",
    "BLOCK": "blocked",
    "INCONCLUSIVE": "open",
    "REVIEW": "open",
}
CSS_CLASS = {
    "match": "match",
    "difference": "difference",
    "blocked": "blocked",
    "open": "open-state",
}
SHAPE = {
    "match": '<path d="M2.5 8.5l3.7 3.7L13.5 4"/>',
    "difference": '<path d="M2 5h12M2 11h7"/>',
    "blocked": '<path d="M3 3l10 10M13 3L3 13"/>',
    "open": '<circle cx="8" cy="8" r="5.6" stroke-dasharray="3.2 3.4" stroke-linecap="butt"/>',
}

Words = dict[str, Any]


def _mark(state: str) -> str:
    return f'<svg class="mark" viewBox="0 0 16 16" aria-hidden="true">{SHAPE[state]}</svg>'


def _amount(minor: str | None, scale: int, words: Words) -> str:
    """'88500000' at scale 6 reads 88.5. An unknown amount stays a word, never a zero."""
    if minor is None:
        return escape(words["unknown"])
    text = display(int(minor), scale)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace("-", "\N{MINUS SIGN}")


# --- the opening table ----------------------------------------------------------------------------


def _ledger(words: Words) -> str:
    columns = [CLOSE_CASES[name] for name in ("correct", "swapped", "missing")]
    scale = columns[0]["scale"]
    head = "".join(
        f'<th scope="col">{escape(words[key])}</th>'
        for key in ("owed", "correct", "swapped", "missing")
    )
    rows = []
    for index, merchant in enumerate(columns[0]["merchants"]):
        owed = merchant["expected_minor"]
        cells = []
        for report in columns:
            paid = report["merchants"][index]["allocated_minor"]
            kind = "none" if paid is None else "" if paid == owed else "off"
            cells.append(f'<td class="{kind}">{_amount(paid, scale, words)}</td>')
        letter = merchant["merchant_ref"].removeprefix("merchant-")
        rows.append(
            f'<tr class="{"" if index else "band"}">'
            f'<th scope="row">{escape(words["merchant"])} {escape(letter)}</th>'
            f"<td>{_amount(owed, scale, words)}</td>{''.join(cells)}</tr>"
        )
    owed_total = sum(int(row["expected_minor"]) for row in columns[0]["merchants"])
    receipts = "".join(
        f"<td>{report['receipt_amount_display'].rstrip('0').rstrip('.')}</td>" for report in columns
    )
    equal = "".join(
        f"<td>{escape(words['equal'] if r['total_only_check'] == 'MATCH' else words['difference'])}</td>"
        for r in columns
    )
    stamps = "".join(
        f'<td><span class="stamp {CSS_CLASS[state]}">{_mark(state)}{escape(words["states"][state][0])}'
        "</span></td>"
        for state in (STATE[report["merchant_aware_check"]] for report in columns)
    )
    return (
        f'<table class="ledger"><thead><tr><td></td>{head}</tr></thead><tbody>{"".join(rows)}'
        f'<tr class="total band"><th scope="row">{escape(words["receipt"])}</th>'
        f"<td>{_amount(str(owed_total), scale, words)}</td>{receipts}</tr>"
        f'<tr class="words"><th scope="row">{escape(words["totals_only"])}</th><td></td>{equal}</tr>'
        f'<tr class="verdict"><th scope="row">{escape(words["each_merchant"])}</th><td></td>'
        f"{stamps}</tr></tbody></table>"
    )


# --- the list of cases --------------------------------------------------------------------------------


def _reason_list(codes: list[str], lang: str, words: Words) -> str:
    if not codes:
        return ""
    items = "".join(
        f"<li><code>{escape(code)}</code>{escape(REASONS[code]['meaning'][lang])} "
        f"{escape(words['check_first'])} {escape(REASONS[code]['check_first'][lang])}</li>"
        for code in codes
    )
    return f'<ul class="reasons">{items}</ul>'


def _amounts(first: str, rows: list[tuple[str, str, str, str, bool]], words: Words) -> str:
    head = "".join(
        f'<th scope="col">{escape(text)}</th>'
        for text in (first, words["owed"], words["paid"], words["difference"])
    )
    body = "".join(
        f'<tr><th scope="row">{escape(name)}</th><td>{owed}</td><td>{paid}</td>'
        f'<td class="{"off" if off else ""}">{gap}</td></tr>'
        for name, owed, paid, gap, off in rows
    )
    table = f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody>"
    return f'<table class="amounts">{table}</table>' if rows else ""


def _details(case: corpus.Case, aside: str, amounts: str, codes: list[str], words: Words) -> str:
    lang = words["lang"]
    expected = case.input.replace("inputs/", "expected/", 1)
    return (
        f'<details id="{escape(case.id)}"><summary><span class="title">{escape(case.title[lang])}'
        f'</span>{aside}</summary><div class="body"><p>{escape(case.story[lang])}</p>{amounts}'
        f'{_reason_list(codes, lang, words)}<p class="links">'
        f'<a href="/corpus/{escape(case.input)}">{escape(words["input"])}</a>'
        f'<a href="/corpus/{escape(expected)}">{escape(words["report"])}</a></p></div></details>'
    )


def _close_case(case: corpus.Case, words: Words) -> str:
    report = case.expected or {}
    scale = report["scale"]
    rows = [
        (
            row["merchant_ref"].removeprefix("merchant-"),
            _amount(row["expected_minor"], scale, words),
            _amount(row["allocated_minor"], scale, words),
            _amount(row["difference_minor"], scale, words),
            row["difference_minor"] not in (None, "0"),
        )
        for row in report["merchants"]
    ]
    check = report["total_only_check"]
    aside = ""
    if report["merchant_aware_check"] != "FIXTURE_MATCH":
        missed = " missed" if check == "MATCH" else ""
        aside = f'<span class="aside{missed}">{escape(words["total_only"][check])}</span>'
    return _details(
        case, aside, _amounts(words["merchant"], rows, words), report["reason_codes"], words
    )


def _order_case(case: corpus.Case, words: Words) -> str:
    report = case.expected or {}
    order = report["orders"][0]
    state = STATE[order["status"]]
    aside = (
        f'<span class="aside tone {CSS_CLASS[state]}">{_mark(state)}'
        f"{escape(words['states'][state][0])}</span>"
    )
    row = (
        order["order_id"],
        order["expected_display"],
        order["observed_display"],
        order["difference_display"],
        order["difference_minor"] != "0",
    )
    return _details(case, aside, _amounts(words["order"], [row], words), order["reasons"], words)


@lru_cache
def page(lang: str = "en") -> bytes:
    words: Words = KOREAN if lang == "ko" else ENGLISH
    cases = CORPUS.of(CLOSE_V2)
    reports = list(CLOSE_V2_CASES.values())
    unclean = [r for r in reports if r["merchant_aware_check"] != "FIXTURE_MATCH"]
    missed = [r for r in unclean if r["total_only_check"] == "MATCH"]
    groups = []
    for state, verdict in (
        ("blocked", "BLOCK"),
        ("open", "INCONCLUSIVE"),
        ("match", "FIXTURE_MATCH"),
    ):
        listed = [c for c in cases if (c.expected or {})["merchant_aware_check"] == verdict]
        groups.append(
            f'<h3 class="tone {CSS_CLASS[state]}">{_mark(state)}{escape(words["groups"][state])} '
            f'({len(listed)})</h3><div class="cases">'
            f"{''.join(_close_case(case, words) for case in listed)}</div>"
        )
    states = "".join(
        f'<div><dt class="tone {CSS_CLASS[state]}">{_mark(state)}{escape(name)}</dt>'
        f"<dd>{escape(meaning)}</dd></div>"
        for state, (name, meaning) in words["states"].items()
    )
    corpus_lede = words["corpus_lede"].format(unclean=len(unclean), missed=len(missed))
    return f"""<!doctype html>
<html lang="{words["lang"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(words["name"])}</title>
<meta name="description" content="{escape(words["description"])}">
<link rel="stylesheet" href="/style.css">
<link rel="icon" href="/icon.svg" type="image/svg+xml">
<link rel="alternate" hreflang="{words["other_lang"]}" href="{words["other_path"]}">
</head>
<body>
<div class="sheet">
<header class="masthead"><strong>{escape(words["name"])}</strong>
<a href="{words["other_path"]}" lang="{words["other_lang"]}" hreflang="{words["other_lang"]}">{words["other_name"]}</a></header>
<main>
<h1>{escape(words["headline"])}</h1>
<p class="lede">{escape(words["lede"])}</p>
<p class="notice">{escape(words["notice"])}</p>
{_ledger(words)}
<h2>{escape(words["states_heading"])}</h2>
<dl class="states">{states}</dl>
<h2>{escape(words["corpus_heading"].format(total=len(reports)))}</h2>
<p>{escape(corpus_lede)}</p>
{"".join(groups)}
<h2>{escape(words["orders_heading"])}</h2>
<p>{escape(words["orders_lede"])}</p>
<div class="cases">{"".join(_order_case(case, words) for case in CORPUS.of(ORDER))}</div>
</main>
<footer><h2>{escape(words["limits_heading"])}</h2>
<p>{escape(words["limits"])}</p>
<p class="links"><a href="/api/demo">{escape(words["all_results"])}</a>
<a href="/corpus/manifest.json">{escape(words["manifest"])}</a>
<a href="{REPOSITORY}">{escape(words["source"])}</a></p></footer>
</div>
</body>
</html>
""".encode()


# --- server ----------------------------------------------------------------------------------------------

HTML, JSON = "text/html; charset=utf-8", "application/json"
ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" '
    'fill="#1d6a43"/><path d="M3 6h10M3 10h10" stroke="#fff" stroke-width="2"/></svg>'
)
HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self'; "
    "form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
}


@lru_cache
def routes() -> dict[str, tuple[str, bytes]]:
    """Every address that exists. Corpus files are listed one by one, so no path is ever resolved."""
    results = {
        "arithmetic": CASES,
        "payout_close": CLOSE_CASES,
        "payout_close_v2": CLOSE_V2_CASES,
    }
    table = {
        "/": (HTML, page("en")),
        "/ko": (HTML, page("ko")),
        "/style.css": (
            "text/css; charset=utf-8",
            Path(__file__).with_name("demo.css").read_bytes(),
        ),
        "/icon.svg": ("image/svg+xml", ICON.encode()),
        "/health": (JSON, b'{"status":"ok","mode":"synthetic-only"}'),
        "/api/demo": (JSON, json.dumps(results, sort_keys=True).encode()),
    }
    for path in sorted(ROOT.rglob("*.json")):
        table[f"/corpus/{path.relative_to(ROOT).as_posix()}"] = (JSON, path.read_bytes())
    return table


class Handler(BaseHTTPRequestHandler):
    server_version = "settlement-conformance"
    sys_version = ""
    timeout = 10  # seconds a client may keep a connection without finishing its request

    def log_message(self, format: str, *args: Any) -> None:
        """Keep no request log. A hosting platform may still keep its own."""

    def _answer(self, status: int, kind: str, body: bytes, **extra: str) -> None:
        self.send_response(status)
        for name, value in {**HEADERS, **extra}.items():
            self.send_header(name, value)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:
        found = routes().get(self.path)
        if found:
            self._answer(200, *found)
        else:
            self._answer(404, "text/plain; charset=utf-8", b"Not found\n")

    do_HEAD = do_GET

    def _read_only(self) -> None:
        self._answer(405, "text/plain; charset=utf-8", b"Read-only demo\n", Allow="GET, HEAD")

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _read_only


def serve(host: str, port: int) -> None:
    routes()  # build every answer before the first request
    server = ThreadingHTTPServer((host, port), Handler)

    def stop(*_: Any) -> None:
        # shutdown() waits for serve_forever(), so it must not run in the same thread.
        threading.Thread(target=server.shutdown, daemon=True).start()

    # As process 1 of a container, Python would otherwise ignore the request to stop.
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print(f"http://{host}:{server.server_port}  synthetic data only", flush=True)
    with server:
        server.serve_forever()


if __name__ == "__main__":
    try:
        serve(os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8080")))
    except (OSError, ValueError) as error:
        sys.exit(f"cannot start: {error}")
