"""FastAPI application entrypoint and REST API endpoints."""

import base64
import binascii
import io
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from app import config
from app.database import db_session, init_db
from app.dependencies import get_current_user, require_admin
from app.schemas import (
    CreateAnnouncementRequest,
    CreateComplaintRequest,
    LoginRequest,
    RegisterRequest,
    UpdateComplaintStatusRequest,
)
from app.security import create_access_token, hash_password, verify_password

ALLOWED_IMAGE_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}

_REQUEST_SELECT_SQL = """
    SELECT
        r.id, r.student_id, r.category, r.title, r.location,
        r.description, r.image_url, r.status, r.admin_remark,
        r.created_at, r.updated_at,
        u.name AS student_name, u.email AS student_email, u.department AS student_department
    FROM requests r
    JOIN users u ON u.id = r.student_id
"""


def _fetch_request_by_id(conn: Any, request_id: int) -> dict[str, Any] | None:
    """Fetch a single joined request row as a dictionary."""
    row = conn.execute(f"{_REQUEST_SELECT_SQL} WHERE r.id = ?", (request_id,)).fetchone()
    return dict(row) if row else None


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure SQLite tables and sample data exist before handling requests."""
    init_db(seed=True)
    yield


app = FastAPI(
    title="Smart Campus Management System",
    description="Centralized campus complaint tracking, student requests, and announcements.",
    version="1.0.0",
    lifespan=lifespan,
)


def _save_uploaded_image(image_data: str) -> str:
    """Validate a base64 image payload with Pillow and save it safely to UPLOAD_DIR."""
    if not image_data.startswith("data:image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image must be provided as a valid PNG, JPEG, or WebP data URL.",
        )

    try:
        _, encoded = image_data.split(",", 1)
        raw_bytes = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed image upload payload.",
        ) from exc

    if len(raw_bytes) > config.MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image exceeds the 5 MB maximum upload size.",
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img:
            fmt = (img.format or "").upper()
            ext = ALLOWED_IMAGE_FORMATS.get(fmt)
            if not ext:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only PNG, JPEG, and WebP images are supported.",
                )
            config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            filename = f"{uuid.uuid4().hex}{ext}"
            target_path = config.UPLOAD_DIR / filename
            img.save(target_path, format=fmt)
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is not a valid image.",
        ) from exc

    return f"/uploads/{filename}"


@app.get("/api/health")
def health_check() -> dict[str, str]:
    """Basic health endpoint verifying API and database connectivity."""
    with db_session() as conn:
        conn.execute("SELECT 1").fetchone()
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register_student(payload: RegisterRequest) -> dict[str, Any]:
    """Register a new student account and return an active session token."""
    password_hash = hash_password(payload.password)

    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?", (payload.email,)
        ).fetchone()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role, department)
            VALUES (?, ?, ?, 'student', ?)
            """,
            (payload.name, payload.email, password_hash, payload.department),
        )
        user_id = cursor.lastrowid
        user_row = conn.execute(
            "SELECT id, name, email, role, department FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    user = dict(user_row)
    token = create_access_token(
        user_id=user["id"],
        role=user["role"],
        name=user["name"],
        email=user["email"],
    )
    return {"token": token, "user": user}


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict[str, Any]:
    """Authenticate a student or administrator and return a bearer token."""
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT id, name, email, password_hash, role, department
            FROM users WHERE email = ?
            """,
            (payload.email,),
        ).fetchone()

    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user = {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "department": row["department"],
    }
    token = create_access_token(
        user_id=user["id"],
        role=user["role"],
        name=user["name"],
        email=user["email"],
    )
    return {"token": token, "user": user}


@app.get("/api/auth/me")
def get_me(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Return the authenticated user's profile."""
    return {"user": user}


@app.get("/api/requests")
def list_requests(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """List requests scoped by role (all for admin, own requests for student)."""
    clauses = []
    params: list[Any] = []

    if user["role"] != "admin":
        clauses.append("r.student_id = ?")
        params.append(user["id"])

    if status_filter and status_filter != "All":
        if status_filter not in config.VALID_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid status filter.",
            )
        clauses.append("r.status = ?")
        params.append(status_filter)

    if category and category != "All":
        if category not in config.VALID_CATEGORIES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid category filter.",
            )
        clauses.append("r.category = ?")
        params.append(category)

    if search and search.strip():
        term = f"%{search.strip()}%"
        clauses.append("(r.title LIKE ? OR r.description LIKE ? OR r.location LIKE ?)")
        params.extend([term, term, term])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    query = f"""
        {_REQUEST_SELECT_SQL}
        {where_sql}
        ORDER BY r.updated_at DESC, r.id DESC
    """

    summary_where = "WHERE student_id = ?" if user["role"] != "admin" else ""
    summary_params = [user["id"]] if user["role"] != "admin" else []

    with db_session() as conn:
        rows = [dict(row) for row in conn.execute(query, params).fetchall()]
        counts_rows = conn.execute(
            f"SELECT status, COUNT(*) AS cnt FROM requests {summary_where} GROUP BY status",
            summary_params,
        ).fetchall()

    summary = {"Total": 0, "Pending": 0, "In Progress": 0, "Resolved": 0}
    for row in counts_rows:
        summary[row["status"]] = row["cnt"]
        summary["Total"] += row["cnt"]

    return {"requests": rows, "summary": summary}


@app.post("/api/requests", status_code=status.HTTP_201_CREATED)
def create_request(
    payload: CreateComplaintRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Create a new campus complaint or service request."""
    image_url = _save_uploaded_image(payload.image_data) if payload.image_data else None

    with db_session() as conn:
        cursor = conn.execute(
            """
            INSERT INTO requests (
                student_id, category, title, location, description, image_url, status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Pending')
            """,
            (
                user["id"],
                payload.category,
                payload.title,
                payload.location,
                payload.description,
                image_url,
            ),
        )
        new_id = cursor.lastrowid
        created = _fetch_request_by_id(conn, new_id)

    return {"request": created}


@app.patch("/api/requests/{request_id}")
def update_request_status(
    request_id: int,
    payload: UpdateComplaintStatusRequest,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """Allow administrators to update a request's status and add a remark."""
    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM requests WHERE id = ?", (request_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Request not found.",
            )

        conn.execute(
            """
            UPDATE requests
            SET status = ?, admin_remark = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (payload.status, payload.admin_remark, request_id),
        )
        updated = _fetch_request_by_id(conn, request_id)

    return {"request": updated}


@app.delete("/api/requests/{request_id}", status_code=status.HTTP_200_OK)
def delete_request(
    request_id: int,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    """Allow a student to withdraw their own Pending request, or an admin to remove any."""
    with db_session() as conn:
        existing = conn.execute(
            "SELECT id, student_id, status, image_url FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Request not found.",
            )

        if user["role"] != "admin":
            if existing["student_id"] != user["id"]:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You can only withdraw your own requests.",
                )
            if existing["status"] != "Pending":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Only Pending requests can be withdrawn.",
                )

        conn.execute("DELETE FROM requests WHERE id = ?", (request_id,))

    if existing["image_url"]:
        filename = Path(existing["image_url"]).name
        file_path = config.UPLOAD_DIR / filename
        if file_path.is_file():
            file_path.unlink(missing_ok=True)

    return {"message": "Request deleted."}


@app.get("/api/announcements")
def list_announcements(
    _: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """List campus announcements and events sorted newest first."""
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT
                a.id, a.title, a.kind, a.content, a.event_date, a.created_at,
                u.name AS author_name
            FROM announcements a
            JOIN users u ON u.id = a.created_by
            ORDER BY a.id DESC
            """
        ).fetchall()
    return {"announcements": [dict(row) for row in rows]}


@app.post("/api/announcements", status_code=status.HTTP_201_CREATED)
def create_announcement(
    payload: CreateAnnouncementRequest,
    admin_user: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """Publish a campus announcement or event (admin only)."""
    with db_session() as conn:
        cursor = conn.execute(
            """
            INSERT INTO announcements (title, kind, content, event_date, created_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                payload.title,
                payload.kind,
                payload.content,
                payload.event_date,
                admin_user["id"],
            ),
        )
        new_id = cursor.lastrowid
        created = conn.execute(
            """
            SELECT
                a.id, a.title, a.kind, a.content, a.event_date, a.created_at,
                u.name AS author_name
            FROM announcements a
            JOIN users u ON u.id = a.created_by
            WHERE a.id = ?
            """,
            (new_id,),
        ).fetchone()

    return {"announcement": dict(created)}


@app.delete("/api/announcements/{announcement_id}")
def delete_announcement(
    announcement_id: int,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, str]:
    """Delete an announcement (admin only)."""
    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM announcements WHERE id = ?", (announcement_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Announcement not found.",
            )
        conn.execute("DELETE FROM announcements WHERE id = ?", (announcement_id,))
    return {"message": "Announcement removed."}


@app.get("/uploads/{filename}")
def serve_upload(filename: str) -> FileResponse:
    """Serve uploaded complaint images safely without directory traversal."""
    safe_name = Path(filename).name
    target = (config.UPLOAD_DIR / safe_name).resolve()
    if not target.is_file() or target.parent != config.UPLOAD_DIR.resolve():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found.")
    return FileResponse(target)


app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")


@app.get("/")
def serve_spa() -> FileResponse:
    """Serve the Smart Campus frontend single-page application."""
    return FileResponse(config.STATIC_DIR / "index.html")
