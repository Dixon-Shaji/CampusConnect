"""SQLite connection management, schema creation, and synthetic seed data."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app import config
from app.security import hash_password


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with row dicts and foreign keys."""
    target = db_path or config.DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success, rolls back on error, and closes."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    """Create database tables if absent and optionally populate sample records."""
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('student', 'admin')),
                department TEXT NOT NULL DEFAULT 'General',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                location TEXT NOT NULL,
                description TEXT NOT NULL,
                image_url TEXT,
                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (status IN ('Pending', 'In Progress', 'Resolved')),
                admin_remark TEXT DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'Announcement'
                    CHECK (kind IN ('Announcement', 'Event')),
                content TEXT NOT NULL,
                event_date TEXT,
                created_by INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE CASCADE
            );
            """
        )

        if seed:
            _seed_sample_data(conn)


def _seed_sample_data(conn: sqlite3.Connection) -> None:
    """Populate synthetic demo data only when the users table is empty."""
    existing = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()["cnt"]
    if existing > 0:
        return

    admin_hash = hash_password("Admin@123")
    student_hash = hash_password("Student@123")

    cursor = conn.cursor()
    cursor.execute(
        """
        INSERT INTO users (name, email, password_hash, role, department)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("Campus Admin", "admin@campus.edu", admin_hash, "admin", "Campus Operations"),
    )
    admin_id = cursor.lastrowid

    cursor.execute(
        """
        INSERT INTO users (name, email, password_hash, role, department)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("Aarav Sharma", "student@campus.edu", student_hash, "student", "Computer Science"),
    )
    student1_id = cursor.lastrowid

    cursor.execute(
        """
        INSERT INTO users (name, email, password_hash, role, department)
        VALUES (?, ?, ?, ?, ?)
        """,
        ("Priya Nair", "priya@campus.edu", student_hash, "student", "Electronics"),
    )
    student2_id = cursor.lastrowid

    sample_requests = [
        (
            student1_id,
            "Maintenance",
            "Projector flickering in Lecture Hall B-204",
            "Academic Block B, Room 204",
            "The ceiling projector loses HDMI signal every 10 minutes during afternoon classes.",
            None,
            "In Progress",
            "Technician assigned; replacement HDMI splitter ordered.",
        ),
        (
            student1_id,
            "Lost & Found",
            "Blue steel water bottle left near Central Library",
            "Central Library, 2nd Floor Reading Wing",
            "Insulated 750ml matte blue bottle with a silver cap left on Table 12 around 4 PM.",
            None,
            "Pending",
            "",
        ),
        (
            student2_id,
            "IT & Wi-Fi",
            "Weak Wi-Fi signal in Hostel Block C",
            "Hostel Block C, 3rd Floor Corridor",
            "Students on the east wing cannot stay connected to the campus Wi-Fi network.",
            None,
            "Resolved",
            "Access point firmware updated and channel rebalanced.",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO requests (
            student_id, category, title, location, description,
            image_url, status, admin_remark
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_requests,
    )

    sample_announcements = [
        (
            "Annual Tech & Innovation Expo 2026",
            "Event",
            "Project showcase and prototype demos in the Main Auditorium from 10:00 AM to 4:00 PM. All B.Tech branches are invited.",
            "2026-12-20",
            admin_id,
        ),
        (
            "Scheduled Electrical Maintenance - Block A",
            "Announcement",
            "Brief power backup switchover testing will take place on Sunday between 7:00 AM and 8:30 AM.",
            "2026-12-18",
            admin_id,
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO announcements (title, kind, content, event_date, created_by)
        VALUES (?, ?, ?, ?, ?)
        """,
        sample_announcements,
    )
