import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(page_title="OpsPilot", page_icon="📦", layout="wide")
st.title("📦 OpsPilot")


def api(method: str, path: str, **kwargs):
    try:
        response = httpx.request(method, f"{API_URL}{path}", timeout=10, **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError as exc:
        st.error(f"API error: {exc}")
        st.stop()


submit_tab, history_tab = st.tabs(["New request", "Workflows"])

with submit_tab:
    with st.form("request", clear_on_submit=True):
        message = st.text_area("Customer message", max_chars=2000)
        order_id = st.text_input("Order ID (optional)", max_chars=32)
        customer_id = st.text_input("Customer ID (optional)", max_chars=32)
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
            st.success(f"Workflow created: {workflow['id']}")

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
        st.json(by_id[selected])
        st.subheader("Timeline")
        for event in api("GET", f"/api/workflows/{selected}/events"):
            st.write(f"✓ {event['created_at'][:19]} | {event['event_type']} → {event['new_state']}")