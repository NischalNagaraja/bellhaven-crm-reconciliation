from __future__ import annotations

import json
import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from src.apply import apply_proposal
from src.crm import CRMClient
from src.state import StateStore


load_dotenv()
store = StateStore(os.getenv("STATE_DB", "data/review.db"))

st.set_page_config(page_title="Bellhaven CRM Review", layout="wide")
st.title("Bellhaven CRM Reconciliation Review")
st.caption("CRM writes occur only when you click Approve & Apply.")

all_rows = store.list_proposals()
counts = pd.Series([x["status"] for x in all_rows]).value_counts().to_dict() if all_rows else {}

c1, c2, c3, c4 = st.columns(4)
c1.metric("Pending", counts.get("pending", 0))
c2.metric("Applied", counts.get("applied", 0))
c3.metric("Rejected", counts.get("rejected", 0))
c4.metric("Total", len(all_rows))

status_filter = st.selectbox("Status", ["pending", "applied", "rejected", "all"])
rows = all_rows if status_filter == "all" else [r for r in all_rows if r["status"] == status_filter]

if not rows:
    st.info("No proposals in this view. Run `python -m src.pipeline plan` first.")
    st.stop()

df = pd.DataFrame([{
    "fingerprint": r["fingerprint"],
    "type": r["proposal_type"],
    "summary": r["summary"],
    "status": r["status"],
    "error": r["error_text"],
} for r in rows])
st.dataframe(df.drop(columns=["fingerprint"]), use_container_width=True, hide_index=True)

labels = [f'{r["proposal_type"]} — {r["summary"]}' for r in rows]
selected_label = st.selectbox("Review proposal", labels)
proposal = rows[labels.index(selected_label)]

evidence = json.loads(proposal["evidence_json"])
operations = json.loads(proposal["operations_json"])

left, right = st.columns(2)
with left:
    st.subheader("Supporting evidence")
    st.json(evidence, expanded=True)
with right:
    st.subheader("Proposed CRM operations")
    st.json(operations, expanded=True)

if proposal["error_text"]:
    st.error(proposal["error_text"])

if proposal["status"] == "pending":
    st.warning("Approve performs the shown mutation(s) against your isolated CRM sandbox.")
    approve_col, reject_col = st.columns(2)

    with approve_col:
        if st.button("Approve & Apply", type="primary", use_container_width=True):
            try:
                crm = CRMClient.from_env()
                result = apply_proposal(store, crm, proposal["fingerprint"])
                st.success(f"Applied successfully: {result}")
                st.rerun()
            except Exception as exc:
                st.error(f"Apply failed: {exc}")

    with reject_col:
        if st.button("Reject", use_container_width=True):
            store.reject(proposal["fingerprint"])
            st.success("Rejected. The same unchanged proposal will not be re-created on rerun.")
            st.rerun()

else:
    st.info(f"This proposal is already {proposal['status']}.")
