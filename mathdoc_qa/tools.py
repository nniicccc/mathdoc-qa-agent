"""Local tools the agent can call: section retrieval, a safe calculator,
and a notation linter.

Two generations of the retrieval tokenizer and the linter live here on
purpose. The v1 versions have real, reproducible blind spots:

* ``tokenize_v1`` keeps only ASCII letters, so a symbol-only query such as
  "√" or "\\sqrt" produces no tokens and retrieval returns nothing.
* ``lint_v1`` only checks that the *total* number of "{" equals the total
  number of "}" and never looks inside a radical, so an unclosed
  ``\\sqrt{2`` in a section whose other braces happen to balance sails
  through, and a nested fraction missing its closing brace is reported
  (if at all) without saying where.

The v2 versions fix both: symbols are normalised to words before matching,
and the linter tracks brace depth per construct so it can point at the
exact unclosed ``\\frac`` / ``\\sqrt``.
"""

import ast
import math
import re

from .data import SECTIONS

# --------------------------------------------------------------------------
# Retrieval
# --------------------------------------------------------------------------

_SYMBOL_WORDS = {
    "√": "sqrt radical root",
    "\\sqrt": "sqrt radical root",
    "÷": "divide division",
    "×": "multiply times",
    "π": "pi circle",
    "%": "percent percentage",
    "^": "exponent power",
    "±": "plus minus discriminant",
}


def tokenize_v1(text: str) -> list:
    """Naive tokenizer: ASCII words only, symbols silently dropped."""
    return re.findall(r"[a-z]+", text.lower())


def tokenize_v2(text: str) -> list:
    """Fixed tokenizer: math symbols are expanded to words first."""
    expanded = text.lower()
    for symbol, words in _SYMBOL_WORDS.items():
        expanded = expanded.replace(symbol, f" {words} ")
    # Crude stemming so "radicals"/"roots" match "radical"/"root".
    return [t[:-1] if len(t) > 3 and t.endswith("s") else t
            for t in re.findall(r"[a-z]+", expanded)]


_STOPWORDS = {
    "the", "a", "an", "of", "to", "is", "are", "and", "or", "in", "on",
    "using", "worksheet", "say", "whether", "contains", "any", "what",
    "does", "with", "by", "for", "that", "this", "it",
}


def search_sections(query: str, top_k: int = 2, tokenizer=tokenize_v2) -> list:
    """Rank sections by token overlap with the query. Returns section dicts
    (with a ``score`` field) best-first; empty list when nothing matches."""
    query_tokens = {t for t in tokenizer(query) if t not in _STOPWORDS}
    if not query_tokens:
        return []
    scored = []
    for section in SECTIONS:
        haystack = tokenizer(section["title"] + " " + section["body"])
        # Term-frequency score: a section that mentions roots six times
        # outranks one that mentions a radical once in passing.
        score = sum(haystack.count(t) for t in query_tokens)
        if score:
            scored.append({**section, "score": score})
    scored.sort(key=lambda s: (-s["score"], s["id"]))
    return scored[:top_k]


# --------------------------------------------------------------------------
# Safe calculator (AST whitelist, no eval)
# --------------------------------------------------------------------------

_ALLOWED_FUNCS = {"sqrt": math.sqrt, "abs": abs, "round": round}
_ALLOWED_CONSTS = {"pi": math.pi, "e": math.e}
_ALLOWED_OPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
                ast.USub, ast.UAdd)


def calculate(expression: str) -> float:
    """Evaluate a pure arithmetic expression. Raises ValueError on anything
    outside the whitelist (names, attribute access, calls to unknown
    functions, huge exponents)."""
    tree = ast.parse(expression, mode="eval")

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)):
                return float(node.value)
            raise ValueError(f"disallowed constant: {node.value!r}")
        if isinstance(node, ast.BinOp) and isinstance(node.op, _ALLOWED_OPS):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 64:
                raise ValueError("exponent too large")
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.Mod):
                return left % right
            return left ** right
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, _ALLOWED_OPS):
            value = visit(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.Name) and node.id in _ALLOWED_CONSTS:
            return _ALLOWED_CONSTS[node.id]
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in _ALLOWED_FUNCS and not node.keywords):
            return float(_ALLOWED_FUNCS[node.func.id](
                *[visit(arg) for arg in node.args]))
        raise ValueError(f"disallowed expression element: {ast.dump(node)}")

    return visit(tree)


# --------------------------------------------------------------------------
# Notation lint
# --------------------------------------------------------------------------

def lint_v1(text: str) -> list:
    """Naive lint: only compares total brace counts. Misses an unclosed
    construct whenever some other brace compensates, and never localises
    the problem."""
    findings = []
    if text.count("{") != text.count("}"):
        findings.append({
            "kind": "brace-count-mismatch",
            "detail": f"{text.count('{')} '{{' vs {text.count('}')} '}}' "
                      f"(location unknown)",
        })
    return findings


_CONSTRUCT_RE = re.compile(r"\\(frac|sqrt)\s*\{")


def lint_v2(text: str) -> list:
    """Fixed lint: tracks brace depth and checks every \\frac / \\sqrt
    construct closes, flags nested fractions, and flags ambiguous chained
    division like 1/2/3."""
    findings = []

    # Brace-depth scan: report the position where depth goes negative, and
    # any construct still open at end of text.
    depth = 0
    open_at = []  # stack of (position, construct-name-or-None)
    construct_starts = {m.end() - 1: m.group(1)
                        for m in _CONSTRUCT_RE.finditer(text)}
    for i, ch in enumerate(text):
        if ch == "{":
            depth += 1
            open_at.append((i, construct_starts.get(i)))
        elif ch == "}":
            depth -= 1
            if depth < 0:
                findings.append({
                    "kind": "unmatched-closing-brace",
                    "detail": f"'}}' at character {i} has no opening '{{'",
                })
                depth = 0
            elif open_at:
                open_at.pop()
    for pos, name in open_at:
        if name is None and re.search(r"\\frac\s*\{[^{}]*\}\s*$",
                                      text[:pos]):
            name = "frac"  # the unclosed brace is \frac's 2nd argument
        if name:
            findings.append({
                "kind": f"unclosed-{name}",
                "detail": f"\\{name}{{ at character {pos} is never closed",
            })
        else:
            findings.append({
                "kind": "unclosed-brace",
                "detail": f"'{{' at character {pos} is never closed",
            })

    # Nested fraction: a \frac whose either argument contains a \frac.
    for match in _CONSTRUCT_RE.finditer(text):
        if match.group(1) != "frac":
            continue
        i = match.end() - 1  # at the first argument's '{'
        for _ in range(2):  # scan both arguments
            if i >= len(text) or text[i] != "{":
                break
            depth = 0
            while i < len(text):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
        if "\\frac" in text[match.end():i]:
            findings.append({
                "kind": "nested-fraction",
                "detail": f"\\frac at character {match.start()} contains a "
                          f"nested \\frac (check rendering at small sizes)",
            })

    # Ambiguous chained division, e.g. 1/2/3.
    for match in re.finditer(r"\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?){2,}", text):
        findings.append({
            "kind": "chained-division",
            "detail": f"'{match.group(0)}' at character {match.start()} is "
                      f"ambiguous; use a horizontal fraction bar",
        })
    return findings
