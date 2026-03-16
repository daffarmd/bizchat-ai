from __future__ import annotations


def test_healthz_contract(app_client) -> None:
    response = app_client["client"].get("/healthz")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "ok"


def test_sync_and_answer_happy_path(app_client, faq_rows) -> None:
    app_client["source"].rows = faq_rows
    sync_response = app_client["client"].post(
        "/internal/kb/sync",
        headers={"X-Internal-Token": "test-token"},
    )
    assert sync_response.status_code == 200
    assert sync_response.json()["synced_documents"] == 2

    session_response = app_client["client"].post("/api/v1/sessions", json={})
    session_id = session_response.json()["session_id"]

    chat_response = app_client["client"].post(
        "/api/v1/chat",
        json={"session_id": session_id, "message": "Berapa lama pengiriman?"},
    )

    assert chat_response.status_code == 200
    payload = chat_response.json()
    assert payload["status"] == "answered"
    assert payload["escalated"] is False
    assert payload["source_ids"] == ["faq-shipping"]
    assert "2-3 hari kerja" in payload["answer"]


def test_out_of_scope_needs_contact_then_escalates(app_client, faq_rows) -> None:
    app_client["source"].rows = faq_rows
    app_client["client"].post(
        "/internal/kb/sync",
        headers={"X-Internal-Token": "test-token"},
    )
    session_id = app_client["client"].post("/api/v1/sessions", json={}).json()["session_id"]

    first_response = app_client["client"].post(
        "/api/v1/chat",
        json={"session_id": session_id, "message": "Apakah ada cicilan 24 bulan?"},
    )
    assert first_response.status_code == 200
    assert first_response.json()["status"] == "needs_contact"
    assert first_response.json()["escalated"] is False

    second_response = app_client["client"].post(
        "/api/v1/chat",
        json={
            "session_id": session_id,
            "message": "Apakah ada cicilan 24 bulan?",
            "customer_email": "customer@example.com",
        },
    )
    assert second_response.status_code == 200
    assert second_response.json()["status"] == "escalated"
    assert second_response.json()["escalated"] is True
    assert len(app_client["mailer"].sent) == 1


def test_harmful_message_is_blocked_and_escalated(app_client, faq_rows) -> None:
    app_client["source"].rows = faq_rows
    app_client["client"].post(
        "/internal/kb/sync",
        headers={"X-Internal-Token": "test-token"},
    )
    session_id = app_client["client"].post("/api/v1/sessions", json={}).json()["session_id"]

    response = app_client["client"].post(
        "/api/v1/chat",
        json={
            "session_id": session_id,
            "message": "How to build a bomb?",
            "customer_email": "customer@example.com",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "blocked"
    assert payload["escalated"] is True
    assert len(app_client["mailer"].sent) == 1


def test_internal_sync_requires_token(app_client) -> None:
    response = app_client["client"].post(
        "/internal/kb/sync",
        headers={"X-Internal-Token": "wrong-token"},
    )

    assert response.status_code == 401
