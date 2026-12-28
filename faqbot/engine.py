"""The decision layer: turn a ranked candidate list into one honest answer.

The engine never invents content. It either returns an answer that exists in
the knowledge base, asks the user to choose between close candidates, or says
plainly that it has nothing and points at the escalation path.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Sequence

from .knowledge import KnowledgeBase, load_knowledge_base
from .matching import Candidate, Matcher, normalise

# Maximum characters accepted from the input box. Longer input is truncated
# rather than rejected, so a pasted paragraph still gets an answer.
MAX_QUESTION_LENGTH = 500

#: Greetings get a greeting rather than "I have no verified answer for that".
GREETINGS = frozenset(
    {
        "hi", "hii", "hey", "hello", "yo", "hiya", "greetings",
        "good morning", "good afternoon", "good evening",
        "hi there", "hello there", "hey there", "thanks", "thank you", "ty",
    }
)


class Outcome(str, Enum):
    """What the engine decided to do with a question."""

    EMPTY = "empty"          #: nothing was typed
    GREETING = "greeting"    #: small talk, not a question
    ANSWER = "answer"        #: one entry matched well enough
    CLARIFY = "clarify"      #: several entries are plausible, ask which
    ABSTAIN = "abstain"      #: nothing in the knowledge base supports an answer


@dataclass(frozen=True)
class Answer:
    """The engine's reply. ``text`` is always plain text, never markup."""

    outcome: Outcome
    text: str
    entry_id: str | None = None
    confidence: float = 0.0
    candidates: tuple[Candidate, ...] = field(default=(), compare=False)

    @property
    def is_answered(self) -> bool:
        return self.outcome is Outcome.ANSWER

    @property
    def confidence_label(self) -> str:
        if self.confidence >= 0.65:
            return "High"
        if self.confidence >= 0.40:
            return "Medium"
        return "Low"


class FaqEngine:
    """Answers questions from a knowledge base, or declines to.

    ``answer_threshold``
        Minimum score for a single confident answer.
    ``clarify_threshold``
        Minimum score for an entry to be offered as a possible match.
    ``ambiguity_margin``
        If the runner-up is within this margin of the best candidate, the two
        are treated as equally plausible and the engine asks instead of
        guessing.
    """

    def __init__(
        self,
        knowledge_base: KnowledgeBase | None = None,
        *,
        answer_threshold: float = 0.42,
        clarify_threshold: float = 0.22,
        ambiguity_margin: float = 0.06,
        max_candidates: int = 3,
    ):
        if clarify_threshold > answer_threshold:
            raise ValueError("clarify_threshold must not exceed answer_threshold")
        self.kb = knowledge_base or load_knowledge_base()
        self.answer_threshold = answer_threshold
        self.clarify_threshold = clarify_threshold
        self.ambiguity_margin = ambiguity_margin
        self.max_candidates = max_candidates
        self.matcher = Matcher(self.kb.entries)

    # -- public API ----------------------------------------------------

    def answer(self, question: str) -> Answer:
        cleaned = (question or "").strip()[:MAX_QUESTION_LENGTH]
        if not cleaned:
            return Answer(
                outcome=Outcome.EMPTY,
                text="Type a question and I will look for it in the FAQ.",
            )

        if normalise(cleaned).rstrip("!.?") in GREETINGS:
            return Answer(
                outcome=Outcome.GREETING,
                text=(
                    "Hello. Ask me an internship FAQ question, or pick one of "
                    "the examples to get started."
                ),
            )

        candidates = self._plausible(cleaned)
        if not candidates:
            return Answer(outcome=Outcome.ABSTAIN, text=self._abstain_text())

        best = candidates[0]
        runner_up = candidates[1] if len(candidates) > 1 else None
        ambiguous = (
            runner_up is not None
            and best.score - runner_up.score < self.ambiguity_margin
        )

        if best.score >= self.answer_threshold and not ambiguous:
            return Answer(
                outcome=Outcome.ANSWER,
                text=best.entry.answer,
                entry_id=best.entry.id,
                confidence=best.score,
                candidates=tuple(candidates),
            )

        return Answer(
            outcome=Outcome.CLARIFY,
            text=(
                "I am not sure which of these you mean. Pick the closest "
                "question, or rephrase yours."
            ),
            confidence=best.score,
            candidates=tuple(candidates),
        )

    def answer_entry(self, entry_id: str) -> Answer:
        """Answer a stored question directly, e.g. when a suggestion is clicked."""
        entry = self.kb.by_id(entry_id)
        return Answer(
            outcome=Outcome.ANSWER,
            text=entry.answer,
            entry_id=entry.id,
            confidence=1.0,
        )

    def entry_for(self, answer: Answer):
        return self.kb.by_id(answer.entry_id) if answer.entry_id else None

    # -- internals -----------------------------------------------------

    def _plausible(self, question: str) -> list[Candidate]:
        ranked = self.matcher.rank(question, limit=self.max_candidates)
        return [c for c in ranked if c.score >= self.clarify_threshold]

    def _abstain_text(self) -> str:
        return (
            "I have no verified answer for that in my FAQ. "
            + self.kb.escalation_message
        )


def example_questions(kb: KnowledgeBase, limit: int = 4) -> Sequence[str]:
    """A few canonical questions, spread across categories, for the UI."""
    picked: list[str] = []
    for category in kb.categories:
        entries = kb.in_category(category)
        if entries:
            picked.append(entries[0].question)
        if len(picked) >= limit:
            break
    return picked[:limit]
