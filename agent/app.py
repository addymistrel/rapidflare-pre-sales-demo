"""Streamlit chat UI for the demo.  Run:  streamlit run agent/app.py"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent.agent import DEFAULT_MODEL, CatalogAgent  # noqa: E402
from agent.catalog_tools import CATALOG  # noqa: E402

st.set_page_config(page_title="Jetson Product Assistant", page_icon="🟩", layout="wide")

SAMPLES = [
    "What is the power envelope of the Jetson Orin NX 16GB, including Super mode, and where is that in the datasheet?",
    "Compare the Jetson AGX Orin 64GB and the Jetson AGX Orin Industrial for a hot factory floor.",
    "I need a fanless box with at least 2 PoE ports, that works down to -20 °C and runs from 24 V. Options?",
    "We're building an onboard vision system for railway rolling stock with 4 GMSL cameras. What do you recommend?",
    "Which systems are built on the Jetson Xavier NX, and are any of them end-of-life?",
    "What's the price and lead time for 500 units of the Jetson AGX Orin 64GB?",
]


@st.cache_resource
def get_agent(model: str) -> CatalogAgent:
    return CatalogAgent(model=model)


with st.sidebar:
    st.markdown("### Jetson Product Assistant")
    st.caption("Demo built by Rapidflare for NVIDIA Marketplace")
    model = st.text_input("Groq model", DEFAULT_MODEL)
    show_tools = st.toggle("Show tool calls (how the answer was found)", value=True)
    agent = get_agent(model)
    p = agent.catalog.products
    st.metric("Products in catalog", len(p))
    st.write(p.product_category.value_counts().rename("count"))
    st.markdown("**Try a question**")
    for q in SAMPLES:
        if st.button(q, use_container_width=True):
            st.session_state.pending = q
    if st.button("Clear chat", type="secondary"):
        st.session_state.messages = []
        st.rerun()

tab_chat, tab_catalog = st.tabs(["💬 Assistant", "📊 Catalog"])

with tab_catalog:
    st.caption(f"Source: {CATALOG.name}, built from the 20 datasheet PDFs by the ingestion pipeline (no LLM).")
    sheet = st.radio("Sheet", ["Products", "Specs", "Relationships", "QA_Log"], horizontal=True)
    df = {"Products": agent.catalog.products, "Specs": agent.catalog.specs,
          "Relationships": agent.catalog.relationships, "QA_Log": agent.catalog.qa}[sheet]
    st.dataframe(df, use_container_width=True, height=600)

with tab_chat:
    st.session_state.setdefault("messages", [])
    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if show_tools and m.get("tools"):
                with st.expander(f"🔧 {len(m['tools'])} tool call(s) against the catalog"):
                    for t in m["tools"]:
                        st.code(f"{t['tool']}({t['args']})", language="python")
                        st.json(t["result"], expanded=False)

    question = st.chat_input("Ask about Jetson modules and partner systems…")
    question = question or st.session_state.pop("pending", None)
    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Searching the catalog…"):
                history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages[:-1]][-6:]
                try:
                    result = agent.ask(question, history=history)
                    answer, tools = result.answer, result.tool_calls
                    if result.grounded:
                        answer += "\n\n*✔ Checked against the catalog evidence before answering*"
                except Exception as e:  # rate limits etc. on the free tier
                    answer, tools = f"⚠️ The model call failed: `{type(e).__name__}: {e}`", []
            st.markdown(answer)
            if show_tools and tools:
                with st.expander(f"🔧 {len(tools)} tool call(s) against the catalog"):
                    for t in tools:
                        st.code(f"{t['tool']}({t['args']})", language="python")
                        st.json(t["result"], expanded=False)
        st.session_state.messages.append({"role": "assistant", "content": answer, "tools": tools})
