# haparchida-outlook-markdown: reference

Details that the [README](../README.md) leaves out, unchanged from earlier versions of the README. A flowchart of the macro's steps is in [how-it-works.md](how-it-works.md). What a series test on an open building dataset covered, and what it did not, is in [test-results.md](test-results.md).

## Contents
- [Introduction](#introduction)
- [YAML Front-Matter Dictionary](#yaml-front-matter-dictionary), [Synthetic Sample Output](#synthetic-sample-output)
- [Configuration](#configuration-config-block-at-top-of-module)
- [Limits & Troubleshooting](#limits--troubleshooting)

---

## Introduction

A lightweight, self-contained VBA macro for **classic Outlook on Windows** that exports selected emails into clean, structured Markdown notes (one `.md` file per email, with a YAML front-matter header). Built for [Obsidian](https://obsidian.md), plain Markdown vaults, and local AI/RAG workflows.

---

## YAML Front-Matter Dictionary

Every front-matter value is emitted as a JSON string literal or array (which is valid YAML 1.2), so colons, quotes, `#`, or control characters in subjects never produce broken YAML:

| Field | Type | Description |
| :--- | :--- | :--- |
| `subject` | `string` | Email subject as received. |
| `from` | `string` | Sender display name. |
| `date` | `string` | Arrival date (`yyyy-mm-dd`). |
| `time` | `string` | Arrival time (`hh:mm`). |
| `category` | `string` | Export category chosen in the macro menu. |
| `thread` | `string` | Obsidian wikilink (`[[Conversation Topic]]`) stripped of leading `RE:`/`AW:`/`FW:`/`FWD:`/`WG:` prefixes. |
| `attachments` | `string[]` | Filenames and sizes (`Minutes_2026-01-15.pdf (245 KB)`); files themselves are not copied. |
| `tags` | `string[]` | `outlook`, chosen category, year (`y2026`), quarter (`2026-Q1`), and Outlook item categories. |
| `summary` | `string` | Empty placeholder for manual or AI-generated notes (controlled by `ADD_SUMMARY_FIELDS`). |
| `action_items` | `string[]` | Empty list placeholder for follow-up tasks. |

---

## Synthetic Sample Output

See [`examples/work/20260115_103000_RE_ Project meeting minutes_3844d8a0.md`](../examples/work/20260115_103000_RE_%20Project%20meeting%20minutes_3844d8a0.md):

```markdown
---
subject: "RE: Project meeting minutes"
from: "Alex Example"
date: "2026-01-15"
time: "10:30"
category: "work"
thread: "[[Project meeting minutes]]"
attachments: ["Minutes_2026-01-15.pdf (245 KB)"]
tags: ["outlook", "work", "y2026", "2026-Q1", "Project", "Minutes"]
summary: ""
action_items: []
---

# RE: Project meeting minutes

**Thread:** [[Project meeting minutes]]

## Content

Hello all,

please find attached the minutes of today's project meeting.
...
```

**Body & Quoted History (`CUT_QUOTED_HISTORY = True`):** converts line endings to LF, normalizes tabs/whitespace, and trims quoted earlier emails starting at `-----Original Message-----` or a `From:` / `Von:` line followed within 4 lines by `Sent:`, `Gesendet:`, `Date:`, or `Datum:`. Pure forwards with no new text above the quote are preserved completely.

---

## Configuration (`CONFIG` block at top of module)

| Setting | Default | Description |
| :--- | :--- | :--- |
| `EXPORT_ROOT` | `""` | `""` prompts once and remembers; or set a fixed path like `"D:\Notes\Mail\"`. |
| `CategoryTable()` | `personal`, `work`, `project_a`, `project_b`, `uncategorized` | Menu categories (sub-folders and tags). Letters, digits, `_`, `-` only. |
| `CUT_QUOTED_HISTORY` | `True` | Trim quoted earlier replies (`False` keeps the entire plain-text body). |
| `OVERWRITE_EXISTING` | `False` | `True` overwrites already-exported notes instead of skipping them. |
| `ADD_SUMMARY_FIELDS` | `True` | Include empty `summary` and `action_items` YAML fields. |
| `INCLUDE_INLINE` | `False` | `True` includes signature logos/inline images in `attachments`. |
| `SUBJECT_MAX` | `80` | Max subject characters in exported filenames. |
| `CONFIRM_ABOVE` | `200` | Prompt for confirmation above this many selected items. |

---

## Limits & Troubleshooting

- **Mail items only:** meeting requests, tasks, and delivery receipts are skipped and counted in the summary dialog.
- **Encrypted / IRM mail:** S/MIME or IRM-protected messages cannot be read by VBA and are logged in `_errors.log`.
- **Collapsed conversations:** expand threads before selecting so Outlook passes every message in the selection.
- **Plain text body:** rich HTML layout and embedded tables/images are not converted to Markdown tables.
- **Changing a mail's category:** exporting a mail again under another category creates a second note in the new category folder. Delete the old note first.

| Symptom | Cause & Fix |
| :--- | :--- |
| Import errors or code collapses onto one line | CRLF line endings were converted to LF. Re-download with **Download raw file**. |
| `Ambiguous name detected` | An older module defines the same macro names. Remove the duplicate module in `Alt+F11`. |
| `This folder is inside a git repository` | Pick a local non-Git folder via `SetExportFolder`. |
| `Failed > 0` after export | Inspect `_errors.log` in your export folder (timestamp, stage, error code, subject). |
| Macros do not run | Check Outlook Trust Center macro settings or sign the module with `SelfCert.exe`. |

Uninstall steps are in the [README](../README.md#3-uninstall).
