from __future__ import annotations

import datetime as dt
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional, Union

from .config import JiraConfig

# Work statuses the user can record. Each maps onto a Jira workflow position:
#   planned     -> issue left in its initial column (To Do)
#   in-progress -> transition to the configured "in progress" status
#   done        -> transition to the configured "done" status
JOURNAL_STATUSES = ("planned", "in-progress", "done")


@dataclass
class JournalEntry:
    timestamp: str
    status: str
    summary: str
    issue_key: str
    created_issue: bool
    error: Optional[str] = None


class JournalStore:
    """Persists the local work trace to ``state/journal.json``.

    Mirrors :class:`~jira_utils.state.StateManager` in spirit but is append-only:
    the journal is a chronological record of what the user reported doing, kept
    separate from attachment-deletion state so the two never collide.
    """

    def __init__(self, path: Union[str, Path] = "state/journal.json"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data: dict = {"entries": []}
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text())
            except json.JSONDecodeError as exc:
                raise ValueError(f"Journal file {self.path} is corrupt: {exc}") from exc
        else:
            self._write()

    def _write(self) -> None:
        self.path.write_text(json.dumps(self.data, indent=2))

    def append(self, entry: JournalEntry) -> None:
        self.data.setdefault("entries", []).append(asdict(entry))
        self._write()

    def list(self) -> List[JournalEntry]:
        return [JournalEntry(**payload) for payload in self.data.get("entries", [])]


def now_local() -> dt.datetime:
    """Local wall-clock time (the reminder cadence follows the user's day)."""
    return dt.datetime.now()


def is_working_time(when: dt.datetime, config: JiraConfig) -> bool:
    """True when ``when`` falls on a configured working day inside working hours.

    This is what stops the tool from nagging at 7am, on weekends, or after hours.
    The window is half-open on the end hour: with 9-17 the last reminder slot is
    the 16:00 hour, never 17:00 on the dot.
    """
    if when.weekday() not in config.working_days:
        return False
    return config.work_start_hour <= when.hour < config.work_end_hour
