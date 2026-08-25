"""SQLite-backed long-term business memory."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import os
import tempfile
import httpx

DB_PATH = Path(os.environ["TRIPFLOW_MEMORY_DB"]) if os.getenv("TRIPFLOW_MEMORY_DB") else (
    Path(tempfile.gettempdir()) / "tripflow_memory.sqlite"
    if os.getenv("VERCEL") else Path(__file__).resolve().parent / "tripflow_memory.sqlite"
)


class MemoryStore:
    def __init__(self, path: Path | str = DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS business_memory (
                id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, category TEXT NOT NULL,
                entity_id TEXT, outcome TEXT NOT NULL, payload TEXT NOT NULL)""")

    def _connect(self):
        return sqlite3.connect(self.path)

    @staticmethod
    def _supabase():
        url = os.getenv("SUPABASE_URL", "").rstrip("/")
        key = os.getenv("SUPABASE_SECRET_KEY", "") or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        return (url, key) if url and key else None

    @staticmethod
    def _headers(key: str, **extra: str) -> dict[str, str]:
        headers = {"apikey": key, **extra}
        if not key.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def remember(self, category: str, outcome: str, entity_id: str | None = None, payload: dict | None = None) -> int:
        remote = self._supabase()
        if remote:
            url, key = remote
            try:
                response = httpx.post(
                    f"{url}/rest/v1/business_memory",
                    headers=self._headers(key, Prefer="return=representation"),
                    json={"category": category, "entity_id": entity_id, "outcome": outcome, "payload": payload or {}},
                    timeout=15,
                )
                response.raise_for_status()
                return int(response.json()[0]["id"])
            except Exception:
                pass
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO business_memory(created_at, category, entity_id, outcome, payload) VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), category, entity_id, outcome, json.dumps(payload or {})),
            )
            return int(cursor.lastrowid)

    def recent(self, category: str | None = None, limit: int = 20) -> list[dict]:
        remote = self._supabase()
        if remote:
            url, key = remote
            try:
                params = {"select": "id,created_at,category,entity_id,outcome,payload", "order": "id.desc", "limit": str(limit)}
                if category:
                    params["category"] = f"eq.{category}"
                response = httpx.get(
                    f"{url}/rest/v1/business_memory",
                    headers=self._headers(key), params=params, timeout=15,
                )
                response.raise_for_status()
                return response.json()
            except Exception:
                pass
        query = "SELECT id, created_at, category, entity_id, outcome, payload FROM business_memory"
        params: list = []
        if category:
            query += " WHERE category = ?"
            params.append(category)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [{"id": r[0], "created_at": r[1], "category": r[2], "entity_id": r[3],
                 "outcome": r[4], "payload": json.loads(r[5])} for r in rows]

    def delete_trip(self, entity_id: str | None = None, record_id: int | None = None) -> int:
        """Delete one displayed trip and any saved/draft copies of the same workflow."""
        if not entity_id and record_id is None:
            raise ValueError("A trip identifier is required.")
        remote = self._supabase()
        if remote:
            url, key = remote
            params = {"category": "in.(saved_trip,draft_trip)"}
            params["entity_id" if entity_id else "id"] = f"eq.{entity_id or record_id}"
            response = httpx.delete(
                f"{url}/rest/v1/business_memory",
                headers=self._headers(key, Prefer="return=representation"),
                params=params,
                timeout=15,
            )
            response.raise_for_status()
            return len(response.json())
        with self._connect() as conn:
            if entity_id:
                cursor = conn.execute(
                    "DELETE FROM business_memory WHERE entity_id = ? AND category IN ('saved_trip', 'draft_trip')",
                    (entity_id,),
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM business_memory WHERE id = ? AND category IN ('saved_trip', 'draft_trip')",
                    (record_id,),
                )
            return max(cursor.rowcount, 0)
