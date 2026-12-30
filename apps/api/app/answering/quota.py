"""Rolling limits for a single-host V2 demo. Never store prompts or credentials."""

from contextlib import closing
from math import ceil
import sqlite3
from time import time

from .generation import GenerationError


class GenerationBudget:
    # Leave headroom under Groq's organization-wide 10/100 requests and 8k/200k tokens.
    limits = ((60, 8, 7200, "minute"), (86400, 75, 160000, "day"))

    def __init__(self, path, clock=time):
        self.path = path
        self.clock = clock
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS calls (
                id INTEGER PRIMARY KEY, started REAL, tokens INTEGER, blocked_until REAL DEFAULT 0
            )""")

    def _reserve(self, db, tokens):
        # Serialize admission only. Concurrent calls see each other's full reservations.
        with db:
            db.execute("BEGIN IMMEDIATE")
            now = self.clock()
            db.execute("DELETE FROM calls WHERE started <= ? AND blocked_until <= ?", (now - 86400, now))
            rows = db.execute("SELECT started, tokens, blocked_until FROM calls ORDER BY started").fetchall()
            blocked = max((row[2] for row in rows), default=0)
            if blocked > now:
                raise GenerationError("provider_rate_limit", "Model service is cooling down.",
                                      429, ceil(blocked - now))
            for seconds, requests, cap, window in reversed(self.limits):
                recent = [(at, cost) for at, cost, _ in rows if at > now - seconds]
                total = sum(cost for _, cost in recent) + tokens
                if not 0 < tokens <= cap:
                    raise GenerationError("budget_unavailable", "Request exceeds the generation budget.", 503)
                if len(recent) >= requests or total > cap:
                    for released, (at, cost) in enumerate(recent, 1):
                        total -= cost
                        if len(recent) - released < requests and total <= cap:
                            break
                    retry = ceil(at + seconds - now)
                    raise GenerationError(f"generation_{window}_limit", "Demo generation budget reached.",
                                          429, max(1, retry))
            return db.execute("INSERT INTO calls(started,tokens) VALUES(?,?)", (now, tokens)).lastrowid

    def run(self, reserved_tokens, generate):
        """Charge attempts even on failure. Reconcile only known provider totals."""
        try:
            with closing(sqlite3.connect(self.path, timeout=2)) as db:
                key = self._reserve(db, reserved_tokens)
                try:
                    result = generate()
                except GenerationError as exc:
                    if exc.http_status == 429:
                        with db:
                            db.execute("UPDATE calls SET blocked_until=? WHERE id=?",
                                       (self.clock() + (exc.retry_after or 60), key))
                    raise
                actual = result.usage.total_tokens if result.usage else None
                if actual and actual > 0:
                    with db:
                        db.execute("UPDATE calls SET tokens=? WHERE id=?", (actual, key))
                return result
        except sqlite3.Error:
            raise GenerationError("budget_unavailable", "Generation budget unavailable.", 503) from None
