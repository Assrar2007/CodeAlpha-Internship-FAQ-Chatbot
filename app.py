"""Streamlit front end for the internship FAQ assistant.

This module is presentation only: every answer comes from :mod:`faqbot`, which
reads a reviewed knowledge base file. User text is never rendered as HTML.
"""

from __future__ import annotations

import streamlit as st

from faqbot import FaqEngine, KnowledgeBaseError, Outcome, load_knowledge_base
from faqbot.engine import MAX_QUESTION_LENGTH, example_questions

st.set_page_config(
    page_title="Internship FAQ Assistant",
    page_icon="💬",
    layout="centered",
)

# Styling is applied to the app's own chrome only. Nothing the user types is
# ever interpolated into markup.
st.markdown(
    """
    <style>
      .block-container { max-width: 46rem; padding-top: 2.5rem; }
      .disclaimer {
        border-left: 3px solid #cbd5e1;
        background: rgba(148, 163, 184, 0.12);
        padding: 0.75rem 1rem;
        border-radius: 0 6px 6px 0;
        font-size: 0.88rem;
        line-height: 1.5;
      }
      div[data-testid="stChatMessage"] { padding-top: 0.25rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def get_engine() -> FaqEngine:
    """Build the engine once per server process."""
    return FaqEngine(load_knowledge_base())


def init_state() -> None:
    st.session_state.setdefault("history", [])
    st.session_state.setdefault("pending", None)


def reset_conversation() -> None:
    st.session_state["history"] = []
    st.session_state["pending"] = None


def ask(question: str) -> None:
    """Queue a question to be answered on the next rerun."""
    st.session_state["pending"] = question


def record(role: str, text: str, meta: dict | None = None) -> None:
    st.session_state["history"].append({"role": role, "text": text, "meta": meta or {}})


# --------------------------------------------------------------------
# Rendering helpers. Every one of these uses st.write/st.markdown on text
# the app itself produced, or st.chat_message's plain-text body for user
# input; `unsafe_allow_html` is never used with user or knowledge data.
# --------------------------------------------------------------------

def render_provenance(entry) -> None:
    if entry is None:
        return
    if entry.is_verified:
        bits = [f"Verified · {entry.category}"]
        if entry.source:
            bits.append(f"Source: {entry.source}")
        if entry.last_reviewed:
            bits.append(f"Reviewed {entry.last_reviewed}")
        st.caption(" · ".join(bits))
    else:
        st.warning(
            f"**Not yet verified.** This answer was inherited from the original "
            f"prototype and has not been checked against an official source. "
            f"Treat it as a starting point, not as current policy. "
            f"(Category: {entry.category})",
            icon="⚠️",
        )
    for link in entry.links:
        st.markdown(f"[{link.label}]({link.url})")


def render_answer(answer, engine: FaqEngine, *, interactive: bool) -> None:
    """Render one assistant turn."""
    if answer.outcome in {Outcome.EMPTY, Outcome.GREETING}:
        st.write(answer.text)
        return

    if answer.outcome is Outcome.ANSWER:
        st.write(answer.text)
        entry = engine.entry_for(answer)
        render_provenance(entry)
        if answer.candidates:
            best = answer.candidates[0]
            with st.expander("Why this answer?"):
                st.write(
                    f"Match confidence: **{answer.confidence_label}** "
                    f"({answer.confidence:.0%}). Matched on the "
                    f"{best.rationale}."
                )
        return

    if answer.outcome is Outcome.CLARIFY:
        st.write(answer.text)
        for candidate in answer.candidates:
            label = candidate.entry.question
            if interactive:
                st.button(
                    label,
                    key=f"suggest-{candidate.entry.id}-{len(st.session_state['history'])}",
                    on_click=ask,
                    args=(label,),
                    use_container_width=True,
                )
            else:
                st.markdown(f"- {label}")
        st.caption(
            "If none of these is your question, it may not be covered by this FAQ."
        )
        return

    # ABSTAIN
    st.write(answer.text)
    for contact in engine.kb.escalation_contacts:
        st.markdown(f"[{contact.label}]({contact.url})")


def render_history(engine: FaqEngine) -> None:
    history = st.session_state["history"]
    for index, turn in enumerate(history):
        is_last = index == len(history) - 1
        with st.chat_message("user" if turn["role"] == "user" else "assistant"):
            if turn["role"] == "user":
                # Plain text: no markup, no HTML, no markdown injection.
                st.text(turn["text"])
            else:
                render_answer(turn["answer"], engine, interactive=is_last)


# --------------------------------------------------------------------
# App
# --------------------------------------------------------------------

def main() -> None:
    init_state()

    try:
        engine = get_engine()
    except KnowledgeBaseError as exc:
        st.title("💬 Internship FAQ Assistant")
        st.error(
            "The FAQ knowledge base could not be loaded, so the assistant "
            "cannot answer anything right now."
        )
        st.code(str(exc))
        st.info(
            "If you are running this yourself, check `faqbot/data/faq.json` "
            "against the format described in the README."
        )
        return

    kb = engine.kb

    st.title("💬 Internship FAQ Assistant")
    st.markdown(
        '<p class="disclaimer">An unofficial, student-built assistant that '
        "answers only from a small reviewed FAQ file. It is not a CodeAlpha "
        "support channel and cannot confirm current policy. For anything "
        "official, ask your internship coordinator.</p>",
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.subheader("About this assistant")
        st.write(
            f"{len(kb)} questions across {len(kb.categories)} categories. "
            f"{len(kb.unverified)} of them are still awaiting owner review."
        )
        st.caption(
            "Answers are looked up by text similarity. Nothing is generated, "
            "no external service is called, and nothing you type leaves this "
            "app."
        )
        st.divider()
        st.subheader("Topics covered")
        for category in kb.categories:
            with st.expander(category):
                for entry in kb.in_category(category):
                    mark = "✅" if entry.is_verified else "⚠️"
                    st.markdown(f"{mark} {entry.question}")
        st.divider()
        st.button(
            "Clear conversation",
            on_click=reset_conversation,
            use_container_width=True,
            help="Removes every message from this session.",
        )

    if not st.session_state["history"]:
        st.subheader("Try one of these")
        columns = st.columns(2)
        for index, question in enumerate(example_questions(kb, limit=4)):
            with columns[index % 2]:
                st.button(
                    question,
                    key=f"example-{index}",
                    on_click=ask,
                    args=(question,),
                    use_container_width=True,
                )
        st.caption("Or type your own question below.")

    render_history(engine)

    typed = st.chat_input(
        "Ask about the internship…",
        max_chars=MAX_QUESTION_LENGTH,
    )
    if typed:
        ask(typed)

    pending = st.session_state["pending"]
    if pending:
        st.session_state["pending"] = None
        record("user", pending)
        answer = engine.answer(pending)
        st.session_state["history"].append(
            {"role": "assistant", "text": answer.text, "answer": answer, "meta": {}}
        )
        st.rerun()


if __name__ == "__main__":
    main()
