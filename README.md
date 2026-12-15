# haparchida-outlook-markdown

A small VBA macro for classic Outlook on Windows that saves the e-mails you select as Markdown notes (one file per e-mail, with a YAML header), for [Obsidian](https://obsidian.md), plain Markdown folders and local AI tools.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24875145.svg)](https://doi.org/10.5281/zenodo.24875145)

> **Status: version 0.9.2 (early release).** Developed with AI assistance. The module file was checked as text. On 2026-12-02 (version 0.9.0), 22 of 22 helper cases passed outside Outlook, on a Python copy of the helper functions that is not included here. The macro has **not yet been run in Outlook on Windows**: run `OMD_SelfTest` first and please report any issues.

---

## Overview

### What it does

- **Read-only on Outlook:** never alters, moves, tags, or deletes mail, and never copies binary attachments (only lists filenames and human-readable sizes).
- **Zero external dependencies:** standard library / built-in Windows and Office COM objects only (`Scripting.FileSystemObject` and `ADODB.Stream`). No DLLs, add-ins, or network calls.
- **Stable deduplication:** appends an 8-character CRC-32 ID derived from each mail's `Message-ID` so re-runs skip previously exported notes and preserve your hand-written `summary` / `action_items`.
- **Privacy-first by default:** refuses to export into any directory inside a Git repository.

### When to use it

| You have or want | Use |
|---|---|
| Project e-mails in classic Outlook on Windows that you want to keep, search or give to a local AI | macro `ExportSelectedMailsToMarkdown` |
| The e-mails sorted by project or topic | a category from the macro's menu (sub-folder and tag) |
| E-mails linked to the CDE containers they mention | `sync` in `haparchida-aec-orchestrator`, which reads the container IDs in the notes |
| The attached PDFs as text | save them, then `haparchida-pdf-markdown` |
| The new Outlook for Windows, or Outlook for Mac | not this tool: they do not run VBA macros |

### Commands, MCP tools and skills

<!-- usage-table:start -->
| To do this | Command | MCP tool | Agent kit |
|---|---|---|---|
| Export the selected e-mails as Markdown notes | macro `ExportSelectedMailsToMarkdown` | — | — |
| Choose the export folder | macro `SetExportFolder` | — | — |
| Check the macro before the first export | macro `OMD_SelfTest` | — | — |
| Link e-mails to CDE containers | `haparchida-aec-orchestrator sync <project>` | `trace_artifact` (hub) | `orchestrator-reconcile` (skill) |
| See e-mails that name no container | `haparchida-aec-orchestrator questions --project <project>` | `list_open_questions` (hub) | `orchestrator-monitor` (skill) |

The macros run inside classic Outlook on Windows (Alt+F8). Rows that name `haparchida-aec-orchestrator`, a tool marked "(hub)" or the agent kit use the orchestrator, [`haparchida-aec-orchestrator`](https://github.com/sw-83/haparchida-aec-orchestrator). The agent kit (skills, agents, workflows) lives there and works with any AI assistant.
<!-- usage-table:end -->

The front-matter fields, a sample note, all settings, and limits and troubleshooting: [docs/reference.md](docs/reference.md). A one-page picture ([SVG](docs/overview.svg), [PNG](docs/overview.png)) and a flowchart of the macro's steps are in [docs/how-it-works.md](docs/how-it-works.md). What was tested and what was not: [docs/standards-and-testing.md](docs/standards-and-testing.md).

### The haparchida series

<!-- series-map:start -->
`haparchida-outlook-markdown` is part of the six-repository `haparchida` AEC series (with `haparchida-dms_ecm-json` noted as an optional future external repository). They share no code: each one reads its own inputs and writes plain files (including `haparchida.card/1` cards) that the others can read. Solid lines are implemented; dashed lines mark optional future external extensions.

```mermaid
flowchart LR
    PDFMD["haparchida-pdf-markdown<br/>reports and standards"]
    VPDF["haparchida-vectorpdf-json<br/>vector drawings"]
    IFC["haparchida-ifc-json<br/>IFC models"]
    OUTLOOK["haparchida-outlook-markdown<br/>e-mails (Outlook macro)"]
    CDE["haparchida-cde-json<br/>CDE registers"]
    DMS["haparchida-dms_ecm-json<br/>optional future external repo"]
    CARDS["native cards<br/>haparchida.card/1"]
    ADAPTER["hub adapters<br/>PDF / mail / IDS / SHACL"]
    HUB["haparchida-aec-orchestrator<br/>registry, export, bench, local AI"]
    CTX("--context feedback<br/>cde, ifc, vectorpdf")
    PDFMD -- "vector-drawing pages" --> VPDF
    CDE & IFC & VPDF --> CARDS
    PDFMD & OUTLOOK --> ADAPTER
    CARDS --> HUB
    ADAPTER --> HUB
    DMS -.-> HUB
    HUB --> CTX
    classDef me fill:#dbe4ff,stroke:#3b5bdb,stroke-width:3px
    classDef dev fill:#f8f9fa,stroke:#868e96,stroke-dasharray:5 5
    classDef step fill:#ffffff,stroke:#adb5bd
    class DMS dev
    class CARDS,ADAPTER,CTX step
    class OUTLOOK me
```

How `haparchida-outlook-markdown` relates to the others:

| With | What flows | State |
|---|---|---|
| [`haparchida-cde-json`](https://github.com/sw-83/haparchida-cde-json) | cde-json's `--link-workspace` links e-mail notes to containers by attachment file name or a container ID in the subject | experimental (superseded by hub sync) |
| [`haparchida-pdf-markdown`](https://github.com/sw-83/haparchida-pdf-markdown) | attachments you save from the e-mails can be converted with pdf-markdown | today (manual) |
| [`haparchida-aec-orchestrator`](https://github.com/sw-83/haparchida-aec-orchestrator) | the orchestrator's adapter reads the container IDs named in the exported e-mail notes | implemented |
<!-- series-map:end -->

#### Series Architecture & 6-Repository Static Analysis Snapshot

[![haparchida AEC Series — Architecture and 6-Repository Static Analysis Snapshot](https://raw.githubusercontent.com/sw-83/haparchida-aec-orchestrator/main/docs_repository_visualisation/series_analysis_snapshot.png)](https://github.com/sw-83/haparchida-aec-orchestrator/tree/main/docs_repository_visualisation)

| Scope | Direct links |
|---|---|
| **All 6 repositories** | [`haparchida-aec-orchestrator`](https://github.com/sw-83/haparchida-aec-orchestrator) · [`haparchida-cde-json`](https://github.com/sw-83/haparchida-cde-json) · [`haparchida-ifc-json`](https://github.com/sw-83/haparchida-ifc-json) · [`haparchida-vectorpdf-json`](https://github.com/sw-83/haparchida-vectorpdf-json) · [`haparchida-pdf-markdown`](https://github.com/sw-83/haparchida-pdf-markdown) · [`haparchida-outlook-markdown`](https://github.com/sw-83/haparchida-outlook-markdown) |
| **Hub main folders** | [`aec_orchestrator/contract/`](https://github.com/sw-83/haparchida-aec-orchestrator/tree/main/aec_orchestrator/contract) · [`aec_orchestrator/sync/`](https://github.com/sw-83/haparchida-aec-orchestrator/tree/main/aec_orchestrator/sync) · [`aec_orchestrator/adapters/`](https://github.com/sw-83/haparchida-aec-orchestrator/tree/main/aec_orchestrator/adapters) · [`aec_orchestrator/agent_kit/`](https://github.com/sw-83/haparchida-aec-orchestrator/tree/main/aec_orchestrator/agent_kit) · [`docs/`](https://github.com/sw-83/haparchida-aec-orchestrator/tree/main/docs) · [`docs_repository_visualisation/`](https://github.com/sw-83/haparchida-aec-orchestrator/tree/main/docs_repository_visualisation) |

For the full interactive offline page (2D Dependency Star Map, 3D Data-Flow Layers L0–L6, and filterable repository diagnosis), download [`haparchida-aec-orchestrator`](https://github.com/sw-83/haparchida-aec-orchestrator) and open `docs_repository_visualisation/index.html` in a browser.

---

## Package Structure

```text
haparchida-outlook-markdown/
├── src/
│   └── OutlookToMarkdown.bas          # Pure-ASCII, CRLF VBA module (import into Outlook)
├── docs/
│   ├── how-it-works.md                # Flowchart of the macro's steps, the series map
│   ├── standards-and-testing.md       # What was tested and what was not
│   ├── test-results.md                # Recorded series test of the note format
│   ├── reference.md                   # Details: front matter, sample output, settings, limits
│   ├── overview.svg                   # One-page overview picture (vector)
│   └── overview.png                   # The same overview as a raster image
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

---

## Data Schema & Output Format

Each exported email is saved as UTF-8 (without BOM) using the filename pattern:

```text
yyyymmdd_hhnnss_<subject>_<id>.md
```

- **Timestamp:** arrival time (`ReceivedTime`, falling back to `SentOn` / `CreationTime`).
- **Filename safety:** Windows-illegal characters and Obsidian link-breakers (`#`, `^`, `[`, `]`) become `_`; paths are truncated safely below Windows `MAX_PATH` limits without splitting UTF-16 surrogate pairs.
- **`<id>`:** 8-character lowercase hex CRC-32 of `PR_INTERNET_MESSAGE_ID` (fallback: `EntryID`).

Notes go into one sub-folder per category:

```text
Outlook_Markdown\
├── work\
│   └── 20260115_103000_RE_ Project meeting minutes_3844d8a0.md
├── project_a\
└── _errors.log            (created only if an item could not be exported)
```

---

Every note starts with a YAML header: `subject`, `from`, `date`, `time`, `category`, `thread` (an Obsidian link to the conversation), `attachments` (names and sizes; the files are not copied), `tags`, and the empty fields `summary` and `action_items` for your own notes. Each field and a sample note are in [docs/reference.md](docs/reference.md#yaml-front-matter-dictionary).

---

## Quickstart & Usage

### Requirements

- **Classic Outlook for Windows** (Microsoft 365, Outlook 2016–2024). The new Outlook for Windows and Outlook for Mac do not support VBA macros.
- **Zero external dependencies:** standard library / built-in Windows COM objects only (`Scripting.FileSystemObject`, `ADODB.Stream`). No extra VBA project references needed.
- Macros must be permitted in Outlook Trust Center (or signed via `SelfCert.exe` / an organizational code-signing certificate).

---

### 1. Install

1. Download [`src/OutlookToMarkdown.bas`](src/OutlookToMarkdown.bas) using GitHub's **Download raw file** button. Keep its Windows CRLF line endings intact (`.gitattributes` preserves them automatically).
2. In Outlook: *File → Options → Trust Center → Trust Center Settings → Macro Settings*. Enable macros according to your organization's policy (or sign the VBA project with `SelfCert.exe`).
3. Press `Alt+F11` to open the VBA Editor, then *File → Import File…* and select `OutlookToMarkdown.bas`.
4. Run *Debug → Compile Project* (must finish with no error), then save (`Ctrl+S`).
5. Press `Alt+F8`, select `OMD_SelfTest`, and click **Run**. With the default categories, the first line must read `Self-test 0.9.2: 35 passed, 0 failed.` The list below it may be cut off, because Outlook limits the length of a message box.
6. *(Optional)* Add a toolbar shortcut via *File → Options → Quick Access Toolbar → Choose commands from: Macros → `ExportSelectedMailsToMarkdown`*.

### 2. Export Emails

1. Select one or more emails in Outlook.
2. Run `ExportSelectedMailsToMarkdown` (`Alt+F8` or toolbar button).
3. On first run, confirm or choose an export folder (defaults to `%USERPROFILE%\Downloads\Outlook_Markdown\`; remembered per Windows user).
4. Enter the category number from the menu. Notes are written to `<export_folder>\<category>\`.

The three macros are listed in the table [above](#commands-mcp-tools-and-skills). To change the export folder, the categories or how quoted replies are cut, edit the `CONFIG` block at the top of the module; every setting is described in [docs/reference.md](docs/reference.md#configuration-config-block-at-top-of-module).

### 3. Uninstall

1. Open the VBA Editor (`Alt+F11`), right-click `OutlookToMarkdown` → **Remove…** → **No**.
2. *(Optional)* Remove the saved export path at `HKEY_CURRENT_USER\Software\VB and VBA Program Settings\OutlookToMarkdown`.

---

## Methodology, Provenance & Privacy

- **Local-only processing:** the macro only reads Outlook items and writes UTF-8 Markdown files locally. Zero telemetry, zero external API calls.
- **Git-repository safeguard:** `ValidateRoot` walks parent directories and refuses any export folder inside a `.git` repository or worktree. Still avoid exporting emails into shared drives or public cloud-synced folders.
- **Data neutrality:** all included examples and self-test fixtures are synthetic and free of personal or organizational data.
- **Test results:** what a series test on the open Duplex Apartment dataset covered (the note format and how the other tools link the notes) and what it did not (the macro, which needs Outlook for Windows) is in [docs/test-results.md](./docs/test-results.md).
- **AI-assisted development:** this public version was authored with AI coding assistance and audited statically and structurally for privacy, license compliance, and Windows VBA portability prior to publication. Always verify `OMD_SelfTest` on your target Windows Outlook version before relying on it in production.
- **Workplace policy:** check your organization's information-security policy before exporting work emails out of Outlook.

---

## License & Attribution

Licensed under the **[MIT License](LICENSE)** (`SPDX-License-Identifier: MIT`).  
See [CHANGELOG.md](CHANGELOG.md) for version history.

---

## Citation, Security & Contributing

- **Citation:** Use GitHub's **Cite this repository** button (backed by [`CITATION.cff`](CITATION.cff)). Archived on Zenodo: DOI [10.5281/zenodo.24875145](https://doi.org/10.5281/zenodo.24875145) (all versions; it resolves to the latest).
- **Security & Privacy Reporting:** See [`SECURITY.md`](SECURITY.md).
- **Issues & Contributions:** Bug reports (especially live Windows Outlook test reports for `0.9.2`) and pull requests are welcome via GitHub Issues. Keep `src/OutlookToMarkdown.bas` plain ASCII with Windows CRLF line endings.
