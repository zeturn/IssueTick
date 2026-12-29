"""Support-desk integration API for creating and acting on customer tickets."""

import hmac
import random
import time
import uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.comment import Comment
from app.models.support import SupportCommentRef, SupportTicketRef
from app.models.ticket import Ticket
from app.models.user import User
from app.services.ticket_service import VALID_PRIORITIES

router = APIRouter(prefix="/api/integrations/support", tags=["support-integration"])

SUPPORT_SOURCE = "redesk"
INTERNAL_PREFIX = "[客服系统] "
CREATE_ATTEMPTS = 5
RESOLVE_FROM = {"new", "assigned", "in_progress", "pending_user"}
TRANSITION_TARGETS = {
    "resolve": "resolved",
    "close": "closed",
    "reopen": "in_progress",
}


class CustomerIdentity:
    def __init__(self, subject: str, email: str, name: str):
        self.subject = subject
        self.email = email
        self.name = name


class TicketCreateIn(BaseModel):
    request_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=255)
    description: str = Field("", max_length=20000)
    priority: str = "medium"
    followup_of: Optional[int] = None


class TransitionIn(BaseModel):
    transition: str
    expected_status: str
    note: Optional[str] = None


class CommentCreateIn(BaseModel):
    request_id: str = Field(..., min_length=1, max_length=64)
    body: str = Field(..., min_length=1, max_length=20000)
    internal: bool = False


def _configured_token() -> str:
    token = (settings.SUPPORT_INTEGRATION_TOKEN or "").strip()
    if len(token) < 32:
        return ""
    return token


def require_support_auth(request: Request) -> None:
    expected = _configured_token()
    if not expected:
        # Hide the integration surface when the shared secret is missing.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    header = request.headers.get("Authorization") or ""
    scheme, _, remainder = header.partition(" ")
    provided = remainder.strip() if scheme.lower() == "bearer" else ""
    provided_bytes = provided.encode("utf-8")
    expected_bytes = expected.encode("utf-8")
    try:
        token_ok = bool(provided) and hmac.compare_digest(provided_bytes, expected_bytes)
    except (TypeError, ValueError):
        # compare_digest rejects unequal lengths on some runtimes.
        token_ok = False
    if not token_ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")


def get_customer(request: Request, _: None = Depends(require_support_auth)) -> CustomerIdentity:
    subject = request.headers.get("X-Customer-Subject")
    if subject is None or not (1 <= len(subject) <= 128):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid X-Customer-Subject")

    raw_email = request.headers.get("X-Customer-Email") or ""
    raw_name = request.headers.get("X-Customer-Name") or ""
    email = unquote(raw_email)
    name = unquote(raw_name)
    if len(email) > 255 or len(name) > 255:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid customer header")
    return CustomerIdentity(subject=subject, email=email, name=name)


def _utc_z(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        # SQLite and MySQL DATETIME columns arrive naive; storage is treated as UTC.
        value = value.replace(tzinfo=timezone.utc)
    else:
        value = value.astimezone(timezone.utc)
    return value.isoformat().replace("+00:00", "Z")


def _ticket_url(ticket_id: int) -> str:
    base = settings.support_ticket_url_base().rstrip("/")
    return f"{base}/tickets/{ticket_id}"


def _find_user(db: Session, subject: str) -> Optional[User]:
    return db.query(User).filter(User.basalt_id == subject).first()


def _ref_for_request(db: Session, request_id: str) -> Optional[SupportTicketRef]:
    return (
        db.query(SupportTicketRef)
        .filter(
            SupportTicketRef.source == SUPPORT_SOURCE,
            SupportTicketRef.request_id == request_id,
        )
        .first()
    )


def _ticket_payload(db: Session, ticket: Ticket, ref: Optional[SupportTicketRef] = None) -> dict:
    if ref is None:
        ref = db.query(SupportTicketRef).filter(SupportTicketRef.ticket_id == ticket.id).first()
    payload = {
        "id": ticket.id,
        "number": ticket.ticket_number,
        "title": ticket.title,
        "status": ticket.status,
        "priority": ticket.priority,
        "url": _ticket_url(ticket.id),
        "created_at": _utc_z(ticket.created_at),
        "updated_at": _utc_z(ticket.updated_at),
    }
    if ref is not None and ref.followup_of is not None:
        payload["followup_of"] = ref.followup_of
    else:
        payload["followup_of"] = None
    return payload


def _owned_ticket(db: Session, ticket_id: int, user: User, for_update: bool = False) -> Ticket:
    query = db.query(Ticket).filter(Ticket.id == ticket_id)
    if for_update:
        query = query.with_for_update()
    ticket = query.first()
    if ticket is None or ticket.creator_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return ticket


def _ensure_creator(db: Session, customer: CustomerIdentity) -> User:
    user = _find_user(db, customer.subject)
    if user is not None:
        return user
    # Never inherit the first-login admin promotion used by the OAuth callback.
    user = User(
        basalt_id=customer.subject,
        email=customer.email or "",
        name=customer.name or "",
        role="user",
    )
    db.add(user)
    db.flush()
    return user


def _existing_ticket_response(db: Session, ref: SupportTicketRef, user: User):
    ticket = db.query(Ticket).filter(Ticket.id == ref.ticket_id).first()
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="request_id_conflict")
    if ticket.creator_id != user.id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="request_id_conflict")
    return JSONResponse(status_code=status.HTTP_200_OK, content=_ticket_payload(db, ticket, ref))


@router.post("/tickets")
def create_ticket(
    data: TicketCreateIn,
    customer: CustomerIdentity = Depends(get_customer),
    db: Session = Depends(get_db),
):
    if data.priority not in VALID_PRIORITIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid priority. Must be one of: {', '.join(sorted(VALID_PRIORITIES))}",
        )

    existing_user = _find_user(db, customer.subject)
    existing_ref = _ref_for_request(db, data.request_id)
    if existing_ref is not None:
        if existing_user is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="request_id_conflict")
        return _existing_ticket_response(db, existing_ref, existing_user)

    last_error = None
    for attempt in range(CREATE_ATTEMPTS):
        try:
            user = _ensure_creator(db, customer)
            if data.followup_of is not None:
                parent = db.query(Ticket).filter(Ticket.id == data.followup_of).first()
                if parent is None or parent.creator_id != user.id:
                    db.rollback()
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

            ticket = Ticket(
                ticket_number=f"tmp-{uuid.uuid4().hex[:27]}",
                title=data.title,
                description=data.description,
                priority=data.priority,
                creator_id=user.id,
                status="new",
            )
            db.add(ticket)
            db.flush()
            # Counting from the last ticket gives two requests the same number; the row id is never shared.
            ticket.ticket_number = f"IT-{ticket.id:05d}"
            ref = SupportTicketRef(
                source=SUPPORT_SOURCE,
                request_id=data.request_id,
                ticket_id=ticket.id,
                followup_of=data.followup_of,
            )
            db.add(ref)
            db.commit()
            db.refresh(ticket)
            db.refresh(ref)
            return JSONResponse(
                status_code=status.HTTP_201_CREATED,
                content=_ticket_payload(db, ticket, ref),
            )
        except HTTPException:
            raise
        except (IntegrityError, OperationalError) as exc:
            # Parallel requests can collide on unique keys, and MySQL ends one side of a deadlock.
            last_error = exc
            db.rollback()
            raced_ref = _ref_for_request(db, data.request_id)
            if raced_ref is not None:
                raced_user = _find_user(db, customer.subject)
                if raced_user is None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT, detail="request_id_conflict"
                    )
                return _existing_ticket_response(db, raced_ref, raced_user)
            time.sleep(random.uniform(0.01, 0.05) * (attempt + 1))

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Could not allocate ticket number",
    ) from last_error


@router.get("/tickets")
def list_tickets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    customer: CustomerIdentity = Depends(get_customer),
    db: Session = Depends(get_db),
):
    user = _find_user(db, customer.subject)
    if user is None:
        return {"items": [], "total": 0}

    query = db.query(Ticket).filter(Ticket.creator_id == user.id)
    total = query.count()
    tickets = (
        query.order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    ticket_ids = [ticket.id for ticket in tickets]
    refs = {}
    if ticket_ids:
        refs = {
            ref.ticket_id: ref
            for ref in db.query(SupportTicketRef)
            .filter(SupportTicketRef.ticket_id.in_(ticket_ids))
            .all()
        }
    return {
        "items": [_ticket_payload(db, ticket, refs.get(ticket.id)) for ticket in tickets],
        "total": total,
    }


@router.get("/tickets/{ticket_id}")
def get_ticket(
    ticket_id: int,
    customer: CustomerIdentity = Depends(get_customer),
    db: Session = Depends(get_db),
):
    user = _find_user(db, customer.subject)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    ticket = _owned_ticket(db, ticket_id, user)
    payload = _ticket_payload(db, ticket)
    payload["description"] = ticket.description
    comments = (
        db.query(Comment)
        .filter(Comment.ticket_id == ticket.id)
        .order_by(Comment.created_at.asc(), Comment.id.asc())
        .all()
    )
    payload["comments"] = []
    for comment in comments:
        if comment.is_internal:
            continue
        author = comment.user
        payload["comments"].append(
            {
                "author": (author.name if author is not None else "") or "",
                "staff": bool(author is not None and author.role != "user"),
                "body": comment.content,
                "created_at": _utc_z(comment.created_at),
            }
        )
    return payload


@router.post("/tickets/{ticket_id}/transition")
def transition_ticket(
    ticket_id: int,
    data: TransitionIn,
    customer: CustomerIdentity = Depends(get_customer),
    db: Session = Depends(get_db),
):
    if data.transition not in TRANSITION_TARGETS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid transition")

    user = _find_user(db, customer.subject)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    ticket = _owned_ticket(db, ticket_id, user, for_update=True)
    if ticket.status != data.expected_status:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": "status_changed", "status": ticket.status},
        )

    target = TRANSITION_TARGETS[data.transition]
    if ticket.status == target:
        return _ticket_payload(db, ticket)

    allowed = False
    if data.transition == "resolve" and ticket.status in RESOLVE_FROM:
        allowed = True
    elif data.transition == "close" and ticket.status == "resolved":
        allowed = True
    elif data.transition == "reopen" and ticket.status == "resolved":
        allowed = True

    if not allowed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Transition not allowed")

    now = datetime.now(timezone.utc)
    if data.transition == "resolve":
        ticket.status = "resolved"
        ticket.resolved_at = now
    elif data.transition == "close":
        ticket.status = "closed"
        ticket.closed_at = now
    else:
        ticket.status = "in_progress"
        ticket.resolved_at = None

    note = (data.note or "").strip()
    if note:
        db.add(
            Comment(
                ticket_id=ticket.id,
                user_id=user.id,
                content=note,
                is_internal=True,
            )
        )

    db.commit()
    db.refresh(ticket)
    return _ticket_payload(db, ticket)


@router.post("/tickets/{ticket_id}/comments")
def create_comment(
    ticket_id: int,
    data: CommentCreateIn,
    customer: CustomerIdentity = Depends(get_customer),
    db: Session = Depends(get_db),
):
    user = _find_user(db, customer.subject)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")

    existing_ref = (
        db.query(SupportCommentRef)
        .filter(SupportCommentRef.request_id == data.request_id)
        .first()
    )
    if existing_ref is not None:
        return _existing_comment_response(db, existing_ref, user, ticket_id)

    ticket = _owned_ticket(db, ticket_id, user)
    content = data.body
    if data.internal:
        content = f"{INTERNAL_PREFIX}{data.body}"

    try:
        comment = Comment(
            ticket_id=ticket.id,
            user_id=user.id,
            content=content,
            is_internal=data.internal,
        )
        db.add(comment)
        db.flush()
        db.add(
            SupportCommentRef(
                source=SUPPORT_SOURCE,
                request_id=data.request_id,
                comment_id=comment.id,
            )
        )
        db.commit()
        db.refresh(comment)
    except IntegrityError:
        db.rollback()
        raced_ref = (
            db.query(SupportCommentRef)
            .filter(SupportCommentRef.request_id == data.request_id)
            .first()
        )
        if raced_ref is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not store comment",
            )
        return _existing_comment_response(db, raced_ref, user, ticket_id)

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content=_comment_payload(comment),
    )


def _comment_payload(comment: Comment) -> dict:
    return {
        "id": comment.id,
        "body": comment.content,
        "internal": bool(comment.is_internal),
        "created_at": _utc_z(comment.created_at),
    }


def _existing_comment_response(db: Session, ref: SupportCommentRef, user: User, ticket_id: int):
    comment = db.query(Comment).filter(Comment.id == ref.comment_id).first()
    if comment is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="request_id_conflict")
    ticket = db.query(Ticket).filter(Ticket.id == comment.ticket_id).first()
    if ticket is None or ticket.creator_id != user.id or comment.ticket_id != ticket_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="request_id_conflict")
    return JSONResponse(status_code=status.HTTP_200_OK, content=_comment_payload(comment))
