"""CampusCopilot AI: local retrieval and optional grounded Gemini answers."""
import streamlit as st

from src.agent import evidence_for, generate, settings, POLICY_WARNING, REFUSAL
from src.retrieval import Retriever

st.set_page_config(page_title="CampusCopilot AI", page_icon="🎓", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1050px; padding-top: 2.4rem; padding-bottom: 6rem;}
[data-testid="stSidebar"] {border-right: 1px solid #e5ded9;}
[data-testid="stChatMessage"] {border: 1px solid #e9e0da; border-radius: 16px; padding: 1rem; margin-bottom: .7rem;}
[data-testid="stExpander"] {border: 1px solid #e9e0da; border-radius: 12px;}
[data-testid="stChatInput"] {border-radius: 14px;}
div[data-testid="stMetric"] {background: #fff; border: 1px solid #e9e0da; padding: 12px; border-radius: 12px;}
.campus-brand {font-size: .75rem; letter-spacing: .16em; font-weight: 700; color: #8b263e;}
.campus-title {font-size: clamp(2rem, 5vw, 3.3rem); font-weight: 750; letter-spacing: -.045em; line-height: 1.08; color: #292323; margin: .6rem 0;}
.campus-sub {font-size: 1rem; line-height: 1.6; color: #645956; max-width: 720px;}
.campus-hero {padding: 1.9rem 1.7rem; background: #fff; border: 1px solid #e9e0da; border-top: 4px solid #8b263e; border-radius: 18px; margin: .5rem 0 1.5rem;}
</style>
<div class="campus-hero">
  <div class="campus-brand">CAMPUSCOPILOT AI / STUDENT KNOWLEDGE HUB</div>
  <div class="campus-title">Your campus.<br>One conversation.</div>
  <div class="campus-sub">Discover KJSIT academics, library services, examination policies and placement information through document-grounded search.</div>
</div>
""", unsafe_allow_html=True)
st.caption("Independent educational prototype • Not an official KJSIT service")

@st.cache_resource
def get_retriever():
    return Retriever()

with st.sidebar:
    st.markdown("### CampusCopilot")
    st.caption("STUDENT KNOWLEDGE HUB")
    st.divider()
    st.subheader("Search settings")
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
    st.divider()
    st.caption("Important academic decisions should be confirmed with the college. Historical policies may be outdated.")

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
    if result.get("status") == "answered":
        st.caption("AI-generated answer · Source-linked")
    elif result.get("status") == "evidence_only":
        st.caption("Local document search")
    st.write(result["answer"], unsafe_allow_html=False)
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

blocked = mode == "Gemini grounded answer" and (not consent or not key)
starter = None
if not st.session_state.messages:
    st.markdown("#### What would you like to know?")
    st.caption("Choose a starting question or type your own.")
    starters = [
        ("Library", "What are the library timings at KJSIT?"),
        ("Academics", "How does the institute monitor attendance?"),
        ("Examinations", "How are term tests conducted?"),
        ("Placements", "How does campus placement work?"),
    ]
    cols = st.columns(2)
    for i, (category, prompt) in enumerate(starters):
        with cols[i % 2]:
            if st.button(f"{category}  ·  {prompt}", key=f"starter_{i}",
                         use_container_width=True, disabled=blocked):
                starter = prompt
    st.caption("English and Hinglish supported • Source references included")
question = st.chat_input("Ask about your campus...", disabled=blocked) or starter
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
