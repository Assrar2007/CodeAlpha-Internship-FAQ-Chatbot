"""Loading and validation of the FAQ knowledge base.

The knowledge base is a plain JSON file (``faqbot/data/faq.json``) so that a
non-programmer can edit it. Every entry declares a review ``status`` which the
UI uses to tell confirmed facts apart from content inherited from the original
prototype.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

DEFAULT_KB_PATH = Path(__file__).resolve().parent / "data" / "faq.json"

#: Review states an entry may declare.
VERIFIED = "verified"
UNVERIFIED = "unverified"
VALID_STATUSES = frozenset({VERIFIED, UNVERIFIED})


class KnowledgeBaseError(ValueError):
    """Raised when the knowledge base file is missing or malformed."""


@dataclass(frozen=True)
class Link:
    label: str
    url: str


@dataclass(frozen=True)
class FaqEntry:
    """A single question/answer pair plus its provenance metadata."""

    id: str
    category: str
    question: str
    answer: str
    status: str = UNVERIFIED
    variants: tuple[str, ...] = ()
    source: str | None = None
    last_reviewed: str | None = None
    links: tuple[Link, ...] = ()

    @property
    def is_verified(self) -> bool:
        return self.status == VERIFIED

    @property
    def phrases(self) -> tuple[str, ...]:
        """Every phrase that should match this entry."""
        return (self.question, *self.variants)


@dataclass(frozen=True)
class KnowledgeBase:
    entries: tuple[FaqEntry, ...]
    escalation_message: str
    escalation_contacts: tuple[Link, ...] = ()
    version: int = 1
    path: Path | None = field(default=None, compare=False)

    def __len__(self) -> int:
        return len(self.entries)

    def __iter__(self):
        return iter(self.entries)

    @property
    def categories(self) -> tuple[str, ...]:
        seen: list[str] = []
        for entry in self.entries:
            if entry.category not in seen:
                seen.append(entry.category)
        return tuple(seen)

    def by_id(self, entry_id: str) -> FaqEntry:
        for entry in self.entries:
            if entry.id == entry_id:
                return entry
        raise KeyError(entry_id)

    def in_category(self, category: str) -> tuple[FaqEntry, ...]:
        return tuple(e for e in self.entries if e.category == category)

    @property
    def unverified(self) -> tuple[FaqEntry, ...]:
        return tuple(e for e in self.entries if not e.is_verified)


def _require_str(value: Any, field_name: str, entry_id: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise KnowledgeBaseError(
            f"Entry {entry_id!r}: {field_name!r} must be a non-empty string."
        )
    return value.strip()


def _optional_str(value: Any, field_name: str, entry_id: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise KnowledgeBaseError(
            f"Entry {entry_id!r}: {field_name!r} must be a string or null."
        )
    stripped = value.strip()
    return stripped or None


def _parse_links(raw: Any, context: str) -> tuple[Link, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise KnowledgeBaseError(f"{context}: 'links' must be a list.")
    links: list[Link] = []
    for item in raw:
        if not isinstance(item, dict):
            raise KnowledgeBaseError(f"{context}: each link must be an object.")
        url = item.get("url")
        label = item.get("label") or url
        if not isinstance(url, str) or not url.strip():
            raise KnowledgeBaseError(f"{context}: each link needs a 'url'.")
        url = url.strip()
        # Only http(s) links are allowed: anything else could be a javascript:
        # or data: URI that would be unsafe to render as a clickable link.
        if not url.lower().startswith(("http://", "https://")):
            raise KnowledgeBaseError(
                f"{context}: link {url!r} must start with http:// or https://."
            )
        links.append(Link(label=str(label).strip() or url, url=url))
    return tuple(links)


def _parse_entry(raw: Any, index: int) -> FaqEntry:
    if not isinstance(raw, dict):
        raise KnowledgeBaseError(f"Entry #{index} must be a JSON object.")
    entry_id = raw.get("id") or f"#{index}"
    entry_id = _require_str(entry_id, "id", entry_id)

    status = raw.get("status", UNVERIFIED)
    if status not in VALID_STATUSES:
        raise KnowledgeBaseError(
            f"Entry {entry_id!r}: 'status' must be one of "
            f"{sorted(VALID_STATUSES)}, got {status!r}."
        )

    variants_raw = raw.get("variants") or []
    if not isinstance(variants_raw, list) or not all(
        isinstance(v, str) for v in variants_raw
    ):
        raise KnowledgeBaseError(f"Entry {entry_id!r}: 'variants' must be a list of strings.")

    source = _optional_str(raw.get("source"), "source", entry_id)
    last_reviewed = _optional_str(raw.get("last_reviewed"), "last_reviewed", entry_id)
    if status == VERIFIED and not source:
        raise KnowledgeBaseError(
            f"Entry {entry_id!r} is marked verified but names no 'source'. "
            "A verified answer must say where it was confirmed."
        )

    return FaqEntry(
        id=entry_id,
        category=_require_str(raw.get("category", "General"), "category", entry_id),
        question=_require_str(raw.get("question"), "question", entry_id),
        answer=_require_str(raw.get("answer"), "answer", entry_id),
        status=status,
        variants=tuple(v.strip() for v in variants_raw if v.strip()),
        source=source,
        last_reviewed=last_reviewed,
        links=_parse_links(raw.get("links"), f"Entry {entry_id!r}"),
    )


def parse_knowledge_base(data: Any, path: Path | None = None) -> KnowledgeBase:
    """Validate an already-decoded knowledge base document."""
    if not isinstance(data, dict):
        raise KnowledgeBaseError("The knowledge base must be a JSON object.")

    raw_entries = data.get("entries")
    if not isinstance(raw_entries, list) or not raw_entries:
        raise KnowledgeBaseError("The knowledge base needs a non-empty 'entries' list.")

    entries = tuple(_parse_entry(raw, i) for i, raw in enumerate(raw_entries))

    ids = [e.id for e in entries]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise KnowledgeBaseError(f"Duplicate entry ids: {', '.join(duplicates)}.")

    escalation = data.get("escalation") or {}
    if not isinstance(escalation, dict):
        raise KnowledgeBaseError("'escalation' must be an object.")
    message = _optional_str(escalation.get("message"), "message", "escalation") or (
        "This assistant has no verified answer for that. Please ask the "
        "internship coordinator through your official channel."
    )

    return KnowledgeBase(
        entries=entries,
        escalation_message=message,
        escalation_contacts=_parse_links(escalation.get("contacts"), "escalation"),
        version=int(data.get("version", 1)),
        path=path,
    )


def load_knowledge_base(path: str | Path | None = None) -> KnowledgeBase:
    """Read and validate the knowledge base from disk."""
    kb_path = Path(path) if path is not None else DEFAULT_KB_PATH
    try:
        text = kb_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise KnowledgeBaseError(f"Cannot read knowledge base at {kb_path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise KnowledgeBaseError(f"{kb_path} is not valid JSON: {exc}") from exc
    return parse_knowledge_base(data, path=kb_path)


def entries_from_dicts(raw_entries: Iterable[dict[str, Any]]) -> Sequence[FaqEntry]:
    """Helper for tests and scripts that build entries in memory."""
    return tuple(_parse_entry(raw, i) for i, raw in enumerate(raw_entries))
