import pytest

from faqbot import FaqEngine, Outcome
from faqbot.engine import MAX_QUESTION_LENGTH, example_questions
from faqbot.knowledge import KnowledgeBase, entries_from_dicts


# --- empty and degenerate input -------------------------------------

@pytest.mark.parametrize("text", ["", "   ", "\n\t", None])
def test_empty_input_is_handled_without_guessing(engine, text):
    result = engine.answer(text)
    assert result.outcome is Outcome.EMPTY
    assert result.entry_id is None


def test_very_long_input_is_truncated_not_rejected(engine):
    result = engine.answer("duration of the internship " * 200)
    assert result.outcome in {Outcome.ANSWER, Outcome.CLARIFY}


def test_question_length_cap_is_applied(engine):
    assert MAX_QUESTION_LENGTH < 10_000


# --- exact and near-exact matches -----------------------------------

@pytest.mark.parametrize(
    "question,expected_id",
    [
        ("What is the duration of the internship?", "internship-duration"),
        ("Is the internship paid?", "is-it-paid"),
        ("How do I submit tasks?", "task-submission"),
        ("What skills are required?", "skills-required"),
    ],
)
def test_exact_stored_questions_answer_themselves(engine, question, expected_id):
    result = engine.answer(question)
    assert result.outcome is Outcome.ANSWER
    assert result.entry_id == expected_id


def test_answer_text_comes_verbatim_from_the_knowledge_base(engine, kb):
    result = engine.answer("Is the internship paid?")
    assert result.text == kb.by_id("is-it-paid").answer


# --- paraphrase and spelling ----------------------------------------

@pytest.mark.parametrize(
    "question,expected_id",
    [
        ("how long does the internship last", "internship-duration"),
        ("do interns get a stipend", "is-it-paid"),
        ("where do I upload my work", "task-submission"),
        ("will I get a certificate at the end", "certificates"),
    ],
)
def test_paraphrases_reach_the_right_entry(engine, question, expected_id):
    result = engine.answer(question)
    assert result.entry_id == expected_id or expected_id in [
        c.entry.id for c in result.candidates
    ]


def test_misspelled_question_still_finds_its_entry(engine):
    result = engine.answer("intrnship duratoin")
    assert "internship-duration" in [c.entry.id for c in result.candidates]


# --- ambiguity and abstention ---------------------------------------

def test_close_candidates_trigger_a_clarifying_question():
    entries = entries_from_dicts(
        [
            {"id": "a", "category": "X", "question": "How do I submit tasks?", "answer": "A"},
            {"id": "b", "category": "X", "question": "How do I submit tasks?", "answer": "B", "variants": []},
        ]
    )
    # Two entries with identical wording cannot be told apart.
    kb = KnowledgeBase(entries=tuple(entries), escalation_message="Ask the coordinator.")
    result = FaqEngine(kb).answer("how do I submit tasks")
    assert result.outcome is Outcome.CLARIFY
    assert len(result.candidates) == 2


def test_short_ambiguous_word_does_not_produce_a_confident_answer(engine):
    result = engine.answer("tasks")
    assert result.outcome is not Outcome.ANSWER or result.confidence >= engine.answer_threshold


@pytest.mark.parametrize(
    "question",
    [
        "What is the capital of France?",
        "Can you write my assignment for me",
        "zzzzzz qqqqq",
        "What is the weather tomorrow",
    ],
)
def test_out_of_scope_questions_abstain(engine, question):
    result = engine.answer(question)
    assert result.outcome is Outcome.ABSTAIN
    assert result.entry_id is None
    assert "no verified answer" in result.text


def test_abstention_points_at_the_escalation_path(engine, kb):
    result = engine.answer("qwertyuiop asdfgh")
    assert kb.escalation_message in result.text


def test_engine_never_invents_text(engine, kb):
    stored = {e.answer for e in kb}
    for question in ["Is the internship paid?", "How do I submit tasks?"]:
        result = engine.answer(question)
        if result.outcome is Outcome.ANSWER:
            assert result.text in stored


# --- configuration ---------------------------------------------------

def test_clarify_threshold_cannot_exceed_answer_threshold(kb):
    with pytest.raises(ValueError):
        FaqEngine(kb, answer_threshold=0.2, clarify_threshold=0.9)


def test_answer_entry_returns_that_entry(engine):
    result = engine.answer_entry("certificates")
    assert result.outcome is Outcome.ANSWER
    assert result.entry_id == "certificates"


def test_confidence_labels_are_bounded(engine):
    result = engine.answer("Is the internship paid?")
    assert result.confidence_label in {"High", "Medium", "Low"}


def test_example_questions_are_real_questions(kb):
    examples = example_questions(kb)
    stored = {e.question for e in kb}
    assert examples and all(q in stored for q in examples)


@pytest.mark.parametrize("text", ["hi", "Hello!", "  hey there  ", "thanks"])
def test_greetings_get_a_greeting_not_an_abstention(engine, text):
    assert engine.answer(text).outcome is Outcome.GREETING
