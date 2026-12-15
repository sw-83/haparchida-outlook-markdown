# haparchida-outlook-markdown: test results in a series test on an open building dataset

This page records what was tested of `haparchida-outlook-markdown` in one test run of the `haparchida-*` series on an openly licensed building dataset, and what was not. The notes and the outputs are not part of this repository.

- **Date:** 2026-12-11 and 2026-12-12
- **Version:** `haparchida-outlook-markdown` 0.9.1 (the macro code of 0.9.2 is the same except for the version number)
- **Environment:** macOS 27.2 with Python 3.13.11 for the checks. Outlook for Windows was not available.

## What was not tested

The macro itself (`ExportSelectedMailsToMarkdown`, `SetExportFolder`, `OMD_SelfTest`) needs Outlook for Windows and was **not run** in this test. No real e-mail was exported or read.

## What was tested

### The macro file

The `.bas` module was read as text. The three public entry points `ExportSelectedMailsToMarkdown`, `SetExportFolder` and `OMD_SelfTest` are present. The writer saves UTF-8 without a byte-order mark, and `OMD_SelfTest` checks this.

### The note format

Four e-mail notes were written by hand for the test, in the documented front-matter format, about the **Duplex Apartment** dataset (BSI (2020) "Duplex Apartment Test Files," buildingSMART International, CC BY 4.0, <https://github.com/buildingsmart-community/Community-Sample-Test-Files>). Sender names are placeholders. Together with the synthetic example note of this repository, that made five notes:

| Note | Refers to the project by |
| :--- | :--- |
| example note (meeting minutes) | nothing (not project related) |
| drawing P02 issued for comment | the ISO 19650 container ID in the subject |
| drawing status question | the ISO 19650 container ID in the subject |
| handover of the fridge documents | two attachment file names (product documents) |
| model check issues | the topic of a BCF file, without an ID |

All five notes have the same front-matter keys in the same order as the example note: `subject`, `from`, `date`, `time`, `category`, `thread`, `attachments`, `tags`, `summary`, `action_items`.

### Linking the notes to the project

The notes were placed in the project folder of `haparchida-aec-orchestrator` (`raw/mail`), next to the outputs of the other converters.

| Reader | Notes linked | How |
| :--- | ---: | :--- |
| `haparchida-cde-json convert --link-workspace` | 3 of 5 | two by the container ID in the subject; the handover note to two document containers by its attachment file names |
| `haparchida-aec-orchestrator sync` | 2 of 5 | by the container ID in the subject (the hub reads attachment names only when they are container IDs) |

The note without a project reference and the BCF note stayed unlinked, as expected. The hub's monitor asks the user about each unlinked note ("Which container does this e-mail note belong to?").

## Limits

- The macro was not run, so the export itself (Outlook folders, encodings of real messages, attachments, deduplication by message ID) is not covered by this run. The macro's own `OMD_SelfTest` is meant to cover part of it in Outlook; it has not been run yet.
- Four hand-written notes are a small sample.
