# Internship FAQ Assistant

**Live app: <https://codealpha-internship-faq-chatbot-wzmynxl5fpnx6dkxnpmk7t.streamlit.app>**

A small, dependency-light Streamlit app that answers internship FAQs **only**
from a reviewed knowledge base file. It never generates text, never calls an
external service, and says plainly when it does not know.

> **This is an unofficial student project.** It is not operated by or
> affiliated with CodeAlpha, and it is not an official support channel. Most of
> its current content was inherited from an earlier prototype and is clearly
> marked as *not yet verified* in the interface.

---

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows;  source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
streamlit run app.py
```

The app opens at <http://localhost:8501>. The only runtime dependency is
Streamlit — matching is implemented in the standard library, so start-up is
instant and there is no model to download and no API key to configure.

To run the tests:

```bash
pip install -r requirements-dev.txt
python -m pytest
```

---

## How it works

```
faqbot/data/faq.json   the knowledge base: questions, answers, provenance
faqbot/knowledge.py    loading and validation (no matching, no UI)
faqbot/matching.py     scoring a question against the knowledge base
faqbot/engine.py       deciding whether to answer, clarify or abstain
app.py                 Streamlit presentation only
tests/                 unit tests for all of the above
```

Nothing in `faqbot/` imports Streamlit, so the matching logic can be tested or
reused on its own.

### Matching

Each entry is represented by its canonical question plus any `variants`. A user
question is scored against every phrase using two complementary signals:

| Signal | What it catches | Weight |
| --- | --- | --- |
| Word-level TF-IDF cosine similarity | paraphrases that reuse the FAQ's vocabulary | 65% |
| Character 3-gram Jaccard similarity | spelling variation that kills the word-level signal | 35% |

Before scoring, a question is lower-cased and de-accented, stop words are
dropped, a short synonym list is applied (`stipend` → `paid`, `how long` →
`duration`, …), and any word the knowledge base has never seen is rewritten to
its closest known word when their trigrams overlap enough **and** they share a
first letter — so `duratoin` reaches `duration`, while `said` is never
confused with `paid`.

### Deciding what to say

| Score of the best match | Behaviour |
| --- | --- |
| ≥ 0.42, and clearly ahead of the runner-up | answer, with a confidence label and the matched phrase |
| ≥ 0.22, or too close to the runner-up to call | **clarify**: offer the closest stored questions as buttons |
| below 0.22 | **abstain**: say there is no verified answer and point at the escalation path |

Empty input and greetings are handled separately rather than being forced
through the matcher. These thresholds are constructor arguments on `FaqEngine`,
so they can be tuned without touching the matching code.

---

## Editing the knowledge base

Edit `faqbot/data/faq.json` — no Python required. One entry looks like this:

```json
{
  "id": "internship-duration",
  "category": "Programme",
  "question": "What is the duration of the internship?",
  "variants": ["How long is the internship?", "internship length"],
  "answer": "…",
  "status": "unverified",
  "source": null,
  "last_reviewed": null,
  "links": []
}
```

| Field | Meaning |
| --- | --- |
| `id` | stable, unique, kebab-case; used in tests and suggestion buttons |
| `category` | groups the entry in the sidebar |
| `question` | the canonical phrasing, shown as an example and a suggestion |
| `variants` | other phrasings that should reach this entry — the cheapest way to improve matching |
| `answer` | shown verbatim; the app never rewrites it |
| `status` | `verified` or `unverified` (see below) |
| `source` | where the answer was confirmed; **required** when `status` is `verified` |
| `last_reviewed` | `YYYY-MM-DD` of that confirmation |
| `links` | `{"label": …, "url": …}`; `http`/`https` only |

The file is validated on load. A duplicate `id`, an unknown `status`, a
`javascript:` link, or a `verified` entry with no `source` is rejected with a
readable error shown in the app rather than silently accepted.

### Verifying an answer

An entry is `unverified` until a human has checked it against a real source.
Unverified answers are shown behind a prominent warning; verified ones show a
quiet caption naming the source and review date. To promote an entry: confirm
the answer with the internship coordinator, correct the text if needed, set
`"status": "verified"`, and fill in `source` and `last_reviewed`.

**Nine of the ten shipped entries are `unverified`** — they are the original
prototype's hard-coded answers, rephrased to attribute them to the prototype
rather than to assert them as current policy. They need owner confirmation
before anyone relies on them, in particular the ones about payment, duration,
task count, certificates and submission.

### Contacts

`escalation.contacts` in the knowledge base is deliberately **empty**. No
support email, phone number or form link is invented anywhere in this
repository. Add them only once you have the real ones; until then the app tells
users to go through the official channel they were given when they joined.

---

## Safety and privacy

- **No unsafe rendering of user input.** User messages go through `st.text()`,
  which cannot inject markup. `unsafe_allow_html=True` is used only for the
  app's own static stylesheet and disclaimer, and a test asserts that it is
  never passed anything but a string literal.
- **No invented content.** Every answer is a verbatim string from the knowledge
  base. A test asserts that answers are always drawn from the stored set.
- **No data leaves the app.** There is no network call, no analytics, and no
  logging of what users type. Conversation history lives in Streamlit's
  per-session state and is gone when the session ends or "Clear conversation"
  is pressed.
- **No authority claimed.** The disclaimer is on screen at all times, and the
  knowledge base's one verified entry explains what the assistant is.

---

## Limitations

- Matching is lexical. A question that shares no vocabulary and no spelling
  with any stored phrase will not match, however obvious it is to a human.
- There is no multi-turn understanding: each question is answered on its own,
  with no memory of the previous one.
- The knowledge base is small and mostly unverified. The quality ceiling here
  is the content, not the matching.
- Editing the FAQ requires editing a file and restarting the app. There is no
  in-app admin editor, deliberately: it would mean writable state on the
  server, which does not fit a single-file deployment.

## Deployment

The repository is ready to deploy as-is. There are **no secrets, no
environment variables and no persistent storage** to configure, and nothing is
written to disk at runtime.

What is in place:

| | |
| --- | --- |
| Entry point | `app.py` at the repository root |
| Runtime dependencies | `requirements.txt` — Streamlit only |
| Presentation defaults | `.streamlit/config.toml` (theme, minimal toolbar, usage stats off, tracebacks kept off the page) |
| Start-up cost | one matcher build per process, via `@st.cache_resource` |

### Streamlit Community Cloud

Publishing needs your own Streamlit account and dashboard — it cannot be done
from the repository. The steps:

1. Sign in at <https://share.streamlit.io> with the GitHub account that owns
   this repository, and authorise Streamlit to read it.
2. Click **Create app**, then **Deploy a public app from GitHub**.
3. Set **Repository** to this repository, **Branch** to `main`, and
   **Main file path** to `app.py`.
4. Optionally set the app's URL subdomain on the same screen; this is the
   address the app will live at.
5. If the build fails on the Python version, reopen **Advanced settings** and
   choose a different one, then redeploy.
6. Click **Deploy**. The first build installs Streamlit and takes a few
   minutes; after that, every push to `main` redeploys automatically.

The app is deployed at <https://codealpha-internship-faq-chatbot-wzmynxl5fpnx6dkxnpmk7t.streamlit.app>
and tracks `main`, so every push to `main` redeploys it. If a change to
`requirements.txt` does not seem to take effect, use **⋮ → Reboot app** in the
dashboard to force a clean rebuild of the environment.

### Anywhere else

Any host that can run a Python process works, with no other changes:

```bash
pip install -r requirements.txt
streamlit run app.py --server.port $PORT --server.address 0.0.0.0
```

## Testing

65+ tests cover knowledge base validation, normalisation and spelling repair,
exact matches, paraphrases, misspellings, ambiguous questions, out-of-scope
questions, empty input, greetings, and the safe-rendering guarantees above.
