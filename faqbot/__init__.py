"""Internship FAQ assistant: knowledge base, matching engine and helpers.

The Streamlit presentation layer lives in ``app.py`` at the repository root and
imports from this package. Nothing in this package imports Streamlit, so the
matching logic can be tested and reused without a UI.
"""

from .knowledge import (
    FaqEntry,
    KnowledgeBase,
    KnowledgeBaseError,
    load_knowledge_base,
)
from .engine import Answer, FaqEngine, Outcome

__all__ = [
    "Answer",
    "FaqEngine",
    "FaqEntry",
    "KnowledgeBase",
    "KnowledgeBaseError",
    "Outcome",
    "load_knowledge_base",
]
