"""The demo is read-only, says that it is synthetic and stops when it is told to."""

import http.client
import json
import os
import re
import signal
import subprocess
import sys
import threading
import unittest
from html.parser import HTMLParser
from http.server import ThreadingHTTPServer

from _support import CORPUS, ROOT

from settlement_evidence import demo
from settlement_evidence.contracts import CLOSE_V2
from settlement_evidence.demo_text import ENGLISH, KOREAN


class Page(unittest.TestCase):
    def test_both_languages_have_the_same_words(self):
        def keys(value, path=()):
            if isinstance(value, dict):
                return {found for k, v in value.items() for found in keys(v, (*path, k))}
            return {path}

        self.assertEqual(keys(ENGLISH), keys(KOREAN))

    def test_every_case_is_shown_in_both_languages(self):
        for lang in ("en", "ko"):
            html = demo.page(lang).decode()
            for case in CORPUS.of(CLOSE_V2):
                self.assertIn(f'id="{case.id}"', html)

    def test_the_four_results_stay_apart(self):
        for words in (ENGLISH, KOREAN):
            names = [name for name, _ in words["states"].values()]
            self.assertEqual(len(set(names)), 4)
        self.assertEqual(len({demo.CSS_CLASS[state] for state in demo.SHAPE}), 4)
        self.assertEqual(len(set(demo.SHAPE.values())), 4, "a result must not depend on colour")

    def test_the_counts_come_from_the_corpus(self):
        html = demo.page("en").decode()
        reports = [case.expected for case in CORPUS.of(CLOSE_V2)]
        unclean = [r for r in reports if r["merchant_aware_check"] != "FIXTURE_MATCH"]
        missed = [r for r in unclean if r["total_only_check"] == "MATCH"]
        self.assertIn(f"Of the {len(unclean)} batches that must not be closed", html)
        self.assertIn(f"check passes {len(missed)}.", html)
        self.assertEqual(html.count("Passes a total-only check"), len(missed))

    def test_it_says_synthetic_and_offers_no_input(self):
        for lang, word in (("en", "synthetic"), ("ko", "합성 데이터")):
            html = demo.page(lang).decode()
            self.assertIn(word, html)
            for tag in ("<form", "<input", "<script", "<button", "javascript:", "onclick"):
                self.assertNotIn(tag, html)

    def test_the_markup_is_balanced(self):
        class Balance(HTMLParser):
            void = {"meta", "link"}

            def __init__(self):
                super().__init__()
                self.open = []

            def handle_starttag(self, tag, attrs):
                if tag not in self.void:
                    self.open.append(tag)

            def handle_startendtag(self, tag, attrs):
                """An SVG shape that closes itself."""

            def handle_endtag(self, tag):
                assert self.open.pop() == tag, tag

        for lang in ("en", "ko"):
            parser = Balance()
            parser.feed(demo.page(lang).decode())
            self.assertEqual(parser.open, [])


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), demo.Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def ask(self, method: str, path: str, body: bytes | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request(method, path, body)
        response = connection.getresponse()
        return response, response.read()

    def test_addresses(self):
        for path, kind in (
            ("/", "text/html"),
            ("/ko", "text/html"),
            ("/style.css", "text/css"),
            ("/icon.svg", "image/svg+xml"),
            ("/health", "application/json"),
            ("/api/demo", "application/json"),
            ("/corpus/manifest.json", "application/json"),
        ):
            response, body = self.ask("GET", path)
            self.assertEqual(response.status, 200, path)
            self.assertTrue(response.headers["Content-Type"].startswith(kind), path)
            self.assertTrue(body, path)

    def test_health(self):
        _, body = self.ask("GET", "/health")
        self.assertEqual(json.loads(body), {"status": "ok", "mode": "synthetic-only"})

    def test_every_link_on_the_page_works(self):
        for lang in ("en", "ko"):
            for path in set(re.findall(r'(?:href|src)="(/[^"]*)"', demo.page(lang).decode())):
                response, _ = self.ask("GET", path)
                self.assertEqual(response.status, 200, path)

    def test_nothing_else_exists(self):
        for path in (
            "/?upload=1",
            "/corpus/",
            "/corpus/../pyproject.toml",
            "/corpus/%2e%2e/pyproject.toml",
            "//etc/passwd",
            "/settlement_evidence/demo.py",
        ):
            self.assertEqual(self.ask("GET", path)[0].status, 404, path)

    def test_only_reading_is_allowed(self):
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
            response, _ = self.ask(method, "/api/demo")
            self.assertEqual((response.status, response.headers["Allow"]), (405, "GET, HEAD"))
        response, body = self.ask("HEAD", "/")
        self.assertEqual((response.status, body), (200, b""))

    def test_headers(self):
        response, _ = self.ask("GET", "/")
        policy = response.headers["Content-Security-Policy"]
        self.assertIn("default-src 'none'", policy)
        self.assertNotIn("unsafe", policy)
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("Python", response.headers["Server"])


class Process(unittest.TestCase):
    def start(self, **env: str) -> subprocess.Popen:
        process = subprocess.Popen(
            [sys.executable, "-m", "settlement_evidence.demo"],
            cwd=ROOT,
            env={**os.environ, **env},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(process.stderr.close)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.kill)
        return process

    @unittest.skipIf(os.name == "nt", "signals work differently on Windows")
    def test_it_stops_on_sigterm(self):
        process = self.start(HOST="127.0.0.1", PORT="0")
        self.assertIn("synthetic data only", process.stdout.readline())
        process.send_signal(signal.SIGTERM)
        self.assertEqual(process.wait(timeout=5), 0)

    def test_a_bad_port_is_explained(self):
        process = self.start(PORT="eighty")
        self.assertEqual(process.wait(timeout=10), 1)
        self.assertIn("cannot start", process.stderr.read())


if __name__ == "__main__":
    unittest.main()
