"""Questions the uploaded documents did not answer, and the service staff say each is about.

No word list covers every way people ask. A question that gets no answer is kept here; someone who knows the
organization picks the right service once, and from then on the same question finds it, and the LLM sees it as an
example when it picks the service for a similar one. Everything is kept per tenant."""

import os
import re
import sqlite3
import time
from contextlib import closing
from typing import Any, Dict, List, Optional

from cdm.language import fold_text
from cdm.paths import data_path

MAX_MISSED = 500  # per tenant; the oldest go first
MAX_QUESTION = 500
_PRIVATE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\+?\d(?:[\s-]?\d){5,}")  # an email address, a phone, account or ID number


def without_numbers(question: str) -> str:
    """The question as it is kept: no email address and no long number. Names are not recognized."""
    return _PRIVATE.sub("***", " ".join(question.split()))[:MAX_QUESTION]


class QuestionStore:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or data_path("cognitive_memory.db")
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS missed_questions (
                tenant_id TEXT NOT NULL, folded TEXT NOT NULL, question TEXT NOT NULL, times INTEGER NOT NULL,
                last_asked REAL NOT NULL, PRIMARY KEY (tenant_id, folded))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS question_corrections (
                tenant_id TEXT NOT NULL, folded TEXT NOT NULL, question TEXT NOT NULL, doc_id TEXT NOT NULL,
                service TEXT NOT NULL, corrected_by TEXT NOT NULL, corrected_at REAL NOT NULL,
                PRIMARY KEY (tenant_id, folded))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS service_facts (
                tenant_id TEXT NOT NULL, doc_id TEXT NOT NULL, service TEXT NOT NULL, fee TEXT NOT NULL,
                duration TEXT NOT NULL, documents TEXT NOT NULL, text_hash TEXT NOT NULL, checked_by TEXT NOT NULL,
                checked_at REAL NOT NULL, PRIMARY KEY (tenant_id, doc_id, service))""")
            if "reason" not in [c["name"] for c in conn.execute("PRAGMA table_info(missed_questions)")]:
                conn.execute("ALTER TABLE missed_questions ADD COLUMN reason TEXT NOT NULL DEFAULT 'not_found'")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def record_missed(self, tenant_id: str, question: str, reason: str = "not_found") -> None:
        """reason: not_found, none_fit (the person said no service shown was meant) or not_checked (the service was
        confirmed, but staff have not checked its fee)."""
        kept = without_numbers(question)
        with closing(self._connect()) as conn, conn:
            conn.execute("""INSERT INTO missed_questions (tenant_id, folded, question, times, last_asked, reason)
                VALUES (?, ?, ?, 1, ?, ?) ON CONFLICT (tenant_id, folded) DO UPDATE SET
                times = times + 1, last_asked = excluded.last_asked, reason = excluded.reason""",
                         (tenant_id, fold_text(kept), kept, time.time(), reason))
            conn.execute("""DELETE FROM missed_questions WHERE tenant_id = ? AND folded NOT IN (
                SELECT folded FROM missed_questions WHERE tenant_id = ? ORDER BY last_asked DESC LIMIT ?)""",
                         (tenant_id, tenant_id, MAX_MISSED))

    def missed(self, tenant_id: str) -> List[Dict[str, Any]]:
        """The most asked first."""
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT question, times, last_asked, reason FROM missed_questions WHERE tenant_id = ? "
                "ORDER BY times DESC, last_asked DESC", (tenant_id,))]

    def correct(self, tenant_id: str, question: str, doc_id: str, service: str, by: str) -> Dict[str, Any]:
        kept = without_numbers(question)
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO question_corrections VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (tenant_id, fold_text(kept), kept, doc_id, service, by, time.time()))
            conn.execute("DELETE FROM missed_questions WHERE tenant_id = ? AND folded = ?", (tenant_id, fold_text(kept)))
        return {"question": kept, "doc_id": doc_id, "service": service}

    def corrections(self, tenant_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """The newest first; of every tenant without `tenant_id`, for rebuilding the search index."""
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute(
                "SELECT tenant_id, question, doc_id, service, corrected_by, corrected_at FROM question_corrections "
                "WHERE ? IS NULL OR tenant_id = ? ORDER BY corrected_at DESC", (tenant_id, tenant_id))]

    def save_fact(self, tenant_id: str, doc_id: str, service: str, values: Dict[str, str], text_hash: str, by: str) -> Dict[str, Any]:
        row = (tenant_id, doc_id, service, values["fee"], values["duration"], values["documents"], text_hash, by, time.time())
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO service_facts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", row)
        return {"doc_id": doc_id, "service": service, **values, "checked_at": row[-1]}

    def facts(self, tenant_id: str) -> List[Dict[str, Any]]:
        with closing(self._connect()) as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM service_facts WHERE tenant_id = ?", (tenant_id,))]

    def fact(self, tenant_id: str, doc_id: str, service: str) -> Optional[Dict[str, Any]]:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM service_facts WHERE tenant_id = ? AND doc_id = ? AND service = ?",
                               (tenant_id, doc_id, service)).fetchone()
        return dict(row) if row else None

    def remove_fact(self, tenant_id: str, doc_id: str, service: str) -> bool:
        with closing(self._connect()) as conn, conn:
            return conn.execute("DELETE FROM service_facts WHERE tenant_id = ? AND doc_id = ? AND service = ?",
                                (tenant_id, doc_id, service)).rowcount > 0

    def forget(self, tenant_id: str, question: str) -> bool:
        """Removes the question from both lists."""
        key = (tenant_id, fold_text(without_numbers(question)))
        with closing(self._connect()) as conn, conn:
            return sum(conn.execute(f"DELETE FROM {table} WHERE tenant_id = ? AND folded = ?", key).rowcount
                       for table in ("missed_questions", "question_corrections")) > 0
