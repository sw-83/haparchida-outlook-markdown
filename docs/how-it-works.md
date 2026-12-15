# How haparchida-outlook-markdown works

This page explains what the macro does with the e-mails you select in Outlook, and how its notes relate to the other `haparchida-*` repositories. The picture is the quick overview; the full reference is the [README](../README.md).

![Overview of haparchida-outlook-markdown: you select e-mails in classic Outlook and run the macro; it checks the export folder, asks for a category, names and deduplicates each note, builds the front matter and body and writes one UTF-8 Markdown note per e-mail.](overview.svg)

Vector version: [overview.svg](overview.svg). Raster version: [overview.png](overview.png) (2400 × 1428 pixels).

> **Reading the picture:** the steps run in this order for every export. An e-mail that was already exported is skipped.

---

## 1. The steps in order

```mermaid
flowchart TD
    A["E-mails selected<br/>in classic Outlook"] --> M["1 Run ExportSelectedMailsToMarkdown"]
    M --> F{"2 Export folder inside<br/>a Git repository?"}
    F -- yes --> R["refused: choose another folder<br/>with SetExportFolder"]
    F -- no --> C["3 Choose a category"]
    C --> E["for each selected e-mail"]
    E --> D{"4 Note with this<br/>Message-ID already exported?"}
    D -- yes --> SK["skipped: your summary<br/>and action_items stay"]
    D -- no --> B["5 Build the note: front matter,<br/>body without quoted history,<br/>attachment names and sizes"]
    B --> WR["6 Write one UTF-8 Markdown file<br/>in the category folder"]
    B -. "an item fails" .-> LOG["_errors.log"]
```

1. **Run the macro.** Select one or more e-mails and run `ExportSelectedMailsToMarkdown` (`Alt+F8` or a toolbar button). The macro only reads Outlook items; it never alters, moves, tags or deletes mail.
2. **Check the export folder.** On the first run you confirm or choose the folder (default `Downloads\Outlook_Markdown`). A folder inside a Git repository is refused. `SetExportFolder` changes it later.
3. **Choose a category.** A number from the menu; the notes go to `<export folder>\<category>\`.
4. **Name and deduplicate.** Each file name is built from the date, time and subject plus an 8-character CRC-32 of the e-mail's `Message-ID`. A note that already exists is skipped, so your own `summary` and `action_items` stay.
5. **Build the note.** YAML front matter, the body without the quoted earlier e-mails, and a list of attachment names and sizes. Attachments themselves are never copied.
6. **Write.** One BOM-free UTF-8 Markdown file per e-mail. Items that cannot be exported are listed in `_errors.log` in the export folder.

The front-matter keys and a synthetic sample note are in the [README](../README.md#data-schema--output-format). Run `OMD_SelfTest` once on your Outlook before the first export.

---

## 2. How it fits the haparchida series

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
