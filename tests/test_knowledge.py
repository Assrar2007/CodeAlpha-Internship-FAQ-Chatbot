import json

import pytest

from faqbot.knowledge import (
    KnowledgeBaseError,
    load_knowledge_base,
    parse_knowledge_base,
)

MINIMAL = {
    "entries": [
        {"id": "a", "category": "X", "question": "Q?", "answer": "A."},
    ]
}


def test_shipped_knowledge_base_loads(kb):
    assert len(kb) >= 9
    assert kb.categories
    assert kb.escalation_message


def test_every_entry_has_an_id_and_category(kb):
    for entry in kb:
        assert entry.id and entry.category and entry.question and entry.answer


def test_verified_entries_name_a_source(kb):
    for entry in kb:
        if entry.is_verified:
            assert entry.source, f"{entry.id} is verified but has no source"


def test_inherited_prototype_answers_are_flagged_unverified(kb):
    # Guard against someone silently promoting legacy content to "verified".
    assert kb.by_id("is-it-paid").status == "unverified"
    assert kb.by_id("internship-duration").status == "unverified"


def test_entries_must_be_present():
    with pytest.raises(KnowledgeBaseError):
        parse_knowledge_base({"entries": []})


def test_duplicate_ids_rejected():
    data = {"entries": [MINIMAL["entries"][0], MINIMAL["entries"][0]]}
    with pytest.raises(KnowledgeBaseError, match="Duplicate"):
        parse_knowledge_base(data)


def test_unknown_status_rejected():
    data = {"entries": [{**MINIMAL["entries"][0], "status": "probably-fine"}]}
    with pytest.raises(KnowledgeBaseError, match="status"):
        parse_knowledge_base(data)


def test_verified_without_source_rejected():
    data = {"entries": [{**MINIMAL["entries"][0], "status": "verified"}]}
    with pytest.raises(KnowledgeBaseError, match="source"):
        parse_knowledge_base(data)


def test_non_http_links_rejected():
    data = {
        "entries": [
            {**MINIMAL["entries"][0], "links": [{"url": "javascript:alert(1)"}]}
        ]
    }
    with pytest.raises(KnowledgeBaseError, match="http"):
        parse_knowledge_base(data)


def test_missing_file_reports_clearly(tmp_path):
    with pytest.raises(KnowledgeBaseError, match="Cannot read"):
        load_knowledge_base(tmp_path / "nope.json")


def test_malformed_json_reports_clearly(tmp_path):
    path = tmp_path / "faq.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(KnowledgeBaseError, match="not valid JSON"):
        load_knowledge_base(path)


def test_round_trip_from_file(tmp_path):
    path = tmp_path / "faq.json"
    path.write_text(json.dumps(MINIMAL), encoding="utf-8")
    loaded = load_knowledge_base(path)
    assert loaded.by_id("a").answer == "A."
