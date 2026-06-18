"""Offline unit tests for the work-journal / Teams-sync feature.

These do not touch Jira or Teams — they exercise the pure helpers and the local
journal store, so they run as part of the default ``pytest`` invocation.
"""
from __future__ import annotations

import datetime as dt

from jira_utils.cli import find_transition_id, split_summary
from jira_utils.config import JiraConfig, load_config
from jira_utils.jira_client import text_to_adf
from jira_utils.journal import JournalEntry, JournalStore, is_working_time
from jira_utils.teams import logged_card, reminder_card


def _config(**overrides) -> JiraConfig:
    base = dict(base_url="https://x.atlassian.net", email="a@b.c", api_token="t")
    base.update(overrides)
    return JiraConfig(**base)


def test_text_to_adf_paragraphs_per_line() -> None:
    doc = text_to_adf("first\nsecond")
    assert doc["type"] == "doc"
    assert doc["content"][0]["content"][0]["text"] == "first"
    assert doc["content"][1]["content"][0]["text"] == "second"


def test_text_to_adf_blank_line_has_empty_content() -> None:
    doc = text_to_adf("only")
    # An empty line yields a paragraph with no inline content (valid ADF).
    assert text_to_adf("a\n\nb")["content"][1]["content"] == []
    assert doc["content"][0]["content"][0]["text"] == "only"


def test_split_summary_single_line() -> None:
    summary, description = split_summary("Just a title")
    assert summary == "Just a title"
    assert description is None


def test_split_summary_multiline_keeps_full_description() -> None:
    summary, description = split_summary("Title here\nmore detail\nand more")
    assert summary == "Title here"
    assert description == "Title here\nmore detail\nand more"


def test_split_summary_truncates_to_255() -> None:
    summary, _ = split_summary("x" * 300)
    assert len(summary) == 255


def test_find_transition_id_is_case_insensitive() -> None:
    transitions = [{"id": "11", "name": "To Do"}, {"id": "31", "name": "In Progress"}]
    assert find_transition_id(transitions, "in progress") == "31"
    assert find_transition_id(transitions, "Done") is None


def test_is_working_time_window() -> None:
    cfg = _config()  # defaults: Mon-Fri, 9-17
    assert is_working_time(dt.datetime(2026, 6, 15, 10), cfg) is True  # Mon 10:00
    assert is_working_time(dt.datetime(2026, 6, 15, 8), cfg) is False  # before hours
    assert is_working_time(dt.datetime(2026, 6, 15, 17), cfg) is False  # end is exclusive
    assert is_working_time(dt.datetime(2026, 6, 20, 10), cfg) is False  # Saturday


def test_is_working_time_respects_custom_window() -> None:
    cfg = _config(work_start_hour=8, work_end_hour=12, working_days=[5, 6])
    assert is_working_time(dt.datetime(2026, 6, 20, 9), cfg) is True  # Sat 09:00
    assert is_working_time(dt.datetime(2026, 6, 15, 9), cfg) is False  # Mon excluded


def test_journal_store_round_trip(tmp_path) -> None:
    path = tmp_path / "journal.json"
    store = JournalStore(path)
    assert store.list() == []
    entry = JournalEntry(
        timestamp="2026-06-18T10:00:00",
        status="in-progress",
        summary="Doing the thing",
        issue_key="ABC-1",
        created_issue=True,
    )
    store.append(entry)
    # A fresh store reads the persisted entry back.
    reloaded = JournalStore(path)
    entries = reloaded.list()
    assert len(entries) == 1
    assert entries[0].issue_key == "ABC-1"
    assert entries[0].created_issue is True


def test_reminder_and_logged_cards_are_adaptive() -> None:
    reminder = reminder_card("do x")
    assert reminder["type"] == "AdaptiveCard"
    assert "working on" in reminder["body"][0]["text"].lower()

    logged = logged_card("summary", "done", "ABC-1", "https://j/browse/ABC-1")
    assert logged["actions"][0]["url"].endswith("ABC-1")
    logged_no_url = logged_card("summary", "done", "ABC-1", None)
    assert "actions" not in logged_no_url


def test_load_config_defaults_and_overrides(tmp_path) -> None:
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(
        '{"base_url": "https://x.atlassian.net", "email": "a@b.c", '
        '"api_token": "t", "project_keys": ["OPS"]}'
    )
    cfg = load_config(cfg_path)
    # Backward-compatible defaults for the new fields.
    assert cfg.teams_webhook_url is None
    assert cfg.journal_issue_type == "Task"
    assert cfg.working_days == [0, 1, 2, 3, 4]
    assert cfg.default_journal_project == "OPS"

    cfg_path.write_text(
        '{"base_url": "https://x.atlassian.net", "email": "a@b.c", "api_token": "t", '
        '"board_id": 7, "journal_project_key": "DEV", "working_days": [0, 2, 4], '
        '"work_start_hour": 8, "reminder_interval_hours": 1.5}'
    )
    cfg = load_config(cfg_path)
    assert cfg.board_id == 7
    assert cfg.default_journal_project == "DEV"
    assert cfg.working_days == [0, 2, 4]
    assert cfg.reminder_interval_hours == 1.5
