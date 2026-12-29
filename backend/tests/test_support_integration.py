from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.comment import Comment
from app.models.ticket import Ticket
from app.models.user import User


TOKEN = "support-integration-token-32chars!!"
CUSTOMER_A = "customer-a"
CUSTOMER_B = "customer-b"


def _headers(subject: str, email: str = "", name: str = "") -> dict:
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "X-Customer-Subject": subject,
    }
    if email:
        headers["X-Customer-Email"] = quote(email, safe="")
    if name:
        headers["X-Customer-Name"] = quote(name, safe="")
    return headers


@pytest.fixture()
def engine():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    try:
        yield test_engine
    finally:
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture()
def db_session(engine):
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(engine):
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    previous_token = settings.SUPPORT_INTEGRATION_TOKEN
    previous_url_base = settings.SUPPORT_TICKET_URL_BASE
    settings.SUPPORT_INTEGRATION_TOKEN = TOKEN
    settings.SUPPORT_TICKET_URL_BASE = "https://tickets.example"
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    settings.SUPPORT_INTEGRATION_TOKEN = previous_token
    settings.SUPPORT_TICKET_URL_BASE = previous_url_base


def _create_ticket(client, subject, request_id, **overrides):
    payload = {
        "request_id": request_id,
        "title": overrides.get("title", "Need help"),
        "description": overrides.get("description", "Details"),
        "priority": overrides.get("priority", "medium"),
    }
    if "followup_of" in overrides:
        payload["followup_of"] = overrides["followup_of"]
    return client.post(
        "/api/integrations/support/tickets",
        json=payload,
        headers=_headers(subject, email="user@example.com", name="Pat"),
    )


def test_unconfigured_token_returns_404(client):
    settings.SUPPORT_INTEGRATION_TOKEN = ""
    response = client.get(
        "/api/integrations/support/tickets",
        headers=_headers(CUSTOMER_A),
    )
    assert response.status_code == 404


def test_short_token_is_treated_as_unconfigured(client):
    settings.SUPPORT_INTEGRATION_TOKEN = "too-short"
    response = client.get(
        "/api/integrations/support/tickets",
        headers={"Authorization": "Bearer too-short", "X-Customer-Subject": CUSTOMER_A},
    )
    assert response.status_code == 404


def test_missing_or_wrong_bearer_is_rejected(client):
    missing = client.get(
        "/api/integrations/support/tickets",
        headers={"X-Customer-Subject": CUSTOMER_A},
    )
    wrong = client.get(
        "/api/integrations/support/tickets",
        headers={"Authorization": "Bearer " + ("x" * 32), "X-Customer-Subject": CUSTOMER_A},
    )
    assert missing.status_code == 401
    assert wrong.status_code == 401


def test_first_support_user_is_not_admin(client, db_session):
    response = _create_ticket(client, CUSTOMER_A, "req-first")
    assert response.status_code == 201
    db_session.expire_all()
    user = db_session.query(User).filter(User.basalt_id == CUSTOMER_A).one()
    assert user.role == "user"
    assert user.email == "user@example.com"


def test_create_is_idempotent_for_same_request_id(client):
    first = _create_ticket(client, CUSTOMER_A, "req-same")
    second = _create_ticket(client, CUSTOMER_A, "req-same", title="Changed title")
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["title"] == "Need help"
    assert first.json()["url"].endswith(f"/tickets/{first.json()['id']}")
    assert first.json()["created_at"].endswith("Z")


def test_same_request_id_for_another_customer_conflicts(client):
    created = _create_ticket(client, CUSTOMER_A, "req-shared")
    conflict = _create_ticket(client, CUSTOMER_B, "req-shared")
    assert created.status_code == 201
    assert conflict.status_code == 409


def test_tickets_are_isolated_by_customer(client):
    created = _create_ticket(client, CUSTOMER_A, "req-owned")
    ticket_id = created.json()["id"]

    listed = client.get(
        "/api/integrations/support/tickets",
        headers=_headers(CUSTOMER_B),
    )
    assert listed.status_code == 200
    assert listed.json() == {"items": [], "total": 0}

    hidden = client.get(
        f"/api/integrations/support/tickets/{ticket_id}",
        headers=_headers(CUSTOMER_B),
    )
    assert hidden.status_code == 404

    missing_user_list = client.get(
        "/api/integrations/support/tickets",
        headers=_headers("never-seen"),
    )
    assert missing_user_list.json()["items"] == []


def test_internal_notes_are_not_exposed(client, db_session):
    created = _create_ticket(client, CUSTOMER_A, "req-notes")
    ticket_id = created.json()["id"]
    db_session.expire_all()
    owner = db_session.query(User).filter(User.basalt_id == CUSTOMER_A).one()
    staff = User(
        basalt_id="staff-1",
        email="staff@example.com",
        name="Agent",
        role="handler",
    )
    db_session.add(staff)
    db_session.flush()
    db_session.add(
        Comment(
            ticket_id=ticket_id,
            user_id=staff.id,
            content="Public staff reply",
            is_internal=False,
        )
    )
    db_session.add(
        Comment(
            ticket_id=ticket_id,
            user_id=staff.id,
            content="Secret staff note",
            is_internal=True,
        )
    )
    db_session.commit()

    internal = client.post(
        f"/api/integrations/support/tickets/{ticket_id}/comments",
        json={"request_id": "c-int", "body": "desk only", "internal": True},
        headers=_headers(CUSTOMER_A),
    )
    public = client.post(
        f"/api/integrations/support/tickets/{ticket_id}/comments",
        json={"request_id": "c-pub", "body": "customer reply", "internal": False},
        headers=_headers(CUSTOMER_A),
    )
    assert internal.status_code == 201
    assert public.status_code == 201
    assert internal.json()["body"].startswith("[客服系统] ")

    detail = client.get(
        f"/api/integrations/support/tickets/{ticket_id}",
        headers=_headers(CUSTOMER_A),
    )
    assert detail.status_code == 200
    bodies = [item["body"] for item in detail.json()["comments"]]
    assert "Public staff reply" in bodies
    assert "customer reply" in bodies
    assert "Secret staff note" not in bodies
    assert all("[客服系统]" not in body for body in bodies)
    staff_flags = {item["body"]: item["staff"] for item in detail.json()["comments"]}
    assert staff_flags["Public staff reply"] is True
    assert staff_flags["customer reply"] is False
    for item in detail.json()["comments"]:
        assert "email" not in item
        assert set(item) == {"author", "staff", "body", "created_at"}
    assert owner.email not in str(detail.json())


def test_status_conflict_returns_current_status(client, db_session):
    created = _create_ticket(client, CUSTOMER_A, "req-status")
    ticket_id = created.json()["id"]
    db_session.expire_all()
    ticket = db_session.query(Ticket).filter(Ticket.id == ticket_id).one()
    ticket.status = "in_progress"
    db_session.commit()

    response = client.post(
        f"/api/integrations/support/tickets/{ticket_id}/transition",
        json={"transition": "resolve", "expected_status": "new"},
        headers=_headers(CUSTOMER_A),
    )
    assert response.status_code == 409
    assert response.json() == {"detail": "status_changed", "status": "in_progress"}


def test_reopen_rejects_closed_and_cancelled(client, db_session):
    closed = _create_ticket(client, CUSTOMER_A, "req-closed")
    cancelled = _create_ticket(client, CUSTOMER_A, "req-cancelled")
    closed_id = closed.json()["id"]
    cancelled_id = cancelled.json()["id"]

    db_session.expire_all()
    db_session.query(Ticket).filter(Ticket.id == closed_id).one().status = "closed"
    db_session.query(Ticket).filter(Ticket.id == cancelled_id).one().status = "cancelled"
    db_session.commit()

    closed_reopen = client.post(
        f"/api/integrations/support/tickets/{closed_id}/transition",
        json={"transition": "reopen", "expected_status": "closed"},
        headers=_headers(CUSTOMER_A),
    )
    cancelled_reopen = client.post(
        f"/api/integrations/support/tickets/{cancelled_id}/transition",
        json={"transition": "reopen", "expected_status": "cancelled"},
        headers=_headers(CUSTOMER_A),
    )
    assert closed_reopen.status_code == 409
    assert cancelled_reopen.status_code == 409


def test_comment_create_is_idempotent(client):
    created = _create_ticket(client, CUSTOMER_A, "req-comment")
    ticket_id = created.json()["id"]
    first = client.post(
        f"/api/integrations/support/tickets/{ticket_id}/comments",
        json={"request_id": "c-same", "body": "hello", "internal": False},
        headers=_headers(CUSTOMER_A),
    )
    second = client.post(
        f"/api/integrations/support/tickets/{ticket_id}/comments",
        json={"request_id": "c-same", "body": "hello again", "internal": False},
        headers=_headers(CUSTOMER_A),
    )
    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]
    assert second.json()["body"] == "hello"
