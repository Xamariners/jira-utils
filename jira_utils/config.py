from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional, Union

# Default Monday-Friday working week (Python weekday(): Monday == 0).
DEFAULT_WORKING_DAYS = [0, 1, 2, 3, 4]


@dataclass
class JiraConfig:
    base_url: str
    email: str
    api_token: str
    project_keys: List[str] = field(default_factory=list)
    verify_ssl: bool = True
    page_size: int = 50
    # --- Work journal / Teams sync (all optional, off unless configured) ---
    teams_webhook_url: Optional[str] = None
    board_id: Optional[int] = None
    journal_project_key: Optional[str] = None
    journal_issue_type: str = "Task"
    assignee_account_id: Optional[str] = None
    in_progress_transition: str = "In Progress"
    done_transition: str = "Done"
    work_start_hour: int = 9
    work_end_hour: int = 17
    working_days: List[int] = field(default_factory=lambda: list(DEFAULT_WORKING_DAYS))
    reminder_interval_hours: float = 2.0

    @property
    def normalized_base_url(self) -> str:
        return self.base_url.rstrip("/")

    @property
    def default_journal_project(self) -> Optional[str]:
        """Project tasks are created in: explicit override, else first project key."""
        if self.journal_project_key:
            return self.journal_project_key
        return self.project_keys[0] if self.project_keys else None


def load_config(path: Union[str, Path]) -> JiraConfig:
    config_path = Path(path).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    data = json.loads(config_path.read_text())
    return JiraConfig(
        base_url=_require_string(data, "base_url"),
        email=_require_string(data, "email"),
        api_token=_require_string(data, "api_token"),
        project_keys=_get_string_list(data, "project_keys"),
        verify_ssl=bool(data.get("verify_ssl", True)),
        page_size=int(data.get("page_size", 50)),
        teams_webhook_url=_get_optional_string(data, "teams_webhook_url"),
        board_id=_get_optional_int(data, "board_id"),
        journal_project_key=_get_optional_string(data, "journal_project_key"),
        journal_issue_type=_get_optional_string(data, "journal_issue_type") or "Task",
        assignee_account_id=_get_optional_string(data, "assignee_account_id"),
        in_progress_transition=_get_optional_string(data, "in_progress_transition")
        or "In Progress",
        done_transition=_get_optional_string(data, "done_transition") or "Done",
        work_start_hour=int(data.get("work_start_hour", 9)),
        work_end_hour=int(data.get("work_end_hour", 17)),
        working_days=_get_working_days(data),
        reminder_interval_hours=float(data.get("reminder_interval_hours", 2.0)),
    )


def _require_string(data: dict[str, Any], field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Config field '{field}' must be a non-empty string.")
    return value.strip()


def _get_string_list(data: dict[str, Any], field: str) -> List[str]:
    value = data.get(field)
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"Config field '{field}' must be a list if provided.")
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"Config field '{field}' must contain only non-empty strings.")
        cleaned.append(item.strip())
    return cleaned


def _get_optional_string(data: dict[str, Any], field: str) -> Optional[str]:
    value = data.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Config field '{field}' must be a non-empty string if provided.")
    return value.strip()


def _get_optional_int(data: dict[str, Any], field: str) -> Optional[int]:
    value = data.get(field)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Config field '{field}' must be an integer if provided.")
    return value


def _get_working_days(data: dict[str, Any]) -> List[int]:
    value = data.get("working_days")
    if value is None:
        return list(DEFAULT_WORKING_DAYS)
    if not isinstance(value, list) or not value:
        raise ValueError("Config field 'working_days' must be a non-empty list if provided.")
    days: List[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int) or not 0 <= item <= 6:
            raise ValueError(
                "Config field 'working_days' must contain integers 0 (Mon) - 6 (Sun)."
            )
        days.append(item)
    return days
