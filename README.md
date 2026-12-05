# Outlook to Markdown

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24875145.svg)](https://doi.org/10.5281/zenodo.24875145)

A lightweight, self-contained VBA macro for **classic Outlook on Windows** that exports selected emails into clean, structured Markdown notes (one `.md` file per email, with a YAML front-matter header). Built for [Obsidian](https://obsidian.md), plain Markdown vaults, and local AI/RAG workflows.

> **Status: version 0.9.1 (pre-release).** Developed with AI assistance and verified through static VBA inspection, helper-logic unit tests, and automated release audits. This version has not yet been executed live inside Windows Outlook — run `OMD_SelfTest` first and please report any issues.

---

## Overview

- **Read-only on Outlook:** never alters, moves, tags, or deletes mail, and never copies binary attachments (only lists filenames and human-readable sizes).
- **Zero external dependencies:** standard library / built-in Windows and Office COM objects only (`Scripting.FileSystemObject` and `ADODB.Stream`). No DLLs, add-ins, or network calls.
- **Stable deduplication:** appends an 8-character CRC-32 ID derived from each mail's `Message-ID` so re-runs skip previously exported notes and preserve your hand-written `summary` / `action_items`.
- **Privacy-first by default:** refuses to export into any directory inside a Git repository.

---

## Package Structure

```text
haparchida-outlook-markdown/
├── src/
│   └── OutlookToMarkdown.bas          # Pure-ASCII, CRLF VBA module (import into Outlook)
├── examples/
│   └── work/
│       └── 20260115_103000_RE_ Project meeting minutes_3844d8a0.md  # Synthetic output sample
├── README.md                          # Overview, schema, installation, and usage guide
├── CHANGELOG.md                       # Release history
├── LICENSE                            # MIT License
├── SECURITY.md                        # Privacy & vulnerability reporting policy
├── CITATION.cff                       # Machine-readable citation metadata
├── .gitattributes                     # Preserves CRLF byte-for-byte on *.bas
└── .gitignore                         # Blocks mail containers, logs, and OS junk
```

### Example Output Folder Layout

```text
Outlook_Markdown\
├── work\
│   └── 20260115_103000_RE_ Project meeting minutes_3844d8a0.md
├── project_a\
└── _errors.log            (created only if an item could not be exported)
```

---

## Data Schema & Output Format

Each exported email is saved as UTF-8 (without BOM) using the filename pattern:

```text
yyyymmdd_hhnnss_<subject>_<id>.md
```

- **Timestamp:** arrival time (`ReceivedTime`, falling back to `SentOn` / `CreationTime`).
- **Filename safety:** Windows-illegal characters and Obsidian link-breakers (`#`, `^`, `[`, `]`) become `_`; paths are truncated safely below Windows `MAX_PATH` limits without splitting UTF-16 surrogate pairs.
- **`<id>`:** 8-character lowercase hex CRC-32 of `PR_INTERNET_MESSAGE_ID` (fallback: `EntryID`).

### YAML Front-Matter Dictionary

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

### Synthetic Sample Output

See [`examples/work/20260115_103000_RE_ Project meeting minutes_3844d8a0.md`](examples/work/20260115_103000_RE_%20Project%20meeting%20minutes_3844d8a0.md):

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

## Requirements

- **Classic Outlook for Windows** (Microsoft 365, Outlook 2016–2024). The new Outlook for Windows and Outlook for Mac do not support VBA macros.
- **Zero external dependencies:** standard library / built-in Windows COM objects only (`Scripting.FileSystemObject`, `ADODB.Stream`). No extra VBA project references needed.
- Macros must be permitted in Outlook Trust Center (or signed via `SelfCert.exe` / an organizational code-signing certificate).

---

## Quickstart & Usage

### 1. Install
1. Download [`src/OutlookToMarkdown.bas`](src/OutlookToMarkdown.bas) using GitHub's **Download raw file** button. Keep its Windows CRLF line endings intact (`.gitattributes` preserves them automatically).
2. In Outlook: *File → Options → Trust Center → Trust Center Settings → Macro Settings*. Enable macros according to your organization's policy (or sign the VBA project with `SelfCert.exe`).
3. Press `Alt+F11` to open the VBA Editor, then *File → Import File…* and select `OutlookToMarkdown.bas`.
4. Run *Debug → Compile Project* (must finish with no error), then save (`Ctrl+S`).
5. Press `Alt+F8`, select `OMD_SelfTest`, and click **Run**. Every test line should report `PASS`.
6. *(Optional)* Add a toolbar shortcut via *File → Options → Quick Access Toolbar → Choose commands from: Macros → `ExportSelectedMailsToMarkdown`*.

### 2. Export Emails
1. Select one or more emails in Outlook.
2. Run `ExportSelectedMailsToMarkdown` (`Alt+F8` or toolbar button).
3. On first run, confirm or choose an export folder (defaults to `%USERPROFILE%\Downloads\Outlook_Markdown\`; remembered per Windows user).
4. Enter the category number from the menu. Notes are written to `<export_folder>\<category>\`.

| Entry Point | Purpose |
| :--- | :--- |
| `ExportSelectedMailsToMarkdown` | Export the currently selected Outlook emails. |
| `SetExportFolder` | Change the saved export root folder. |
| `OMD_SelfTest` | Verify helper functions and BOM-free UTF-8 I/O on your PC. |

### 3. Configuration (`CONFIG` block at top of module)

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

## Methodology, Provenance & Privacy

- **Local-only processing:** the macro only reads Outlook items and writes UTF-8 Markdown files locally. Zero telemetry, zero external API calls.
- **Git-repository safeguard:** `ValidateRoot` walks parent directories and refuses any export folder inside a `.git` repository or worktree. Still avoid exporting emails into shared drives or public cloud-synced folders.
- **Data neutrality:** all included examples and self-test fixtures are synthetic and free of personal or organizational data.
- **AI-assisted development:** this public rewrite (`0.9.0`) was authored with AI coding assistance and audited statically and structurally for privacy, license compliance, and Windows VBA portability prior to publication. Always verify `OMD_SelfTest` on your target Windows Outlook version before relying on it in production.
- **Workplace policy:** check your organization's information-security policy before exporting work emails out of Outlook.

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

### Uninstall
1. Open the VBA Editor (`Alt+F11`), right-click `OutlookToMarkdown` → **Remove…** → **No**.
2. *(Optional)* Remove the saved export path at `HKEY_CURRENT_USER\Software\VB and VBA Program Settings\OutlookToMarkdown`.

---

## License & Attribution

Licensed under the **[MIT License](LICENSE)** (`SPDX-License-Identifier: MIT`).  
See [CHANGELOG.md](CHANGELOG.md) for version history.

---

## Citation, Security & Contributing

- **Citation:** Use GitHub's **Cite this repository** button (backed by [`CITATION.cff`](CITATION.cff)). Archived on Zenodo: DOI [10.5281/zenodo.24875145](https://doi.org/10.5281/zenodo.24875145) (all versions; it resolves to the latest).
- **Security & Privacy Reporting:** See [`SECURITY.md`](SECURITY.md).
- **Issues & Contributions:** Bug reports (especially live Windows Outlook test reports for `0.9.1`) and pull requests are welcome via GitHub Issues. Keep `src/OutlookToMarkdown.bas` plain ASCII with Windows CRLF line endings.
