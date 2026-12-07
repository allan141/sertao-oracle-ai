from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from .ai_models import Explanation, ExplanationPage, Language
from .domain import Problem, utc_now

if TYPE_CHECKING:
    from .storage import Store


SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS explanations (
    id INTEGER PRIMARY KEY,
    decision_id INTEGER NOT NULL REFERENCES decisions,
    language TEXT NOT NULL CHECK (language IN ('pt-BR', 'en')),
    prompt_version TEXT NOT NULL,
    cache_key TEXT NOT NULL,
    generation_source TEXT NOT NULL CHECK (generation_source IN ('gemini', 'deterministic_fallback')),
    generated_at TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS explanations_by_decision ON explanations (decision_id, id DESC);
CREATE INDEX IF NOT EXISTS explanations_by_context ON explanations (cache_key, id DESC);
CREATE TABLE IF NOT EXISTS explanation_attempts (
    correlation_id TEXT PRIMARY KEY,
    decision_id INTEGER NOT NULL REFERENCES decisions,
    language TEXT NOT NULL CHECK (language IN ('pt-BR', 'en')),
    prompt_version TEXT NOT NULL,
    configured_model TEXT,
    cache_key TEXT NOT NULL,
    started_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    finished_at TEXT,
    state TEXT NOT NULL CHECK (state IN ('running', 'generated', 'cached', 'abandoned')),
    explanation_id INTEGER REFERENCES explanations,
    latency_ms INTEGER CHECK (latency_ms >= 0),
    error_code TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_running_explanation ON explanation_attempts (cache_key) WHERE state = 'running';
"""


class ExplanationStore:
    def __init__(self, store: Store):
        self.store = store

    def claim(self, correlation: str, decision_id: int, language: Language, prompt_version: str,
              cache_key: str, model: str | None) -> Explanation | None:
        now = utc_now()
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            cached = db.execute("SELECT id, payload FROM explanations WHERE cache_key = ? ORDER BY id DESC LIMIT 1",
                                (cache_key,)).fetchone()
            if cached:
                result = Explanation.model_validate_json(cached["payload"])
                if model is None or result.generation_source == "gemini" or now - result.generated_at < timedelta(seconds=60):
                    db.execute("""INSERT INTO explanation_attempts
                               (correlation_id, decision_id, language, prompt_version, configured_model, cache_key,
                                started_at, expires_at, finished_at, state, explanation_id, latency_ms, error_code)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'cached', ?, 0, ?)""",
                               (correlation, decision_id, language, prompt_version, model, cache_key,
                                now.isoformat(), now.isoformat(), now.isoformat(), cached["id"], result.error_code))
                    return result
            db.execute("""UPDATE explanation_attempts SET state = 'abandoned', finished_at = ?, error_code = 'lease_expired'
                       WHERE cache_key = ? AND state = 'running' AND expires_at <= ?""",
                       (now.isoformat(), cache_key, now.isoformat()))
            reserved = db.execute("""INSERT INTO explanation_attempts
                                 (correlation_id, decision_id, language, prompt_version, configured_model, cache_key,
                                  started_at, expires_at, state)
                                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'running') ON CONFLICT DO NOTHING""",
                                  (correlation, decision_id, language, prompt_version, model, cache_key,
                                   now.isoformat(), (now + timedelta(seconds=45)).isoformat()))
            if not reserved.rowcount:
                raise Problem("explanation_in_progress", 409)
            return None

    def finish(self, correlation: str, cache_key: str, result: Explanation) -> None:
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            running = db.execute("SELECT 1 FROM explanation_attempts WHERE correlation_id = ? AND state = 'running'",
                                 (correlation,)).fetchone()
            if running is None:
                raise Problem("explanation_superseded", 409)
            saved = db.execute("""INSERT INTO explanations
                               (decision_id, language, prompt_version, cache_key, generation_source, generated_at, payload)
                               VALUES (?, ?, ?, ?, ?, ?, ?)""",
                               (result.decision_id, result.language, result.prompt_version, cache_key,
                                result.generation_source, result.generated_at.isoformat(), result.model_dump_json()))
            db.execute("""UPDATE explanation_attempts SET state = 'generated', finished_at = ?, explanation_id = ?,
                       latency_ms = ?, error_code = ? WHERE correlation_id = ?""",
                       (result.generated_at.isoformat(), saved.lastrowid, result.latency_ms, result.error_code, correlation))

    def history(self, decision_id: int, language: Language | None, limit: int, offset: int) -> ExplanationPage:
        where = "decision_id = ?"
        args: tuple[int | str, ...] = (decision_id,)
        if language is not None:
            where += " AND language = ?"
            args += (language,)
        with self.store.connection() as db:
            rows = db.execute("SELECT payload FROM explanations WHERE " + where + " ORDER BY id DESC LIMIT ? OFFSET ?",
                              (*args, limit + 1, offset)).fetchall()
        return ExplanationPage(items=[Explanation.model_validate_json(row["payload"]) for row in rows[:limit]],
                               limit=limit, offset=offset, next_offset=offset + limit if len(rows) > limit else None)
