"""Synthetic math-worksheet data. Invented for this demo; no real student data.

Each section is a chunk of a fictional Grade-9 worksheet written in a
LaTeX-flavoured plain-text notation. A few sections deliberately contain
typesetting defects (unbalanced braces, an unclosed radical, an ambiguous
chained division) so the symbol-lint tool has something real to find.
"""

SECTIONS = [
    {
        "id": "fractions-basics",
        "title": "Adding fractions",
        "body": (
            "To add fractions, rewrite them with a common denominator. "
            "Example: \\frac{1}{3} + \\frac{1}{6} = \\frac{2}{6} + \\frac{1}{6} "
            "= \\frac{3}{6} = \\frac{1}{2}. "
            "Always simplify the final fraction by dividing numerator and "
            "denominator by their greatest common divisor."
        ),
    },
    {
        "id": "nested-fractions",
        "title": "Nested fractions",
        "body": (
            "A nested fraction has a fraction inside a fraction. Work from the "
            "innermost level outward. Example: \\frac{1}{\\frac{1}{2} + "
            "\\frac{1}{3}} = \\frac{1}{\\frac{5}{6}} = \\frac{6}{5}. "
            "Draft note (unchecked): the reciprocal shortcut is written as "
            "\\frac{1}{\\frac{1}{2} in the margin copy."
        ),
    },
    {
        "id": "radicals",
        "title": "Square roots and radicals",
        "body": (
            "The symbol \\sqrt{x} means the non-negative square root of x. "
            "Example: \\sqrt{49} = 7 and \\sqrt{2} is approximately 1.414. "
            "Draft note (unchecked): } simplify \\sqrt{18} + \\sqrt{8} by "
            "writing each term with \\sqrt{2 as the common factor."
        ),
    },
    {
        "id": "linear-equations",
        "title": "Linear equations",
        "body": (
            "Solve 3x - 7 = 11 by adding 7 to both sides, giving 3x = 18, then "
            "dividing by 3, giving x = 6. Whatever you do to one side of an "
            "equation you must do to the other side."
        ),
    },
    {
        "id": "quadratics",
        "title": "Quadratic equations",
        "body": (
            "For ax^2 + bx + c = 0 with a != 0, the solutions are "
            "x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}. The discriminant "
            "b^2 - 4ac tells you how many real solutions exist: positive means "
            "two, zero means one repeated solution, negative means none."
        ),
    },
    {
        "id": "exponents",
        "title": "Exponent rules",
        "body": (
            "Multiplying powers with the same base adds the exponents: "
            "2^3 * 2^4 = 2^7 = 128. Dividing subtracts them: 5^6 / 5^2 = 5^4. "
            "Any non-zero base to the power zero equals 1."
        ),
    },
    {
        "id": "percentages",
        "title": "Percentages",
        "body": (
            "To find 15 percent of 240, compute 240 * 15 / 100 = 36. A price "
            "rising from 80 to 92 has increased by 12, which is 12 / 80 = 0.15, "
            "i.e. a 15 percent increase. Draft note (unchecked): the shortcut "
            "is written 240/100*15 and also 1/2/3 in the margin."
        ),
    },
    {
        "id": "geometry-area",
        "title": "Areas of shapes",
        "body": (
            "The area of a triangle is half the base times the height. A "
            "triangle with base 10 and height 6 has area 30. The area of a "
            "circle with radius r is pi * r^2; for r = 3 that is about 28.27."
        ),
    },
    {
        "id": "sequences",
        "title": "Arithmetic sequences",
        "body": (
            "In an arithmetic sequence each term differs from the previous by "
            "a constant difference d. The nth term is a + (n - 1)d. For "
            "a = 4 and d = 3, the 10th term is 4 + 9 * 3 = 31."
        ),
    },
    {
        "id": "probability",
        "title": "Basic probability",
        "body": (
            "Probability equals favourable outcomes divided by total outcomes. "
            "Rolling a fair six-sided die, the probability of an even number "
            "is 3 / 6 = 1 / 2. Probabilities always lie between 0 and 1."
        ),
    },
]

# The same questions are asked of both agent versions. `check_expr` is an
# arithmetic expression the calculator tool evaluates so the agent can ground
# the model's numeric claim; `lint_section` names the section whose notation
# the lint tool inspects.
QUESTIONS = [
    {
        "id": "q1-nested-fraction",
        "question": (
            "Using the worksheet, evaluate the nested fraction "
            "1 / (1/2 + 1/3) and say whether the nested-fractions section "
            "contains any typesetting defect."
        ),
        "check_expr": "1 / (1/2 + 1/3)",
        "lint_section": "nested-fractions",
    },
    {
        "id": "q2-radical",
        "question": (
            "Using the worksheet, simplify sqrt(18) + sqrt(8) and say whether "
            "the radicals section contains any typesetting defect."
        ),
        "check_expr": "sqrt(18) + sqrt(8)",
        "lint_section": "radicals",
    },
    {
        "id": "q3-percentage",
        "question": (
            "Using the worksheet, what is 15 percent of 240, and does the "
            "percentages section contain any ambiguous notation?"
        ),
        "check_expr": "240 * 15 / 100",
        "lint_section": "percentages",
    },
    {
        "id": "q4-sequence",
        "question": (
            "Using the worksheet, what is the 10th term of the arithmetic "
            "sequence with first term 4 and difference 3?"
        ),
        "check_expr": "4 + 9 * 3",
        "lint_section": "sequences",
    },
]


def full_worksheet() -> str:
    """The whole worksheet as one blob (what the v1 agent sends)."""
    return "\n\n".join(
        f"## {s['title']} [{s['id']}]\n{s['body']}" for s in SECTIONS
    )


def section_by_id(section_id: str) -> dict:
    for section in SECTIONS:
        if section["id"] == section_id:
            return section
    raise KeyError(f"unknown section: {section_id}")
