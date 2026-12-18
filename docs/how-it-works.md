# How haparchida-outlook-markdown works

This page explains what the converter does with an exported archive, and how its notes relate to the other `haparchida-*` repositories. The picture is the quick overview; all options and fields are in [reference.md](reference.md).

![Overview of haparchida-outlook-markdown: an exported archive is read, each body is turned into text, own and quoted text are separated, mails are named and duplicates merged, replies and conversations are linked, and notes, records, chunks and link tables are written. From these, the brief command makes one timeline per drawing and an extract for the orchestrator. Attachments, copies for the orchestrator and a local model are optional.](overview.svg)

Vector version: [overview.svg](overview.svg). Raster version: [overview.png](overview.png) (2400 × 1680 pixels).

---

## 1. The steps in order

```mermaid
flowchart TD
    A["archive: .pst .ost .olm<br/>or mails: .eml .mbox"] --> P{"protected by a password<br/>or access denied?"}
    P -- yes --> R["refused, with the reason"]
    P -- no --> G{"output folder inside<br/>a Git repository?"}
    G -- yes --> R
    G -- no --> E["for each item"]
    E --> S{"a mail, readable,<br/>in a wanted folder?"}
    S -- no --> L["counted, or listed in problems.csv"]
    S -- yes --> T["body to text,<br/>hidden text kept apart"]
    T --> Q["own words and quoted mails separated"]
    Q --> D{"Message-ID already known?"}
    D -- yes --> M["one note, every place recorded"]
    D -- no --> N["new record and ID"]
    M & N --> K["replies, forwards and conversations linked"]
    K --> O["notes"]
    K --> Y["_library: records, chunks, link tables"]
```

1. **Read.** Each format has its own reader, and all of them give the same neutral record, so the later steps do not know where a mail came from. One damaged mail does not stop the run. `.pst` and `.ost` files are read through the library libpff; everything else uses the Python standard library.
2. **Turn the body into text.** HTML is used first, then plain text, then RTF. Links, lists and data tables become Markdown. Text that a sender made invisible (for example size zero, `display:none`, white on white) is not mixed in; it is stored in the record and mentioned in the note.
3. **Separate own and quoted text.** Replies carry earlier mails with them. The converter recognises the header blocks that Outlook and other programs put above a quoted mail, in several languages, and splits the text there. A plain forward without new text is kept whole in the note.
4. **Name and merge.** The `Message-ID` decides whether two mails are the same. The same mail in two folders or two archives becomes one note, and the record lists both places. If two clearly different mails carry the same `Message-ID`, both are kept, and the second one is marked `same_id_other_content`.
5. **Link.** The strongest proof wins: the identifier of the answered mail, then the list of references, then Outlook's conversation index, then the quoted text. If the answered mail is missing, the link leads to the nearest earlier one and says so. Mails that only share a subject are not joined, except a `RE:` or `FW:` without any identifiers, which joins the latest mail on the same topic if it is at most 30 days old.
6. **Write.** Notes that exist already are kept; only their "Linked mails" section is updated. In new notes, web pictures and code blocks that a note app could run are written as plain text. The library is written again from all records.

## 2. What the records are for

| Question | File |
| :--- | :--- |
| Find mails by meaning or by word | `chunks.jsonl`: give each `text` to an embedding model or a search index |
| What was agreed in a conversation? | `threads.jsonl` for the order, `mails.jsonl` for the texts |
| Who sent which drawing, and when? | `edges.csv`: `has_attachment`, `names_container` |
| Which mails are missing from the archive? | `history.jsonl`, and `parent_missing` in `mails.jsonl` |

Chunks hold only the senders' own words, so a sentence that was quoted ten times is found once. The converter does not compute embeddings and does not need an AI model.

## 3. Mail briefs: what the mails say about a drawing

`brief` works on the converted mails. Its result is a second layer beside the notes: information with a date and a sender, for a person who compares it with what the project's register says.

```mermaid
flowchart TD
    M["_library/mails.jsonl<br/>the senders' own words"] --> F["drawings found:<br/>ID, attachment, file name, title, conversation"]
    REG["registry.json of the hub<br/>(--context, optional)"] --> F
    SET["_briefs/settings.json<br/>status words, roles, who may approve"] --> RU
    F --> RU["fixed rules:<br/>clear sentences only"]
    F --> AI["optional model on this computer:<br/>the other sentences"]
    AI --> CH["checks: sentence, revision, drawing,<br/>control questions"]
    RU & CH --> B["_briefs: briefs, one timeline per drawing"]
    B --> H["mail_context.jsonl for the hub<br/>no names, no mail text (--hub-dir)"]
```

1. **Find the drawing.** By its ID, by an attachment, by the file name or title in the hub's register, or by the conversation, if it is about one drawing only. The brief says which way it was.
2. **Fixed rules** read a sentence only if they understand every word of it. The sentence must also be simple: one verb, and one plan it speaks of. "Rev C is approved" counts. "The plan is invalid, here is rev C" speaks of two plans and does not. "Rev C will be approved", "Kim says rev C is approved" and "The budget for rev C is approved" do not, because words are left over that the rules do not know. They miss much and are rarely wrong; everything else is left to you, or to the model.
3. **The model, if you switch it on,** gets one mail at a time as numbered sentences and answers with a sentence number, the words that name the drawing, and one of five facts (approved, for review, draft, invalid, current). It then chooses the drawing from the register, or none. Two control questions ask again whether the sentence really says this and whether it is really this drawing. The answer is dropped if the sentence holds a sign of a negation, question, request, condition or hearsay, or if the words for the drawing or the revision do not stand in it. A fixed rule always wins over the model.
4. **Dates and roles.** Every statement carries the date of the mail, the date from which it applies if the mail names one, the role of the sender, and whether this sender may approve. The roles are yours to set; the hub gets them only from a fixed list.
5. **Nothing is decided.** A brief is not a card of the series and has no effect on the hub's registry, questions or their number.

## 4. The optional macro

Classic Outlook on Windows can also save selected mails directly, with the macro in [`macro/`](../macro/README.md). It writes notes in the same format and with the same ID.

---

## 5. How it fits the haparchida series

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
