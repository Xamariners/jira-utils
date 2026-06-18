# Jira Attachment Cleaner

Python CLI that inventories Jira issues for large/old attachments, lets you mark them for removal, and then deletes them while tracking progress (`TODO → IN_PROGRESS → DONE/ERROR`). If an attachment cannot be deleted because Jira reports it still has related comments, the tool removes any comments that reference the attachment and tries again.

## Requirements

- Python 3.9+
- Jira Cloud (or Server/DC with the v3 REST API)
- A Jira API token with permission to read/delete attachments and delete comments

Install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Configuration

Copy `config.example.json` to `config.json` and fill in your Jira details:

```json
{
  "base_url": "https://your-domain.atlassian.net",
  "email": "you@example.com",
  "api_token": "atlassian_api_token",
  "project_keys": ["OPS", "PLAT"],
  "verify_ssl": true,
  "page_size": 50
}
```

- `project_keys`: default project scope. Override with `--projects` when needed. You can leave the list empty if you primarily use the interactive picker— it will fetch available projects directly from Jira.
- `page_size`: batch size when paging through Jira search results.
- Store the file securely; it contains secrets.

The remaining fields are **optional** and only power the work-journal / Teams sync commands (`log`, `remind`, `journal`). They are ignored by the attachment commands, and old configs keep working unchanged:

- `teams_webhook_url`: a Microsoft Teams **incoming webhook** URL (Teams *Workflows* "Post to a channel when a webhook request is received", or a legacy connector). Prompts and confirmations are posted as Adaptive Cards.
- `board_id`: the Jira **Agile board** id whose active sprint new tasks are added to. Without it, created tasks stay in the backlog.
- `journal_project_key`: project new tasks are created in (defaults to the first `project_keys` entry).
- `journal_issue_type`: issue type for created tasks (default `Task`).
- `assignee_account_id`: your Jira account id, so created tasks are assigned to you.
- `in_progress_transition` / `done_transition`: workflow **transition names** to match when you log `--status in-progress` / `done` (defaults `In Progress` / `Done`).
- `work_start_hour` / `work_end_hour`: working-hours window (24h, end exclusive — `9`/`17` means the last prompt slot is 16:00).
- `working_days`: integer weekdays the reminders run on (`0` = Monday … `6` = Sunday; default Mon–Fri).
- `reminder_interval_hours`: spacing between prompts in `remind --watch` (default `2`).

State is stored in `state/state.json` (configurable via `--state-file`); the local work-journal trace is stored in `state/journal.json` (configurable via `--journal-file`). The CLI creates the folder automatically.

## Commands

Each command accepts `--config` to point at a specific config file.

### 1. List candidate attachments

```bash
jira-utils list --before 2023-01-01 --min-size-mb 5
```

Outputs a table with project, issue key, attachment name/id, size, creation date, and whether it is already tracked in the state file. Filtering options:

- `--projects OPS PLAT`
- `--issue-types Story Task`
- `--min-size-mb 10`
- `--before 2022-12-31` (required)
- `--max-issues 100` (useful while testing)
- `--verbose` prints why attachments are skipped (date/size) so you can tune filters.

### 2. Mark attachments for deletion

Re-run the same filters, optionally narrowing to explicit attachment IDs you copied from the `list` output:

```bash
# Mark every attachment that matches the filters
jira-utils mark --before 2023-01-01 --min-size-mb 5

# Mark individual attachments
jira-utils mark --before 2023-01-01 --min-size-mb 5 \
  --attachment-id 12345 --attachment-id 67890
```

Marked attachments are saved with status `TODO` inside the state file.

### 3. Process (delete) queued attachments

```bash
jira-utils process               # only TODO items
jira-utils process --retry-errors  # include previous failures
jira-utils process --limit 5
```

For each attachment, the CLI:

1. Updates status to `IN_PROGRESS`.
2. Calls the Jira delete attachment API.
3. On specific failure codes, scans issue comments for references to the attachment (`id`, filename, or wiki-style `[^name]` markers), deletes those comments, and retries deletion.
4. Marks the attachment `DONE` or `ERROR` (with the error text).

### 4. Show current state

```bash
jira-utils status
```

Displays every tracked attachment with status and last error (if any).

### 5. Interactive picker

Launch an ncurses UI to review attachments, select the ones you want to delete, and watch their status change (`TODO → IN_PROGRESS → DONE/ERROR`) as the tool processes them sequentially:

```bash
jira-utils interactive --before 2023-01-01 --min-size-mb 5
```

Filter overview:

- Interactive mode now opens on a unified filter screen. Press `Enter` to load attachments, `p` to adjust projects, `t` to pick issue types (Story, Task, Bug, etc.), `m` to edit the minimum attachment size, and `b` to change the date cutoff (`before`).
- Leaving either the project or issue-type selection empty includes everything you can access, which is handy when you want to review all projects or all issue types at once.

Project / issue-type pickers:

- Use `Space` to toggle an item, `a` to select/deselect all, `c` to clear, `m` to tweak the minimum size, `b` to edit the date, and `Enter` to return to the filter overview.

Attachment list controls:

- Arrow keys (or `j` / `k`) move the cursor; hold `Shift` with the arrows for range selects.
- `Space` toggles the current row. `a` selects/clears all. `c` clears the current selection.
- Press `m` to adjust the minimum size threshold or `b` to change the cutoff date; if deletions are running the reload happens once processing ends.
- Press `d` (or `Enter`) to delete the selected attachments. Processing happens in the background, so you can keep scrolling while items are deleted and watch statuses update in real time. Attachments already marked as `DONE` are skipped automatically.
- Use `p` to jump straight to the project picker, `t` for the issue-type picker, or `f` to revisit the filter overview without exiting the app. `q` (or `Esc`) still exits (double-press while deletions are running).

The interactive mode requires `curses`, which ships with macOS/Linux Python builds. On Windows, use WSL or another environment that provides `curses`.

## Work journal & Teams sync

Keep a running trace of what you are doing without breaking flow. Summarize a task and the tool either creates a fresh task on your current sprint or updates an existing one, and Teams nudges you every couple of working hours so you do not forget to log it.

### `log` — record what you are doing

```bash
# Start something new (creates a task on the active sprint, moves it to In Progress)
jira-utils log "Investigate slow checkout endpoint" --status in-progress

# Scope a task ahead of time (created, left in its initial To Do column)
jira-utils log "Write migration for orders table" --status planned

# Finish an existing task (adds a note + transitions it to Done)
jira-utils log "Shipped the fix, verified in staging" --issue OPS-1234 --status done

# Also post a confirmation Adaptive Card to Teams
jira-utils log "Pairing on the cache bug" --status in-progress --notify
```

- Without `--issue`, a **new** issue is created in `journal_project_key` (or `--project`) and, when `board_id` is set, added to that board's **active sprint**. With `--issue KEY`, the existing issue gets a timestamped comment instead.
- `--status` is one of `planned`, `in-progress`, `done`. `in-progress`/`done` transition the issue using the configured transition names; `planned` leaves it where it is.
- The first line of your summary becomes the issue summary; any extra lines become the description.
- Every `log` is appended to the local trace in `state/journal.json` (including a note if a transition was unavailable, so nothing is silently lost).

### `remind` — get nudged in Teams

```bash
# Send one prompt now (only if it is currently working hours)
jira-utils remind

# Send regardless of the working-hours guard
jira-utils remind --force

# Stay running and prompt every 2 working hours (Ctrl+C to stop)
jira-utils remind --watch --interval-hours 2
```

`remind` posts a "What are you working on right now?" Adaptive Card to `teams_webhook_url`. It self-guards to your `working_days` / `work_start_hour`–`work_end_hour`, so it will **not** ping you first thing in the morning, after hours, or at weekends.

For an always-on cadence without keeping a process alive, schedule the one-shot form (the working-hours guard makes it safe to fire often):

```cron
# Every 2 hours; the command no-ops outside working hours
0 */2 * * * cd /path/to/jira-utils && /path/to/.venv/bin/jira-utils remind
```

On Windows use Task Scheduler, or trigger `remind` from a recurring Power Automate flow.

### `journal` — review your trace

```bash
jira-utils journal
```

Prints every logged entry (timestamp, status, issue key, whether it created the issue, summary, and any warning).

## Notes & Tips

- Use narrow filters when testing to avoid hitting Jira rate limits.
- Comment cleanup is aggressive: any issue comment containing the attachment name/ID is removed. Review filters before running `process` in production scenarios.
- The CLI purposefully deletes attachments sequentially so progress is easy to follow and rollback is simple.
- If you need different retention policies per project, run `list/mark/process` per project with project-specific arguments.
- For end-to-end debugging, opt into the live pytest by setting `JIRA_LIVE_CONFIG` (and optionally `JIRA_LIVE_PROJECTS`, `JIRA_LIVE_BEFORE`, `JIRA_LIVE_MIN_SIZE_MB`) before running `pytest tests/test_live_search.py -k live -s`. The test will call Jira, list the first few attachments it sees, and fail if no candidates are found.
