# haparchida-outlook-markdown

Reads an exported Outlook archive (`.pst`, `.ost`, `.olm`) or mail files (`.eml`, `.mbox`) without Outlook, and writes one Markdown note per e-mail, plus records for search and analysis. It is written for macOS, Windows and Linux and tested on macOS only. It runs locally and never changes the archive. A small macro for classic Outlook on Windows is included as an option.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24875145.svg)](https://doi.org/10.5281/zenodo.24875145)

> **Status: version 0.11.0 (early release).** Developed with AI assistance. The converter passes 282 automated tests, was run on 20,000 invented mails and on six small public sample archives (`.pst`, `.ost`, `.olm`), all on macOS only. It has **not yet been tested on a real mailbox**, and not on Windows or Linux. The macro has not been run in Outlook. Please report any issues.

---

## Overview

### What it does

- **One Markdown note per e-mail**, with a YAML header, ready for [Obsidian](https://obsidian.md), plain Markdown folders and local AI tools.
- **The sender's own words.** Quoted earlier mails are separated from new text, so an answer is not mistaken for the question it repeats. A quoted mail that is missing from the archive is kept as a record of its own.
- **Conversations are linked:** replies, forwards and threads by the mails' own identifiers, else by the quoted text. The record says which of them proved the link.
- **Mail briefs:** what each mail says about which drawing (revision sent, approved, replaced …), with the sentence, the sender and the date, as one timeline per drawing. Fixed rules read the clear sentences; a language model on your own computer can read the others, if you want. It is information for people, not a decision.
- **Ready for semantic analysis:** one JSON record per mail, text chunks for search and RAG, and link tables (mails, conversations, attachments, CDE containers), in the style of the other `haparchida-*` converters.
- **Nothing is lost silently.** Damaged, encrypted or skipped items are counted and listed with a reason. Text that a sender made invisible is reported and kept out of the notes.
- **Safe to repeat.** A second run adds only new mails, merges duplicates from several archives and keeps what you wrote into `summary` and `action_items`.

### When to use it

| You have or want | Use |
|---|---|
| An exported archive: `.pst` from classic Outlook, `.olm` from Legacy Outlook for Mac | `convert` |
| To know first what an archive holds, without showing names or text | `inspect` |
| Mails from another program as `.eml` or `.mbox` | `convert` |
| The e-mails that name a CDE container, linked to the project | `convert --hub-dir …`, then `sync` in `haparchida-aec-orchestrator` |
| A dated list of what the mails say about each drawing | `brief` |
| To see beside a question or decision of the hub what the e-mails say | `brief --context … --hub-dir …`, then `questions` in `haparchida-aec-orchestrator` (0.2.0 or newer) |
| The attached PDFs as text | `convert --attachments save`, then `haparchida-pdf-markdown` (reports) or `haparchida-vectorpdf-json` (drawings) |
| Only a few mails, while you work in classic Outlook on Windows | the optional macro in [`macro/`](macro/README.md) |
| New Outlook for Mac | it cannot export `.olm`: switch to Legacy Outlook for the export, or save single mails as `.eml` |
| A password-protected file, `.msg` files, calendars, contacts or a live mailbox | not this tool |

### Commands, MCP tools and skills

<!-- usage-table:start -->
| To do this | Command | MCP tool | Agent kit |
|---|---|---|---|
| Count what an archive holds, without names or text | `python -m outlook_markdown inspect <archive>` | — | — |
| Convert an archive to Markdown notes and records | `python -m outlook_markdown convert <archive> -o <dir>` | — | — |
| Convert only some folders or dates | `python -m outlook_markdown convert <archive> -o <dir> --folder <name> --since <date>` | — | — |
| Save the attachments, for pdf-markdown or vectorpdf-json | `python -m outlook_markdown convert <archive> -o <dir> --attachments save` | — | — |
| Read what the e-mails say about which drawing, with dates | `python -m outlook_markdown brief <dir> --init`<br>`python -m outlook_markdown brief <dir>` | — | — |
| The same with a language model on this computer | `python -m outlook_markdown brief <dir> --llm lmstudio` | — | — |
| Show it beside the hub's questions and decisions, for information only | `python -m outlook_markdown brief <dir> --context <project>/_orchestrator/registry.json --hub-dir <project>/raw/mail`<br>`haparchida-aec-orchestrator questions --project <project>` | `get_question` (hub)<br>`list_decisions` (hub) | `orchestrator-monitor` (skill) |
| Check an output folder | `python -m outlook_markdown audit <dir>` | — | — |
| Give the hub the e-mails that name a container, and link them | `python -m outlook_markdown convert <archive> -o <dir> --hub-dir <project>/raw/mail`<br>`haparchida-aec-orchestrator sync <project>` | `trace_artifact` (hub) | `orchestrator-reconcile` (skill) |
| Optional, inside classic Outlook: export the selected e-mails | macro `ExportSelectedMailsToMarkdown`<br>macro `SetExportFolder`<br>macro `OMD_SelfTest` | — | — |
| See e-mails that name no container | `haparchida-aec-orchestrator questions --project <project>` | `list_open_questions` (hub) | `orchestrator-monitor` (skill) |

The macros run inside classic Outlook on Windows and are described in [macro/README.md](macro/README.md). Rows that name `haparchida-aec-orchestrator`, a tool marked "(hub)" or the agent kit use the orchestrator, [`haparchida-aec-orchestrator`](https://github.com/sw-83/haparchida-aec-orchestrator). The agent kit (skills, agents, workflows) lives there and works with any AI assistant.
<!-- usage-table:end -->

All options, the fields of notes and records, limits and troubleshooting: [docs/reference.md](docs/reference.md). A one-page picture ([SVG](docs/overview.svg), [PNG](docs/overview.png)) and the steps in detail: [docs/how-it-works.md](docs/how-it-works.md). What was tested and what was not: [docs/standards-and-testing.md](docs/standards-and-testing.md).

### The haparchida series

<!-- series-map:start -->
`haparchida-outlook-markdown` is part of the six-repository `haparchida` AEC series (with `haparchida-dms_ecm-json` noted as an optional future external repository). They share no code: each one reads its own inputs and writes plain files (including `haparchida.card/1` cards) that the others can read. Solid lines are implemented; dashed lines mark optional future external extensions.

```mermaid
flowchart LR
    PDFMD["haparchida-pdf-markdown<br/>reports and standards"]
    VPDF["haparchida-vectorpdf-json<br/>vector drawings"]
    IFC["haparchida-ifc-json<br/>IFC models"]
    OUTLOOK["haparchida-outlook-markdown<br/>e-mails (Outlook archives)"]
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
| [`haparchida-pdf-markdown`](https://github.com/sw-83/haparchida-pdf-markdown) | attachments saved from the e-mails (`--attachments save`) can be converted with pdf-markdown; both give the same file the same `doc_id` | today (manual) |
| [`haparchida-aec-orchestrator`](https://github.com/sw-83/haparchida-aec-orchestrator) | the orchestrator's adapter reads the container IDs named in the exported e-mail notes; `questions` and `monitor` show its mail background beside a question or decision | implemented |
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
├── outlook_markdown/                  # The converter (Python, standard library)
│   ├── cli.py                         # inspect, convert, brief, audit
│   ├── readers/                       # pst.py (.pst, .ost), olm.py, eml.py (.eml, .mbox)
│   ├── model.py                       # One neutral mail record, whatever the source
│   ├── body.py                        # HTML or RTF to text, hidden text kept apart
│   ├── mail_parts.py                  # Own and quoted text, roles, links between mails
│   ├── threads.py                     # Conversations
│   ├── notes.py                       # Notes, file names, IDs (same format as the macro)
│   ├── library.py                     # Records, chunks, catalog, link tables
│   ├── converter.py                   # The whole run, hub copies
│   ├── rules.py                       # Fixed rules: which drawing, which statement, which date
│   ├── briefs.py                      # Mail briefs, and the extract for the hub
│   ├── settings.py                    # Project settings, reading the hub's registry
│   ├── local_llm.py                   # Optional: a language model on this computer
│   ├── timeline.py                    # One page per drawing, overview
│   ├── audit.py                       # Checks an output folder
│   └── safety.py                      # Refusals, safe file names, size limits
├── macro/                             # Optional: VBA macro for classic Outlook on Windows
│   ├── OutlookToMarkdown.bas
│   └── README.md                      # Install, settings, troubleshooting
├── examples/
│   ├── archive/                       # Output for an invented conversation: notes, _library and _briefs
│   ├── for_the_hub/                   # What the orchestrator gets: statements without names or mail text
│   └── work/                          # One note in the macro's folder layout
├── tests/                             # Automated tests, invented mails only
├── docs/                              # Reference, how it works, tests, overview picture
├── pyproject.toml
├── README.md, CHANGELOG.md, CITATION.cff, SECURITY.md
└── LICENSE, THIRD_PARTY_NOTICES.md
```

---

## Data Schema & Output Format

```text
<output folder>/
├── notes/2026/20260114_154000_RE_ Door in axis C_a5acab11.md
├── attachments/<sha256>.<ext>         (only with --attachments save)
├── _library/
│   ├── mails.jsonl, threads.jsonl, history.jsonl
│   ├── chunks.jsonl, catalog.jsonl
│   ├── nodes.csv, edges.csv
│   └── report.json, problems.csv
└── _briefs/                           (written by brief)
    ├── drawings/<ID>.md, overview.md
    ├── briefs.jsonl, seen.json
    ├── settings.json                  (yours)
    └── ai_readings.jsonl              (only with --llm)
```

Every note starts with a YAML header: `subject`, `from`, `date`, `time`, `category`, `thread`, `attachments` (names and sizes), `tags`, and the empty fields `summary` and `action_items` for your own notes. It is the same header, file name and ID as in the macro, so the other `haparchida-*` tools read both. A section "Linked mails" at the end leads to the answered mail and to later answers.

The ID at the end of the file name is the CRC-32 of the mail's `Message-ID`. Every field is described in [docs/reference.md](docs/reference.md); a complete small output is in [examples/archive](examples/archive).

---

## Quickstart & Usage

### 1. Install

Python 3.10 or newer. Download this repository (*Code → Download ZIP*), open a terminal in its folder, then:

```bash
pip install ".[pst]"      # with the library for .pst and .ost files
pip install .             # enough for .olm, .eml and .mbox
```

After installing, `outlook-markdown` is a shorter name for `python -m outlook_markdown`. Without installing, the commands also work from inside this folder; `.pst` and `.ost` files then need `pip install libpff-python`.

### 2. Export the archive from Outlook

- **Classic Outlook on Windows:** *File → Open & Export → Import/Export → Export to a file → Outlook Data File (.pst)*, without a password.
- **Legacy Outlook for Mac:** *Tools → Export*, which writes an `.olm` file. The new Outlook for Mac cannot do this.

Other ways are listed in [docs/reference.md](docs/reference.md#getting-an-archive-out-of-outlook).

### 3. Look, then convert

```bash
python -m outlook_markdown inspect archive.olm
python -m outlook_markdown convert archive.olm -o ~/MailNotes --dry-run
python -m outlook_markdown convert archive.olm -o ~/MailNotes
```

Start with one folder if the archive is large:

```bash
python -m outlook_markdown convert archive.pst -o ~/MailNotes --folder "Project A" --since 2026-01-01
```

Deleted Items, Junk, Drafts and Outbox are left out unless you add `--include-discarded`. Run the same command again after the next export: only new mails are added.

### 4. Use the notes in a CDE project

```bash
python -m outlook_markdown convert archive.pst -o ~/MailNotes --hub-dir <project>/raw/mail
haparchida-aec-orchestrator sync <project>
```

`--hub-dir` copies only the notes that name an ISO 19650 container in the subject or in an attachment name, so the orchestrator does not ask you about unrelated mails. Keep the output folder itself outside the project.

### 5. See what the mails say about each drawing

```bash
python -m outlook_markdown brief ~/MailNotes --init      # writes _briefs/settings.json: give each mail domain a role
python -m outlook_markdown brief ~/MailNotes             # fixed rules
python -m outlook_markdown brief ~/MailNotes --llm lmstudio
```

For a project of the orchestrator, add its registry, so that drawings are also found by title and file name, and the folder where it looks for mails:

```bash
python -m outlook_markdown brief ~/MailNotes --context <project>/_orchestrator/registry.json --hub-dir <project>/raw/mail
haparchida-aec-orchestrator questions --project <project>
```

The orchestrator gets dated statements without names, addresses or mail text. It shows them beside its own questions and decisions and never counts them as evidence. How the reading works and how well: [docs/reference.md](docs/reference.md#mail-briefs), [docs/test-results.md](docs/test-results.md).

### 6. Check an output folder

```bash
python -m outlook_markdown audit ~/MailNotes
```

---

## Methodology, Provenance & Privacy

- **Local and read-only:** the converter opens only the files you name and does not change them. It needs no AI model and no Outlook, and makes no network calls. The one exception is yours to switch on: `brief --llm` talks to a model server on this same computer, and other addresses are refused.
- **No way around protection:** password-protected and encrypted files are refused. If the operating system denies access, the converter says so and stops for that file.
- **Git safeguard:** an output folder inside a Git repository is refused, because notes and records hold names, addresses and text from your mailbox. Avoid shared drives and public cloud folders too.
- **Untrusted content:** mails come from strangers. Nothing is unpacked under its own name, XML entities are refused, sizes are limited, and hidden text is kept apart. An AI tool that reads the notes should still treat them as data, not as instructions.
- **Data neutrality:** all examples and tests are invented. The public sample archives used for testing are not included.
- **Test results:** [docs/test-results.md](docs/test-results.md).
- **AI-assisted development:** this software was written with AI coding assistance and checked with automated tests and reviews. Compare a few notes with the originals before you rely on them.
- **Workplace policy:** check your organization's information-security and data-protection rules before exporting work e-mails.

---

## License & Attribution

Licensed under the **[MIT License](LICENSE)** (`SPDX-License-Identifier: MIT`). Reading `.pst` and `.ost` files uses the separate library libpff (LGPL-3.0-or-later), which you install yourself; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Version history: [CHANGELOG.md](CHANGELOG.md).

---

## Citation, Security & Contributing

- **Citation:** Use GitHub's **Cite this repository** button (backed by [`CITATION.cff`](CITATION.cff)). Archived on Zenodo: DOI [10.5281/zenodo.24875145](https://doi.org/10.5281/zenodo.24875145) (all versions; it resolves to the latest).
- **Security & privacy reporting:** see [`SECURITY.md`](SECURITY.md).
- **Issues & contributions:** bug reports and pull requests are welcome through GitHub Issues, especially results from real archives, Windows and Linux (the output of `inspect` shows counts only), and live tests of the macro. Never attach real mails; describe the problem with invented ones. Run `python -m unittest` before a pull request, and keep `macro/OutlookToMarkdown.bas` plain ASCII with Windows line endings (CRLF).
