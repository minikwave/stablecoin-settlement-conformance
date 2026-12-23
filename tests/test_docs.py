"""The documents are up to date, their links work and their numbers are the real ones."""

import re
import unicodedata
import unittest

from _support import CORPUS, ROOT, tools_on_path

from settlement_evidence import conformance

with tools_on_path():
    import build_docs
    import mutation_check

DOCUMENTS = sorted(
    path
    for path in ROOT.rglob("*.md")
    if not {".venv", "node_modules", "build", "dist"} & set(path.relative_to(ROOT).parts)
)


class Documents(unittest.TestCase):
    def test_generated_documents_are_up_to_date(self):
        for path, text in build_docs.build().items():
            self.assertEqual(path.read_text("utf-8"), text, f"run tools/build_docs.py: {path}")

    def test_links_inside_the_repository_work(self):
        for path in DOCUMENTS:
            text = path.read_text("utf-8")
            anchors = {anchor(line) for line in text.splitlines() if line.startswith("#")}
            for target in re.findall(r"\]\(([^)\s]+)\)", text):
                if re.match(r"https?://|mailto:", target):
                    continue
                file, _, fragment = target.partition("#")
                linked = (path.parent / file).resolve() if file else path
                with self.subTest(document=path.name, target=target):
                    self.assertTrue(linked.exists())
                    if fragment and file:
                        lines = linked.read_text("utf-8").splitlines()
                        self.assertIn(fragment, {anchor(x) for x in lines if x.startswith("#")})
                    elif fragment:
                        self.assertIn(fragment, anchors)

    def test_punctuation(self):
        for path in DOCUMENTS:
            text = path.read_text("utf-8")
            for name in ("EM DASH", "EN DASH", "MIDDLE DOT", "HANGUL LETTER ARAEA"):
                with self.subTest(document=path.name, character=name):
                    self.assertNotIn(unicodedata.lookup(name), text)

    def test_the_numbers_in_the_readme(self):
        total = conformance.run(CORPUS, conformance.Reference()).summary()
        english = (ROOT / "README.md").read_text("utf-8")
        korean = (ROOT / "README.ko.md").read_text("utf-8")
        reports, rejects = total["reports"], total["rejects"]
        passed, unclean = total["total_only_false_clean"], total["total_only_must_not_close"]
        mistakes = len(mutation_check.MISTAKES)
        for text in (
            f"{reports} inputs with an expected report and {rejects} that must be rejected",
            f"passes {passed} of the {unclean} payout-close cases that must not be closed",
            f"{mistakes} typical errors",
        ):
            self.assertIn(text, english)
        for text in (
            f"보고서를 내야 하는 입력 {reports}건과 거부해야 하는 입력 {rejects}건",
            f"정산 마감 사례 {unclean}건 가운데 {passed}건이 합계 비교를 통과",
            f"흔한 실수 {mistakes}가지",
        ):
            self.assertIn(text, korean)
        table = conformance.as_text(conformance.run(CORPUS, conformance.Reference()))
        for line in table.splitlines():
            if line.startswith(("settlement-", "payout-", "all ", "closed ", "held ")):
                self.assertIn(line, english)
                self.assertIn(line, korean)


def anchor(heading: str) -> str:
    text = re.sub(r"[^\w\s-]", "", heading.lstrip("#").strip().lower())
    return re.sub(r"\s", "-", text)


if __name__ == "__main__":
    unittest.main()
