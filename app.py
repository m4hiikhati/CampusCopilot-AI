"""CampusCopilot AI: local retrieval and optional grounded Gemini answers."""
import streamlit as st

from src.agent import evidence_for, generate, settings, POLICY_WARNING, REFUSAL
from src.retrieval import Retriever

st.set_page_config(page_title="CampusCopilot AI", page_icon="🎓", layout="wide")
st.title("🎓 CampusCopilot AI")
st.caption("Unofficial KJSIT campus information assistant | Document-grounded RAG")
st.info("Verify important academic, examination and placement decisions with the college. Older handbook policies may not apply to your current academic year.")

@st.cache_resource
def get_retriever():
    return Retriever()

with st.sidebar:
    st.header("Knowledge base")
    mode = st.radio("Answer mode", ["Local evidence only", "Gemini grounded answer"])
    threshold = st.slider("Minimum similarity (experimental)", 0.0, 1.0, 0.75, 0.01)
    top_k = st.slider("Retrieved chunks", 1, 10, 5)
    st.caption("Similarity is not accuracy or probability. The threshold is not yet calibrated.")
    if st.button("Reload local index"):
        get_retriever.clear()
        st.rerun()
    if st.button("Clear conversation"):
        st.session_state.messages = []
        st.rerun()
    st.markdown("**Suggested questions**")
    st.caption("What are the library timings?\n\nCollege mein attendance ka rule kya hai?\n\nHow does campus placement work?")

key, model = settings()
consent = False
if mode == "Gemini grounded answer":
    st.caption(f"Configured model: {model}")
    consent = st.checkbox("I am authorized to send the question and relevant document excerpts to Google Gemini and understand API charges may apply.")
    if not key:
        st.warning("Add GEMINI_API_KEY to the local .env file. Never upload it to GitHub.")

try:
    retriever = get_retriever()
    st.sidebar.metric("Indexed chunks", len(retriever.chunks))
except Exception as exc:
    st.error(f"Local knowledge base is not ready ({type(exc).__name__}).")
    st.code("python src/retrieval.py build")
    st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []


def render_result(result):
    st.text(result["answer"])
    for warning in result.get("warnings", []):
        st.warning(warning)
    for source in result.get("sources", []):
        page = source.get("page")
        label = f"[{source['source_id']}] {source['title']}"
        if page is not None:
            label += f" | PDF page {page}"
        with st.expander(label):
            st.caption(f"Similarity: {source['score']:.3f} | {source.get('filename', '')}")
            st.text(source.get("verified_quote", source["content"]))
            url = source.get("source", "")
            if url.startswith("https://kjsit.somaiya.edu.in/"):
                st.link_button("Open official source", url)
            if page is not None:
                st.caption("PDF references use the local file and its physical page number; the link may lead to the handbook listing.")


for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            st.text(message["content"])
        else:
            render_result(message["content"])

question = st.chat_input("Ask a standalone campus question...",
                         disabled=(mode == "Gemini grounded answer" and (not consent or not key)))
if question:
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant"):
        with st.spinner("Searching campus documents..."):
            try:
                evidence = evidence_for(question, retriever, top_k, threshold)
                if mode == "Gemini grounded answer":
                    result = generate(question, evidence, key, model)
                else:
                    result = {
                        "status": "evidence_only",
                        "answer": "Potentially relevant excerpts (not a verified answer)." if evidence else REFUSAL,
                        "sources": evidence,
                        "warnings": [POLICY_WARNING] if any(e.get("source_type") == "pdf" for e in evidence) else []
                    }
            except Exception as exc:
                result = {"status": "error", "answer": f"Request failed ({type(exc).__name__}). Check local index, network, API key, model access or quota. No answer was invented.", "sources": [], "warnings": []}
        render_result(result)
    st.session_state.messages.append({"role": "assistant", "content": result})
