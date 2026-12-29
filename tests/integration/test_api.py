def test_request_creates_persistent_workflow(client):
    response = client.post(
        "/api/workflows",
        json={"message": "I want to cancel order #12345", "order_id": "12345"},
    )
    assert response.status_code == 201
    workflow_id = response.json()["id"]
    assert workflow_id.startswith("wf_")

    saved = client.get(f"/api/workflows/{workflow_id}").json()
    assert saved["current_state"] == "RECEIVED"

    events = client.get(f"/api/workflows/{workflow_id}/events").json()
    assert [e["event_type"] for e in events] == ["REQUEST_RECEIVED"]


def test_blank_message_is_rejected(client):
    assert client.post("/api/workflows", json={"message": "   "}).status_code == 422


def test_unknown_workflow_is_404(client):
    assert client.get("/api/workflows/wf_nope").status_code == 404