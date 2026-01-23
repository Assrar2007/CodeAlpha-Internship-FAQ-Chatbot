import streamlit as st
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

st.set_page_config(page_title="CodeAlpha Internship Chatbot", page_icon="🤖", layout="centered")

# CSS for chat bubbles
st.markdown("""
<style>
.user-msg {
    background-color: #DCF8C6;
    padding: 10px 15px;
    border-radius: 10px;
    margin-bottom: 10px;
    width: fit-content;
    max-width: 80%;
}
.bot-msg {
    background-color: #E8E8E8;
    padding: 10px 15px;
    border-radius: 10px;
    margin-bottom: 10px;
    width: fit-content;
    max-width: 80%;
}
</style>
""", unsafe_allow_html=True)

st.title("🤖 CodeAlpha Internship FAQ Chatbot")
st.write("Ask anything about the CodeAlpha internship.")

# === FAQ KNOWLEDGE BASE ===
faq_questions = [
    "What is CodeAlpha?",
    "What is the duration of the internship?",
    "How many tasks should I complete?",
    "What certificates will I receive?",
    "Is the internship paid?",
    "How do I submit tasks?",
    "Do we get placement support?",
    "What skills are required?",
    "Do I need to post on LinkedIn?"
]

faq_answers = [
    "CodeAlpha is a software development and training company offering internships in emerging tech domains.",
    "The internship duration is typically one month.",
    "You must complete a minimum of two tasks for successful completion.",
    "You will receive an offer letter and a verified completion certificate. A letter of recommendation is based on performance.",
    "No, the internship is currently unpaid but offers valuable experience.",
    "All tasks must be submitted through the Google Form link shared in the WhatsApp group.",
    "Yes, CodeAlpha provides placement and resume building support.",
    "Basic programming knowledge related to your domain is recommended.",
    "Yes, interns are encouraged to post progress and tag CodeAlpha on LinkedIn."
]

# NLP model setup
vectorizer = TfidfVectorizer()
X = vectorizer.fit_transform(faq_questions)

# Session chat history
if "history" not in st.session_state:
    st.session_state["history"] = []

# user input
user_input = st.text_input("Type your question:")

if st.button("Ask"):
    if user_input.strip():
        st.session_state["history"].append(("user", user_input))

        user_vec = vectorizer.transform([user_input])
        similarities = cosine_similarity(user_vec, X).flatten()
        best_idx = np.argmax(similarities)

        if similarities[best_idx] < 0.2:
            bot_response = "I'm not sure about that. Please contact the CodeAlpha support team for more details."
        else:
            bot_response = faq_answers[best_idx]

        st.session_state["history"].append(("bot", bot_response))

# Render chat
for sender, msg in st.session_state["history"]:
    if sender == "user":
        st.markdown(f"<div class='user-msg'>🧑: {msg}</div>", unsafe_allow_html=True)
    else:
        st.markdown(f"<div class='bot-msg'>🤖: {msg}</div>", unsafe_allow_html=True)

if st.button("Clear Chat"):
    st.session_state["history"] = []
