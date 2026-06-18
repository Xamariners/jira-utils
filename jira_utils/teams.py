from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import requests
from requests import Session


class TeamsError(RuntimeError):
    """Raised when posting to the Teams incoming webhook fails."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class TeamsNotifier:
    """Posts Adaptive Cards to a Microsoft Teams incoming webhook (one-way).

    Works with both the modern Workflows / Power Automate "post to a channel"
    webhook and the legacy Office 365 connector, which both accept the
    ``message`` envelope with an Adaptive Card attachment.
    """

    webhook_url: str

    def __post_init__(self) -> None:
        self.session: Session = requests.Session()

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "TeamsNotifier":
        return self

    def __exit__(self, exc_type, exc, exc_tb) -> None:
        self.close()

    def send_card(self, card: dict) -> None:
        payload = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": card,
                }
            ],
        }
        try:
            response = self.session.post(self.webhook_url, json=payload, timeout=30)
        except requests.RequestException as exc:  # network-level failure
            raise TeamsError(f"Could not reach Teams webhook: {exc}") from exc
        if not 200 <= response.status_code < 300:
            raise TeamsError(
                f"Teams webhook returned HTTP {response.status_code}: {response.text[:200]}",
                response.status_code,
            )

    def send_reminder(self, instructions: str) -> None:
        self.send_card(reminder_card(instructions))

    def send_logged(
        self, summary: str, status: str, issue_key: str, issue_url: Optional[str]
    ) -> None:
        self.send_card(logged_card(summary, status, issue_key, issue_url))


def _adaptive_card(body: List[dict], actions: Optional[List[dict]] = None) -> dict:
    card = {
        "type": "AdaptiveCard",
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "version": "1.4",
        "body": body,
    }
    if actions:
        card["actions"] = actions
    return card


def reminder_card(instructions: str) -> dict:
    body = [
        {
            "type": "TextBlock",
            "size": "Large",
            "weight": "Bolder",
            "text": "What are you working on right now?",
            "wrap": True,
        },
        {
            "type": "TextBlock",
            "text": "Jot it down before you forget — it keeps your sprint trace honest.",
            "wrap": True,
            "isSubtle": True,
        },
        {
            "type": "TextBlock",
            "text": instructions,
            "wrap": True,
        },
    ]
    return _adaptive_card(body)


def logged_card(
    summary: str, status: str, issue_key: str, issue_url: Optional[str]
) -> dict:
    facts = [
        {"title": "Issue", "value": issue_key},
        {"title": "Status", "value": status},
    ]
    body: List[dict] = [
        {
            "type": "TextBlock",
            "size": "Medium",
            "weight": "Bolder",
            "text": "Logged to your sprint",
            "wrap": True,
        },
        {"type": "TextBlock", "text": summary, "wrap": True},
        {"type": "FactSet", "facts": facts},
    ]
    actions = None
    if issue_url:
        actions = [{"type": "Action.OpenUrl", "title": "Open in Jira", "url": issue_url}]
    return _adaptive_card(body, actions)
