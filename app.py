"""Answer-first campus chatbot with optional references."""
import time
import streamlit as st

from src.agent import evidence_for, generate, settings, POLICY_WARNING, REFUSAL
from src.retrieval import Retriever

st.set_page_config(page_title="CampusCopilot AI", page_icon="🎓", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 850px; padding-top: 2.5rem; padding-bottom: 5rem;}
[data-testid="stSidebar"] {border-right: 1px solid #e5ded9;}
[data-testid="stChatMessage"] {border-radius: 14px; padding: .8rem; margin-bottom: .5rem;}
[data-testid="stChatInput"] {border-radius: 16px;}
.campus-brand {font-size: .75rem; letter-spacing: .15em; font-weight: 700; color: #8b263e;}
</style>
<div class="campus-brand">CAMPUSCOPILOT AI / KJSIT</div>
""", unsafe_allow_html=True)

@st.cache_resource
def get_retriever():
    return Retriever()

@st.cache_resource
def get_client():
    from google import genai
    key, _ = settings()
    return genai.Client(api_key=key)

if "messages" not in st.session_state:
    st.session_state.messages = []
if "answer_cache" not in st.session_state:
    st.session_state.answer_cache = {}

key, model = settings()
with st.sidebar:
    st.header("CampusCopilot")
    if st.button("＋ New chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.answer_cache = {}
        st.rerun()
    st.caption("AI answers are grounded in available campus documents.")
    mode = st.radio("Mode", ["Quick AI answers", "Local document search"])
    with st.expander("Advanced settings"):
        top_k = st.slider("Context chunks", 3, 8, 4)
        threshold = st.slider("Minimum similarity", 0.0, 1.0, 0.75, 0.01)
        st.caption("Similarity is not answer accuracy; threshold is experimental.")
        st.caption(f"AI model: {model}")
        if st.button("Reload knowledge base"):
            get_retriever.clear()
            get_client.clear()
            st.session_state.answer_cache = {}
            st.rerun()
    st.divider()
    st.caption("Independent student project. Not an official college service.")

ai_mode = mode == "Quick AI answers"
if ai_mode and not key:
    st.warning("Add GEMINI_API_KEY to your local .env file to enable direct answers.")
consent = False
if ai_mode and key:
    consent = st.checkbox(
        "Enable AI answers (I have permission to send relevant excerpts and questions to Gemini; API charges may apply).",
        key="ai_consent"
    )
blocked = ai_mode and (not key or not consent)

try:
    retriever = get_retriever()
    st.sidebar.caption(f"{len(retriever.chunks)} indexed knowledge chunks")
except Exception as exc:
    st.error(f"Knowledge base unavailable ({type(exc).__name__}).")
    st.code("python src/retrieval.py build")
    st.stop()


def render_result(result):
    st.markdown(result["answer"], unsafe_allow_html=False)
    if result.get("warnings"):
        st.caption("Policy dates may vary. Confirm important decisions with the college.")
    if result.get("sources"):
        with st.expander("View sources · " + str(len(result["sources"])), expanded=False):
            for s in result["sources"]:
                page = s.get("page")
                label = f"[{s['source_id']}] {s['title']}"
                if page is not None:
                    label += f" · PDF page {page}"
                st.text(label)
                quotes = s.get("verified_quotes") or [s.get("verified_quote", s["content"])]
                for quote in quotes:
                    st.text(quote)
                url = s.get("source", "")
                if url.startswith("https://kjsit.somaiya.edu.in/"):
                    st.link_button("Official source", url)
                if page is not None:
                    st.caption("Link may open the handbook listing.")
                st.divider()
    if result.get("elapsed") is not None:
        st.caption(f"{result['elapsed']:.1f}s · " + ("Cached answer" if result.get("cached") else "Response time"))


for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        if m["role"] == "user":
            st.text(m["content"])
        else:
            render_result(m["content"])

starter = None
if not st.session_state.messages:
    st.title("What can I help you with?")
    st.caption("Ask about your college in English or Hinglish.")
    prompts = [
        "What are the library timings?",
        "How does campus placement work?",
        "Attendance ka rule kya hai?",
        "How are term tests conducted?",
    ]
    cols = st.columns(2)
    for i, prompt in enumerate(prompts):
        with cols[i % 2]:
            if st.button(prompt, key=f"starter_{i}", use_container_width=True, disabled=blocked):
                starter = prompt
question = st.chat_input("Ask CampusCopilot...", disabled=blocked) or starter
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant"):
        start = time.perf_counter()
        cache_key = (question.strip(), model, top_k, threshold)
        cached = st.session_state.answer_cache.get(cache_key) if ai_mode else None
        if cached:
            result = {**cached, "cached": True}
        else:
            with st.spinner("Finding your answer..." if ai_mode else "Searching locally..."):
                try:
                    evidence = evidence_for(question, retriever, top_k, threshold)
                    if ai_mode:
                        result = generate(question, evidence, key, model, client=get_client()) if evidence else {
                            "status": "insufficient", "answer": REFUSAL, "sources": [], "warnings": []
                        }
                    else:
                        result = {
                            "status": "evidence_only",
                            "answer": "Relevant excerpts are available under View sources." if evidence else REFUSAL,
                            "sources": evidence,
                            "warnings": [POLICY_WARNING] if any(e.get("source_type") == "pdf" for e in evidence) else []
                        }
                except Exception as exc:
                    code = getattr(exc, "code", None)
                    if code in (401, 403):
                        message = "Gemini access denied. Check the API key and model permissions."
                    elif code == 404:
                        message = "The configured Gemini model is unavailable. Run python -m src.check_models and select an available model in .env."
                    elif code == 429:
                        message = "Gemini rate limit or quota reached. Check your API usage before retrying."
                    else:
                        message = f"Unable to answer right now ({type(exc).__name__}). Check your connection and Gemini configuration."
                    result = {"status": "error", "answer": message, "sources": [], "warnings": []}
            if ai_mode and result["status"] == "answered":
                if len(st.session_state.answer_cache) >= 50:
                    st.session_state.answer_cache.pop(next(iter(st.session_state.answer_cache)))
                st.session_state.answer_cache[cache_key] = result
        result = {**result, "elapsed": time.perf_counter() - start}
        render_result(result)
    st.session_state.messages.append({"role": "assistant", "content": result})
