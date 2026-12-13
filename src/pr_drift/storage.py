import sqlite3
from datetime import UTC, datetime
from pathlib import Path


class Storage:
    def __init__(self, path="pr_drift.db"):
        self.path = Path(path)
        self._init()

    def _init(self):
        conn = sqlite3.connect(self.path)
        conn.execute("""
        CREATE TABLE IF NOT EXISTS pr_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            owner TEXT NOT NULL,
            repo TEXT NOT NULL,
            pr_number INTEGER NOT NULL,
            diff_bytes INTEGER NOT NULL,
            score REAL NOT NULL,
            z_score REAL NOT NULL,
            diff BLOB
        )
        """)
        # Databases created before diffs were stored lack the column.
        columns = [row[1] for row in conn.execute("PRAGMA table_info(pr_events)")]
        if "diff" not in columns:
            conn.execute("ALTER TABLE pr_events ADD COLUMN diff BLOB")
        conn.commit()
        conn.close()

    def record(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        diff_bytes: int,
        score: float,
        z_score: float,
        diff: bytes | None = None,
    ):
        conn = sqlite3.connect(self.path)
        conn.execute(
            "INSERT INTO pr_events "
            "(ts, owner, repo, pr_number, diff_bytes, score, z_score, diff) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                datetime.now(UTC).isoformat(),
                owner,
                repo,
                pr_number,
                diff_bytes,
                score,
                z_score,
                diff,
            )
        )
        conn.commit()
        conn.close()

    def load(self, max_bytes: int) -> tuple[list[bytes], list[float]]:
        """Return the newest stored diffs up to max_bytes, and all their scores.

        Both lists are oldest first. Rows without a stored diff are ignored.
        """
        conn = sqlite3.connect(self.path)
        diffs, total = [], 0
        for (diff,) in conn.execute(
            "SELECT diff FROM pr_events WHERE diff IS NOT NULL ORDER BY id DESC"
        ):
            total += len(diff)
            if total > max_bytes:
                break
            diffs.append(diff)
        scores = [
            score
            for (score,) in conn.execute(
                "SELECT score FROM pr_events WHERE diff IS NOT NULL ORDER BY id"
            )
        ]
        conn.close()
        return diffs[::-1], scores
