"""Guards on the presentation layer.

These do not drive a browser; they assert the properties that keep the UI
honest and safe: user text is never rendered as HTML, and the only
``unsafe_allow_html`` calls in the app contain no interpolation.
"""

import ast
import re
from pathlib import Path

import pytest

from faqbot import FaqEngine, Outcome

APP = Path(__file__).resolve().parents[1] / "app.py"
SOURCE = APP.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)


def _unsafe_html_calls():
    """Every call that passes unsafe_allow_html=True."""
    for node in ast.walk(TREE):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == "unsafe_allow_html" and getattr(
                    keyword.value, "value", False
                ) is True:
                    yield node


def test_unsafe_html_is_only_used_for_static_literals():
    for call in _unsafe_html_calls():
        assert call.args, "unsafe_allow_html call with no body"
        body = call.args[0]
        # A literal, or an implicit concatenation of literals, has no way to
        # carry user input into the page.
        assert isinstance(body, ast.Constant) and isinstance(body.value, str), (
            "unsafe_allow_html must only ever render a static string literal; "
            f"found {ast.dump(body)[:80]} on line {call.lineno}"
        )


def test_no_fstring_markup_anywhere_in_the_app():
    assert "unsafe_allow_html=True" in SOURCE  # styling exists
    assert not re.search(r"f['\"]<", SOURCE), "f-string building raw HTML"


def test_user_turns_are_rendered_as_plain_text():
    # st.text() escapes nothing into markup; st.markdown would.
    assert "st.text(turn[\"text\"])" in SOURCE


@pytest.mark.parametrize(
    "payload",
    [
        "<script>alert('x')</script>",
        "<img src=x onerror=alert(1)>",
        "**not bold**",
        "[link](javascript:alert(1))",
    ],
)
def test_engine_never_echoes_user_markup_into_an_answer(payload):
    result = FaqEngine().answer(payload)
    assert payload not in result.text
    assert result.outcome in {Outcome.ABSTAIN, Outcome.CLARIFY}


def test_app_imports_its_answers_from_the_engine():
    # The UI must not carry its own copy of the FAQ content.
    assert "faq_answers" not in SOURCE
    assert "from faqbot import" in SOURCE
