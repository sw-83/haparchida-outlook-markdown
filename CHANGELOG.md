# Changelog

All notable changes to this project are documented in this file.

## Unreleased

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
