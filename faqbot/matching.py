"""Question matching.

The matcher is deliberately small and dependency-free so that it is easy to
reason about, fast to run, and testable without a model download or an API key.

Two complementary signals are combined:

1. **Word-level TF-IDF cosine similarity.** Good at paraphrases that reuse the
   vocabulary of the knowledge base ("how long is the internship" vs
   "what is the duration of the internship").
2. **Character 3-gram Jaccard similarity.** Good at spelling variation, where
   the word-level signal collapses to zero ("intrnship duratoin").

Each knowledge base entry is represented by several phrases (its canonical
question plus any variants); an entry scores as well as its best phrase.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Sequence

from .knowledge import FaqEntry

# Words that carry no topical signal. Kept short on purpose: an aggressive list
# would strip the only content word out of a question like "is it paid".
STOP_WORDS = frozenset(
    """a an and are as at be been do does doing for from had has have how i
    if in into is it its me my of on or our so that the their them then there
    these they this to us was we were what when where which who whom why will
    with you your""".split()
)

_WORD_RE = re.compile(r"[a-z0-9']+")

# Light-touch synonym expansion. Each key is normalised to its value's tokens
# before scoring, so colloquial phrasing reaches the same vocabulary as the
# knowledge base. Keep this list small and obviously correct.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "stipend": ("paid", "payment"),
    "salary": ("paid", "payment"),
    "money": ("paid", "payment"),
    "pay": ("paid", "payment"),
    "cost": ("paid", "payment"),
    "fee": ("paid", "payment"),
    "free": ("paid", "payment"),
    "long": ("duration",),
    "length": ("duration",),
    "weeks": ("duration",),
    "months": ("duration",),
    "month": ("duration",),
    "time": ("duration",),
    "cert": ("certificate",),
    "certs": ("certificate",),
    "certificates": ("certificate",),
    "certification": ("certificate",),
    "upload": ("submit",),
    "submission": ("submit",),
    "submitting": ("submit",),
    "send": ("submit",),
    "projects": ("task",),
    "project": ("task",),
    "tasks": ("task",),
    "assignments": ("task",),
    "assignment": ("task",),
    "job": ("placement",),
    "jobs": ("placement",),
    "hiring": ("placement",),
    "placed": ("placement",),
    "requirement": ("required", "skill"),
    "requirements": ("required", "skill"),
    "prerequisites": ("required", "skill"),
    "eligibility": ("required", "skill"),
    "eligible": ("required", "skill"),
    "skills": ("skill",),
    "internships": ("internship",),
    "intern": ("internship",),
    "interns": ("internship",),
    "company": ("codealpha",),
    "organisation": ("codealpha",),
    "organization": ("codealpha",),
    "linkedin": ("linkedin", "social"),
}


def normalise(text: str) -> str:
    """Lower-case, strip accents and collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", stripped.lower()).strip()


def tokenise(text: str, *, expand: bool = True) -> list[str]:
    """Split text into comparable tokens, dropping stop words."""
    tokens: list[str] = []
    for word in _WORD_RE.findall(normalise(text)):
        if word in STOP_WORDS:
            continue
        tokens.append(word)
        if expand:
            tokens.extend(SYNONYMS.get(word, ()))
    return tokens


def char_ngrams(text: str, n: int = 3) -> set[str]:
    padded = f" {re.sub(r'[^a-z0-9 ]', '', normalise(text))} "
    if len(padded) < n:
        return {padded}
    return {padded[i : i + n] for i in range(len(padded) - n + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    smaller, larger = (a, b) if len(a) <= len(b) else (b, a)
    dot = sum(weight * larger.get(term, 0.0) for term, weight in smaller.items())
    norm_a = math.sqrt(sum(w * w for w in a.values()))
    norm_b = math.sqrt(sum(w * w for w in b.values()))
    if not norm_a or not norm_b:
        return 0.0
    return dot / (norm_a * norm_b)


#: A query token is rewritten to a knowledge base token when their character
#: trigrams overlap at least this much *and* they share a first letter. A
#: transposed or dropped letter near the end of a word destroys a surprising
#: share of its trigrams, so this has to be fairly permissive; requiring the
#: same first letter is what keeps unrelated short words such as "paid" and
#: "said" from being conflated.
SPELLING_SIMILARITY = 0.3


def repair_tokens(tokens: Sequence[str], vocabulary: dict[str, set[str]]) -> list[str]:
    """Rewrite tokens the knowledge base has never seen to their closest match.

    This is what lets a misspelling reach the word-level signal: without it
    "duratoin" shares no token with any stored question and only the weaker
    character-level signal applies.
    """
    repaired: list[str] = []
    for token in tokens:
        if token in vocabulary or len(token) < 4:
            repaired.append(token)
            continue
        token_ngrams = char_ngrams(token)
        best, best_score = None, SPELLING_SIMILARITY
        for candidate, candidate_ngrams in vocabulary.items():
            if candidate[0] != token[0]:
                continue
            score = jaccard(token_ngrams, candidate_ngrams)
            if score > best_score:
                best, best_score = candidate, score
        repaired.append(best if best is not None else token)
        if best is not None:
            repaired.extend(SYNONYMS.get(best, ()))
    return repaired


@dataclass(frozen=True)
class Candidate:
    """One scored knowledge base entry."""

    entry: FaqEntry
    score: float
    matched_phrase: str
    lexical: float
    fuzzy: float

    @property
    def rationale(self) -> str:
        return (
            f"closest stored question: “{self.matched_phrase}” "
            f"(wording {self.lexical:.0%}, spelling {self.fuzzy:.0%})"
        )


class Matcher:
    """Scores a user question against every entry in a knowledge base.

    ``fuzzy_weight`` controls how much the character-level signal contributes;
    the lexical signal carries the rest.
    """

    def __init__(self, entries: Sequence[FaqEntry], *, fuzzy_weight: float = 0.35):
        if not 0.0 <= fuzzy_weight <= 1.0:
            raise ValueError("fuzzy_weight must be between 0 and 1")
        self.entries = tuple(entries)
        self.fuzzy_weight = fuzzy_weight
        self._phrases: list[tuple[int, str, list[str], set[str]]] = []
        for index, entry in enumerate(self.entries):
            for phrase in entry.phrases:
                self._phrases.append(
                    (index, phrase, tokenise(phrase), char_ngrams(phrase))
                )
        self._vocabulary = {
            token: char_ngrams(token)
            for _, _, tokens, _ in self._phrases
            for token in tokens
        }
        self._idf = self._build_idf()
        self._vectors = [
            self._vectorise(tokens) for _, _, tokens, _ in self._phrases
        ]

    def _build_idf(self) -> dict[str, float]:
        document_count = len(self._phrases) or 1
        frequencies: Counter[str] = Counter()
        for _, _, tokens, _ in self._phrases:
            frequencies.update(set(tokens))
        # Smoothed IDF, as in scikit-learn's default: never zero, so a term
        # present in every phrase still contributes a little.
        return {
            term: math.log((1 + document_count) / (1 + count)) + 1.0
            for term, count in frequencies.items()
        }

    def _vectorise(self, tokens: Iterable[str]) -> dict[str, float]:
        counts = Counter(tokens)
        if not counts:
            return {}
        total = sum(counts.values())
        return {
            term: (count / total) * self._idf.get(term, self._unseen_idf())
            for term, count in counts.items()
        }

    def _unseen_idf(self) -> float:
        # A term the knowledge base has never seen is maximally specific, but
        # it cannot match anything, so its exact weight only affects norms.
        return math.log(1 + len(self._phrases) or 1) + 1.0

    def rank(self, question: str, *, limit: int = 3) -> list[Candidate]:
        """Return the best-scoring candidates, highest first."""
        query_tokens = repair_tokens(tokenise(question), self._vocabulary)
        query_vector = self._vectorise(query_tokens)
        query_ngrams = char_ngrams(question)

        best_per_entry: dict[int, Candidate] = {}
        for position, (entry_index, phrase, _tokens, ngrams) in enumerate(self._phrases):
            lexical = _cosine(query_vector, self._vectors[position])
            fuzzy = jaccard(query_ngrams, ngrams)
            score = (1 - self.fuzzy_weight) * lexical + self.fuzzy_weight * fuzzy
            current = best_per_entry.get(entry_index)
            if current is None or score > current.score:
                best_per_entry[entry_index] = Candidate(
                    entry=self.entries[entry_index],
                    score=score,
                    matched_phrase=phrase,
                    lexical=lexical,
                    fuzzy=fuzzy,
                )

        ranked = sorted(
            best_per_entry.values(),
            # Ties broken by id so ordering is deterministic across runs.
            key=lambda c: (-c.score, c.entry.id),
        )
        return ranked[: max(0, limit)]
