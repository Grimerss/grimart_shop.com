"""SQLite storage for user conversation state, orders, and launch waitlist."""

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class ShopStorage:
    """Persists bot dialog drafts, customer orders, and waitlist signups."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        if str(db_path) != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS user_sessions (
                    chat_id INTEGER PRIMARY KEY,
                    username TEXT NOT NULL DEFAULT '',
                    full_name TEXT NOT NULL DEFAULT '',
                    state TEXT NOT NULL DEFAULT 'idle',
                    draft_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL,
                    username TEXT NOT NULL DEFAULT '',
                    customer_name TEXT NOT NULL DEFAULT '',
                    garment_id TEXT NOT NULL,
                    garment_name TEXT NOT NULL,
                    size_id TEXT NOT NULL,
                    size_name TEXT NOT NULL,
                    color TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    total_price INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    design_note TEXT NOT NULL DEFAULT '',
                    photo_file_id TEXT NOT NULL DEFAULT '',
                    contact_info TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'new',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS waitlist (
                    chat_id INTEGER PRIMARY KEY,
                    username TEXT NOT NULL DEFAULT '',
                    full_name TEXT NOT NULL DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )

    def upsert_session(
        self,
        chat_id: int,
        username: str,
        full_name: str,
        state: Optional[str] = None,
        draft: Optional[Dict[str, Any]] = None,
    ) -> None:
        row = self.conn.execute(
            "SELECT state, draft_json FROM user_sessions WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        next_state = state if state is not None else (row["state"] if row else "idle")
        next_draft = (
            json.dumps(draft, ensure_ascii=False)
            if draft is not None
            else (row["draft_json"] if row else "{}")
        )
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO user_sessions (chat_id, username, full_name, state, draft_json, updated_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(chat_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name,
                    state = excluded.state,
                    draft_json = excluded.draft_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (chat_id, username, full_name, next_state, next_draft),
            )

    def get_session(self, chat_id: int) -> Tuple[str, Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT state, draft_json FROM user_sessions WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        if not row:
            return "idle", {}
        try:
            draft = json.loads(row["draft_json"])
        except json.JSONDecodeError:
            draft = {}
        return row["state"], draft

    def create_order(self, order_data: Dict[str, Any]) -> int:
        with self.conn:
            cur = self.conn.execute(
                """
                INSERT INTO orders (
                    chat_id, username, customer_name, garment_id, garment_name,
                    size_id, size_name, color, qty, total_price, currency,
                    design_note, photo_file_id, contact_info, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new')
                """,
                (
                    order_data["chat_id"],
                    order_data["username"],
                    order_data["customer_name"],
                    order_data["garment_id"],
                    order_data["garment_name"],
                    order_data["size_id"],
                    order_data["size_name"],
                    order_data["color"],
                    order_data["qty"],
                    order_data["total_price"],
                    order_data["currency"],
                    order_data.get("design_note", ""),
                    order_data.get("photo_file_id", ""),
                    order_data.get("contact_info", ""),
                ),
            )
            return int(cur.lastrowid)

    def get_order(self, order_id: int) -> Optional[Dict[str, Any]]:
        row = self.conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(row) if row else None

    def get_user_orders(self, chat_id: int, limit: int = 5) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM orders WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def update_order_status(self, order_id: int, status: str) -> Optional[Dict[str, Any]]:
        with self.conn:
            self.conn.execute(
                "UPDATE orders SET status = ? WHERE id = ?",
                (status, order_id),
            )
        return self.get_order(order_id)

    def add_to_waitlist(self, chat_id: int, username: str, full_name: str) -> bool:
        """Add user to launch waitlist. Returns True if newly added."""
        existing = self.conn.execute(
            "SELECT chat_id FROM waitlist WHERE chat_id = ?",
            (chat_id,),
        ).fetchone()
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO waitlist (chat_id, username, full_name)
                VALUES (?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    username = excluded.username,
                    full_name = excluded.full_name
                """,
                (chat_id, username, full_name),
            )
        return existing is None

    def get_stats(self) -> Dict[str, Any]:
        counts = {
            row["status"]: row["cnt"]
            for row in self.conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM orders GROUP BY status"
            ).fetchall()
        }
        waitlist_cnt = self.conn.execute("SELECT COUNT(*) FROM waitlist").fetchone()[0]
        recent = [
            dict(r)
            for r in self.conn.execute(
                "SELECT id, garment_name, qty, total_price, currency, status, username FROM orders ORDER BY id DESC LIMIT 5"
            ).fetchall()
        ]
        return {
            "orders_by_status": counts,
            "total_orders": sum(counts.values()),
            "waitlist_count": waitlist_cnt,
            "recent_orders": recent,
        }

    def close(self) -> None:
        self.conn.close()
