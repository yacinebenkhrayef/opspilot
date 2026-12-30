import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="OpsPilot", page_icon="📦", layout="wide")
st.title("📦 OpsPilot")


def api(method: str, path: str, **kwargs):
    try:
        response = httpx.request(method, f"{API_URL}{path}", timeout=90, **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        st.error(f"API error {exc.response.status_code}: {exc.response.text}")
        st.stop()
    except httpx.HTTPError as exc:
        st.error(f"API unreachable: {exc}")
        st.stop()


submit_tab, history_tab = st.tabs(["New request", "Workflows"])

with submit_tab:
    with st.form("request"):
        message = st.text_area("Customer message", max_chars=2000)
        order_id = st.text_input("Order ID (optional)", max_chars=32)
        customer_id = st.text_input("Customer ID (needed for any action)", max_chars=32)
        sent = st.form_submit_button("Submit")
    if sent:
        if not message.strip():
            st.warning("Write a message first.")
        else:
            workflow = api(
                "POST",
                "/api/workflows",
                json={
                    "message": message,
                    "order_id": order_id or None,
                    "customer_id": customer_id or None,
                },
            )
            st.info(f"Workflow created: {workflow['id']}")
            with st.spinner("Processing..."):
                done = api("POST", f"/api/workflows/{workflow['id']}/process")
            st.success(f"{done['intent']} → {done['current_state']} (risk: {done['risk_level']})")

with history_tab:
    st.button("Refresh")
    workflows = api("GET", "/api/workflows")
    if not workflows:
        st.info("No workflows yet.")
    else:
        by_id = {w["id"]: w for w in workflows}
        selected = st.selectbox(
            "Workflow",
            list(by_id),
            format_func=lambda i: f"{i} | {by_id[i]['current_state']}",
        )
        if by_id[selected]["current_state"] == "RECEIVED" and st.button("Process now"):
            api("POST", f"/api/workflows/{selected}/process")
            st.rerun()
        st.json(by_id[selected])
        st.subheader("Proposed actions")
        st.json(api("GET", f"/api/workflows/{selected}/actions"))
        st.subheader("Timeline")
        for event in api("GET", f"/api/workflows/{selected}/events"):
            label = event["new_state"] or event["event_type"]
            with st.expander(f"✓ {event['created_at'][:19]} | {label}"):
                st.json(event["details"])