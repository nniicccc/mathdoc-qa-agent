"""Offline tests for the local tools. No network, no API key needed.

Run:  python3 -m unittest discover -s tests -v
"""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from mathdoc_qa.data import QUESTIONS, full_worksheet, section_by_id
from mathdoc_qa.tools import (calculate, lint_v1, lint_v2, search_sections,
                              tokenize_v1, tokenize_v2)


class CalculatorTests(unittest.TestCase):
    def test_basic_arithmetic(self):
        self.assertEqual(calculate("240 * 15 / 100"), 36.0)
        self.assertEqual(calculate("4 + 9 * 3"), 31.0)

    def test_nested_fraction(self):
        self.assertAlmostEqual(calculate("1 / (1/2 + 1/3)"), 6 / 5)

    def test_sqrt(self):
        self.assertAlmostEqual(calculate("sqrt(18) + sqrt(8)"),
                               5 * math.sqrt(2))

    def test_rejects_code(self):
        for expr in ("__import__('os')", "open('x')", "x + 1",
                     "[1,2][0]", "2 ** 10000"):
            with self.assertRaises((ValueError, SyntaxError), msg=expr):
                calculate(expr)


class RetrievalTests(unittest.TestCase):
    def test_symbol_only_query_v1_returns_empty(self):
        # The genuine v1 bug: '√' produces no ASCII tokens.
        self.assertEqual(tokenize_v1("√"), [])
        self.assertEqual(search_sections("√", tokenizer=tokenize_v1), [])

    def test_symbol_only_query_v2_finds_radicals(self):
        hits = search_sections("√", tokenizer=tokenize_v2)
        self.assertTrue(hits)
        self.assertEqual(hits[0]["id"], "radicals")

    def test_question_retrieval_hits_relevant_section(self):
        for question in QUESTIONS:
            hits = search_sections(question["question"], top_k=2)
            self.assertTrue(hits, question["id"])

    def test_retrieved_context_is_smaller_than_full_worksheet(self):
        hits = search_sections(QUESTIONS[0]["question"], top_k=2)
        retrieved_chars = sum(len(h["body"]) for h in hits)
        self.assertLess(retrieved_chars, len(full_worksheet()))


class LintTests(unittest.TestCase):
    def test_v1_misses_unclosed_radical_when_braces_balance(self):
        body = section_by_id("radicals")["body"]
        # Stray '}' compensates the unclosed \sqrt{2, so totals match.
        self.assertEqual(lint_v1(body), [])

    def test_v2_catches_unclosed_radical_and_stray_brace(self):
        kinds = [f["kind"] for f in lint_v2(section_by_id("radicals")["body"])]
        self.assertIn("unclosed-sqrt", kinds)
        self.assertIn("unmatched-closing-brace", kinds)

    def test_v2_localises_unclosed_nested_fraction(self):
        findings = lint_v2(section_by_id("nested-fractions")["body"])
        kinds = [f["kind"] for f in findings]
        self.assertIn("unclosed-frac", kinds)
        self.assertIn("nested-fraction", kinds)

    def test_v2_flags_chained_division(self):
        kinds = [f["kind"] for f in lint_v2(section_by_id("percentages")["body"])]
        self.assertIn("chained-division", kinds)

    def test_clean_section_has_no_findings(self):
        self.assertEqual(lint_v2(section_by_id("sequences")["body"]), [])
        self.assertEqual(lint_v1(section_by_id("sequences")["body"]), [])


if __name__ == "__main__":
    unittest.main()
