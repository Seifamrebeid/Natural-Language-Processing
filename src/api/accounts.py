"""Applicant accounts and saved chat history (decision D18, proposed).

Kept to the minimum the feature needs (PROJECT_INSTRUCTIONS.md, applicant
privacy): a username and a password hash per account, no email or name. The
saved history holds what the applicant typed and the applicant's view of each
reply (never a reviewer's draft), and the applicant can delete it.

- Passwords: scrypt with a random salt (Python standard library), compared in
  constant time. Never stored or logged in plain text.
- Sessions: a random token in an HttpOnly cookie. Only its SHA-256 hash is
  stored, so a copied database file does not let anyone sign in.
- Repeated wrong passwords: 5 failures lock that username for a minute.
- Storage: one SQLite file (ACCOUNTS_DB_PATH), git-ignored.
"""

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

USERNAME = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
MIN_PASSWORD, MAX_PASSWORD = 8, 128
MAX_FAILURES, LOCK_SECONDS = 5, 60
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    thread_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    text TEXT,
    reply_to TEXT,
    result_json TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_user ON messages (user_id, id);
CREATE INDEX IF NOT EXISTS messages_by_thread ON messages (thread_id, id);
"""


class AccountError(ValueError):
    """A refused account action, with the HTTP status the API should return."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    except ValueError:
        return False
    return hmac.compare_digest(actual.hex(), digest)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


class AccountStore:
    def __init__(self, path: Path, session_days: int = 7):
        self.path = Path(path)
        self.session_days = session_days
        self._failures: dict[str, tuple[int, float]] = {}  # username -> (count, locked until)
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.executescript(_SCHEMA)
        # Any password check costs the same time, even for an unknown username.
        self._dummy_hash = hash_password(secrets.token_hex(8))

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    # --- Accounts and sessions ---------------------------------------------------

    def register(self, username: str, password: str) -> int:
        username = username.strip()
        if not USERNAME.match(username):
            raise AccountError("Usernames are 3 to 32 letters, digits, '.', '_' or '-'.")
        if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            raise AccountError(f"Passwords are {MIN_PASSWORD} to {MAX_PASSWORD} characters.")
        try:
            with closing(self._connect()) as db, db:
                cursor = db.execute(
                    "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                    (username, hash_password(password), _now().isoformat()),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as error:
            raise AccountError("That username is taken.", 409) from error

    def authenticate(self, username: str, password: str) -> tuple[int, str]:
        """(id, username as registered) for a correct password; raises AccountError otherwise."""
        name = username.strip().lower()
        with self._lock:
            count, until = self._failures.get(name, (0, 0.0))
        if until > time.monotonic():
            raise AccountError("Too many wrong passwords. Try again in a minute.", 429)

        with closing(self._connect()) as db:
            row = db.execute("SELECT id, username, password_hash FROM users WHERE username = ?", (name,)).fetchone()
        valid = verify_password(password, row["password_hash"] if row else self._dummy_hash) and row is not None
        with self._lock:
            if valid:
                self._failures.pop(name, None)
            else:
                count += 1
                self._failures[name] = (count, time.monotonic() + LOCK_SECONDS if count >= MAX_FAILURES else 0.0)
        if not valid:
            raise AccountError("Wrong username or password.", 401)
        return int(row["id"]), row["username"]

    def create_session(self, user_id: int) -> str:
        token = secrets.token_urlsafe(32)
        expires = _now() + timedelta(days=self.session_days)
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM sessions WHERE expires_at < ?", (_now().isoformat(),))
            db.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
                (_token_hash(token), user_id, expires.isoformat()),
            )
        return token

    def user_for_token(self, token: str | None) -> tuple[int, str] | None:
        if not token:
            return None
        with closing(self._connect()) as db:
            row = db.execute(
                "SELECT users.id, users.username FROM sessions JOIN users ON users.id = sessions.user_id "
                "WHERE sessions.token_hash = ? AND sessions.expires_at > ?",
                (_token_hash(token), _now().isoformat()),
            ).fetchone()
        return (int(row["id"]), row["username"]) if row else None

    def delete_session(self, token: str | None) -> None:
        if token:
            with closing(self._connect()) as db, db:
                db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))

    # --- Saved history ---------------------------------------------------------------

    def add_message(
        self,
        user_id: int,
        thread_id: str,
        role: str,
        text: str | None = None,
        reply_to: str | None = None,
        result: dict | None = None,
    ) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO messages (user_id, thread_id, role, text, reply_to, result_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, thread_id, role, text, reply_to, json.dumps(result) if result else None, _now().isoformat()),
            )

    def update_result(self, thread_id: str, result: dict) -> None:
        """Replace the newest saved reply of a thread, e.g. after a staff decision."""
        with closing(self._connect()) as db, db:
            db.execute(
                "UPDATE messages SET result_json = ? WHERE id = (SELECT id FROM messages "
                "WHERE thread_id = ? AND role = 'assistant' ORDER BY id DESC LIMIT 1)",
                (json.dumps(result), thread_id),
            )

    def history(self, user_id: int) -> list[dict]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT id, thread_id, role, text, reply_to, result_json, created_at FROM messages "
                "WHERE user_id = ? ORDER BY id",
                (user_id,),
            ).fetchall()
        return [
            {
                "id": row["id"], "thread_id": row["thread_id"], "role": row["role"], "text": row["text"],
                "reply_to": row["reply_to"], "created_at": row["created_at"],
                "result": json.loads(row["result_json"]) if row["result_json"] else None,
            }
            for row in rows
        ]

    def delete_history(self, user_id: int) -> int:
        with closing(self._connect()) as db, db:
            return db.execute("DELETE FROM messages WHERE user_id = ?", (user_id,)).rowcount
