# Changelog

All notable changes to this project are documented in this file.

## Unreleased

## 0.11.0 (2026-12-18)

Mail briefs: what the mails say about each drawing, with dates. They are a second layer for people. They are not cards, they decide nothing, and the questions of haparchida-aec-orchestrator stay the same. Tested with invented mails only.

### Added
- Command `brief`: reads the converted mails and writes `_briefs/`, with one timeline per drawing, an overview and one record per mail. Fixed rules read only sentences they fully understand.
- `--llm` (off by default): a language model on your own computer reads what the rules leave open. Other addresses are refused. Each answer is checked and marked "AI reading, check the mail".
- `--context` reads the drawings from the hub's registry; `--hub-dir` writes `mail_context.jsonl` for haparchida-aec-orchestrator 0.2.0. The file holds no names, addresses, subjects or mail text.
- `brief --init` suggests the project settings: ID pattern, status words, and a role for each mail domain.
- `audit` checks the briefs too.
- Models that Ollama runs on its provider's servers (names ending in `-cloud` or `:cloud`) are refused, so mails stay on your computer.

### Changed
- Struck-out text is written as `~~text~~`, so that nobody reads it as valid.
- More hidden text is found: nearly white text, very small relative sizes, text moved off the page, and text hidden by style rules for an ID, a tag or nested elements. Centred boxes and text on a coloured ground of the style sheet are no longer taken for hidden.

### Fixed
- Two short mails with the same `Message-ID` that differ only in a revision, a number or a "not" are kept as two mails.
- The same holds for two mails that differ in a decision word ("approved", "rejected").
- Mails that name an unusual character set, such as `punycode`, no longer slow down the run.
- Senders and recipients are no longer lost on newer Python versions when an address is written as `a@b.c <a@b.c>` or when a list uses semicolons.
- An attached mail that is damaged no longer makes the whole mail unreadable. An invisible character in a subject no longer stops the run on Python 3.10.
- A sentence such as "On Tuesday the client wrote to us about the door:" no longer counts as the start of a quoted mail, and the rest of a wrapped quoted line no longer counts as the sender's own words.
- A very long word with hyphens, such as a web address, no longer slows down `brief`.
- Control characters in a mail's text are not written to the note.
- In `.mbox` files, a sentence that begins with "From " no longer splits a mail.
- Web pictures in subjects, in answers typed into a quote, in less usual Markdown forms and in any kind of HTML tag no longer load when a note is opened.

## 0.10.0 (2026-12-15)

The repository now holds a converter that reads Outlook archives directly, on macOS, Windows or Linux and without Outlook. The macro becomes an option. Tested on macOS with invented mails and public sample archives; not yet on real mailboxes.

### Added
- Python package `outlook_markdown` with the commands `inspect`, `convert` and `audit`. It reads `.pst`, `.ost` (with the optional library libpff), `.olm`, `.eml` and `.mbox` files.
- Notes in the macro's format: the same file name, front matter and ID, plus a section "Linked mails".
- `_library/` with one record per mail, conversations, quoted mails that are missing from the archive, text chunks for search and RAG, a catalog and link tables (`nodes.csv`, `edges.csv`).
- Notes you edited are kept, also when the library is lost; what could not be read or written stays listed in `problems.csv`.
- Own and quoted text are separated; replies, forwards and conversations are linked, with the proof for each link.
- `--attachments save` for haparchida-pdf-markdown and haparchida-vectorpdf-json; `--hub-dir` copies only the notes that name an ISO 19650 container to a project of haparchida-aec-orchestrator.
- 187 automated tests, an invented example in `examples/archive`, `pyproject.toml` and `THIRD_PARTY_NOTICES.md`.

### Changed
- The macro moved from `src/` to `macro/`, with its own README (installation, settings, troubleshooting). The file itself is unchanged and keeps version 0.9.2; there is no need to import it again.
- README and the pages in `docs/` describe the converter first.

## 0.9.2 (2026-12-15)

Documentation release. The macro's behaviour is unchanged; it has still not been run in Outlook on Windows. There is no need to import the module again: only its version number changed.

### Added
- Zenodo DOI `10.5281/zenodo.24875145` (all versions) in `CITATION.cff` and as a badge in the README. Version 0.9.1 has the DOI `10.5281/zenodo.24875146`.
- `docs/how-it-works.md` with a flowchart of the macro's steps (export-folder check, category, deduplication by `Message-ID`, note, write) and the series map; `docs/overview.svg` and `docs/overview.png`, a one-page overview picture.
- README: new section "The haparchida series" with one map of the `haparchida-*` repositories (this one highlighted) and a table of what outlook-markdown gives to and takes from each of them, including the orchestrator; the README links the new docs page.
- `docs/test-results.md`: what a series test on the open Duplex Apartment dataset covered (the note format and how cde-json and the orchestrator link the notes) and what it did not (the macro, which needs Outlook for Windows), linked from `docs/reference.md` and the README section "Methodology, Provenance & Privacy".
- `docs/standards-and-testing.md`: what was tested and what was not, without any claim of conformance.
- README: a picture of the series analysis page with links to the folders of each repository.

### Changed
- Version number in the module set to `0.9.2`.
- README rewritten in the shape shared by all `haparchida-*` repositories: "What it does", "When to use it", and a table "Commands, MCP tools and skills" (task → command → MCP tool → agent-kit skill or agent), then the series map, structure, outputs, quickstart grouped by task, methodology, licence and citation. Longer reference detail moved unchanged to the new `docs/reference.md`.

## 0.9.1 (2026-12-05)

Metadata release for archiving on Zenodo. The macro's behaviour is unchanged; it has still not been run in Outlook on Windows.

### Changed
- Repository renamed from `Outlook_Markdown.macro` to `haparchida-outlook-markdown`.
- `CITATION.cff` now names the author with an ORCID iD, so Zenodo can assign a DOI.
- Version number in the module set to `0.9.1`.

## 0.9.0 (2026-12-02)

First public pre-release. The module passes static VBA checks, CRLF/ASCII byte verification, and automated release audits; its text helpers were tested outside Outlook, and it has not yet been executed live in Outlook on Windows.

### Added
- `CONFIG` block at the top of the module for export folder, category menu, and formatting options.
- First-run export folder prompt stored per Windows user via `SaveSetting` (`SetExportFolder` changes it) with recursive folder creation.
- Git-repository safety guard: refuses any export folder located inside a `.git` directory or worktree.
- Stable 8-character CRC-32 suffix computed from `PR_INTERNET_MESSAGE_ID` (fallback `EntryID`) to prevent filename collisions and skip already-exported mails (`OVERWRITE_EXISTING = False` by default).
- Built-in `OMD_SelfTest` covering CRC-32, JSON/YAML escaping, filename sanitization, Windows-reserved folder guards, category splitting, reply-prefix stripping, quoted-history trimming, and UTF-8 without BOM round-trip (including empty input).
- End-of-run summary counters (saved, already exported, non-mail skipped, failed) plus `_errors.log` diagnostics.
- Repository release files: `README.md`, `LICENSE` (`MIT`), `SECURITY.md`, `CITATION.cff`, `.gitignore`, `.gitattributes` (`*.bas -text`), and a synthetic example under `examples/`.

### Technical Highlights & Fixes
- Every YAML front-matter value is emitted as a JSON string literal or array so colons, quotes, `#`, or line breaks never break YAML parsing.
- Year and quarter tags use `y2026` and `2026-Q1` so Obsidian does not drop purely numeric tags.
- Reply/forward prefixes (`RE:`, `AW:`, `FW:`, `FWD:`, `WG:`) are stripped only at the start of the subject, preserving internal colons (`Software: update`).
- Quoted-history trimming checks for genuine Outlook reply blocks (`From:`/`Von:` followed within 4 lines by `Sent:`/`Gesendet:`/`Date:`/`Datum:`, or `-----Original Message-----`) and preserves pure forwards.
- UTF-8 output is written without a byte order mark (BOM): `ADODB.Stream` switches to binary mode at position `0`, then skips the 3-byte BOM. Reading an empty file returns an empty text.
- Inline-attachment filtering guards filenames without a file extension dot, and `SafeFolderName` guards Windows-reserved device names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`).
- Source module is pure ASCII with CRLF line endings for reliable GitHub raw download and Outlook VBA import.

## 0.8.0 (2026, private test phase)

Internal test versions, used privately and not published. They set up the basic workflow that 0.9.0 rewrites:
- the selected mails saved as Markdown with a YAML header, sorted by a numbered category menu;
- thread links for Obsidian, and empty `summary` and `action_items` fields;
- a sub-folder per category, a list of attachments, and Outlook categories as tags;
- year and quarter tags.
