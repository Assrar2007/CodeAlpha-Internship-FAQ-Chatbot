import pytest

from faqbot.matching import Matcher, char_ngrams, jaccard, normalise, tokenise
from faqbot.knowledge import entries_from_dicts


def test_normalise_strips_case_accents_and_whitespace():
    assert normalise("  Héllo   WORLD ") == "hello world"


def test_tokenise_drops_stop_words():
    assert "the" not in tokenise("What is the duration of the internship?")


def test_tokenise_expands_synonyms():
    assert "paid" in tokenise("Is there a stipend?")


def test_jaccard_bounds():
    a = char_ngrams("internship")
    assert jaccard(a, a) == pytest.approx(1.0)
    assert jaccard(a, set()) == 0.0


def test_ranking_is_deterministic(kb):
    matcher = Matcher(kb.entries)
    first = [c.entry.id for c in matcher.rank("certificate")]
    second = [c.entry.id for c in matcher.rank("certificate")]
    assert first == second


def test_rank_respects_limit(kb):
    matcher = Matcher(kb.entries)
    assert len(matcher.rank("internship", limit=2)) == 2


def test_variants_can_win_the_match():
    entries = entries_from_dicts(
        [
            {
                "id": "duration",
                "category": "X",
                "question": "What is the duration of the internship?",
                "variants": ["How long is the internship?"],
                "answer": "...",
            },
            {"id": "other", "category": "X", "question": "Where do I submit tasks?", "answer": "..."},
        ]
    )
    best = Matcher(entries).rank("how long is the internship", limit=1)[0]
    assert best.entry.id == "duration"
    assert best.matched_phrase == "How long is the internship?"


def test_fuzzy_signal_survives_misspelling():
    entries = entries_from_dicts(
        [{"id": "d", "category": "X", "question": "What is the duration of the internship?", "answer": "..."}]
    )
    best = Matcher(entries).rank("intrnship duratoin", limit=1)[0]
    assert best.fuzzy > 0.2


def test_invalid_fuzzy_weight_rejected(kb):
    with pytest.raises(ValueError):
        Matcher(kb.entries, fuzzy_weight=1.5)


def test_repair_tokens_fixes_a_typo_against_the_vocabulary():
    from faqbot.matching import repair_tokens

    vocabulary = {w: char_ngrams(w) for w in ("internship", "duration", "certificate")}
    assert "duration" in repair_tokens(["duratoin"], vocabulary)


def test_repair_tokens_leaves_unknown_words_alone():
    from faqbot.matching import repair_tokens

    vocabulary = {w: char_ngrams(w) for w in ("internship", "duration")}
    assert repair_tokens(["kubernetes"], vocabulary) == ["kubernetes"]


def test_repair_tokens_leaves_short_words_alone():
    from faqbot.matching import repair_tokens

    assert repair_tokens(["pay"], {"paid": char_ngrams("paid")}) == ["pay"]


def test_repair_tokens_does_not_conflate_unrelated_similar_words():
    from faqbot.matching import repair_tokens

    vocabulary = {"paid": char_ngrams("paid")}
    assert repair_tokens(["said"], vocabulary) == ["said"]
