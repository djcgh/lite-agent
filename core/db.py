"""SQLite 本地持久化 - 零依赖，数据存在项目目录下的 data.db"""
import os
import sqlite3
import logging
from datetime import datetime

logger = logging.getLogger("db")

DB_PATH = os.environ.get("LITE_AGENT_DB_PATH",
         os.path.join(os.path.dirname(os.path.dirname(__file__)), "data.db"))


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = _get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id TEXT PRIMARY KEY,
            title TEXT DEFAULT '新对话',
            created_at TEXT DEFAULT (datetime('now','localtime')),
            updated_at TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT,
            created_at TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE INDEX IF NOT EXISTS idx_session ON chat_messages(session_id);
    """)
    conn.close()
    logger.info(f"数据库初始化完成: {DB_PATH}")


def create_session(session_id, title="新对话"):
    conn = _get_conn()
    conn.execute("INSERT INTO chat_sessions (id, title) VALUES (?, ?)", (session_id, title))
    conn.commit()
    conn.close()
    return {"id": session_id, "title": title}


def list_sessions():
    conn = _get_conn()
    rows = conn.execute("SELECT id, title, created_at, updated_at FROM chat_sessions ORDER BY updated_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_session(session_id):
    conn = _get_conn()
    conn.execute("DELETE FROM chat_messages WHERE session_id=?", (session_id,))
    conn.execute("DELETE FROM chat_sessions WHERE id=?", (session_id,))
    conn.commit()
    conn.close()


def update_session_title(session_id, title):
    conn = _get_conn()
    conn.execute("UPDATE chat_sessions SET title=? WHERE id=?", (title, session_id))
    conn.commit()
    conn.close()


def save_message(session_id, role, content):
    conn = _get_conn()
    conn.execute("INSERT INTO chat_messages (session_id, role, content) VALUES (?, ?, ?)",
                 (session_id, role, content))
    conn.execute("UPDATE chat_sessions SET updated_at=datetime('now','localtime') WHERE id=?",
                 (session_id,))
    conn.commit()
    conn.close()


def get_messages(session_id):
    conn = _get_conn()
    rows = conn.execute("SELECT role, content FROM chat_messages WHERE session_id=? ORDER BY id ASC",
                        (session_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]
