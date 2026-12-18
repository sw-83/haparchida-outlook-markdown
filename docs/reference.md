# haparchida-outlook-markdown: reference

Details that the [README](../README.md) leaves out. How the steps work is in [how-it-works.md](how-it-works.md); what was tested is in [standards-and-testing.md](standards-and-testing.md). The optional Outlook macro has its own page: [macro/README.md](../macro/README.md).

## Contents
- [Getting an archive out of Outlook](#getting-an-archive-out-of-outlook)
- [Options](#options), [Exit codes](#exit-codes)
- [The notes](#the-notes)
- [The library](#the-library)
- [Mail briefs](#mail-briefs)
- [What is left out, and where it is reported](#what-is-left-out-and-where-it-is-reported)
- [Limits and troubleshooting](#limits-and-troubleshooting)

---

## Getting an archive out of Outlook

| Your Outlook | How | Result |
| :--- | :--- | :--- |
| Classic Outlook, Windows | *File → Open & Export → Import/Export → Export to a file → Outlook Data File (.pst)*. Leave the password empty | `.pst` |
| Legacy Outlook for Mac | *Tools → Export* | `.olm` |
| New Outlook for Mac | It cannot export an `.olm` file. Switch to Legacy Outlook for the export (*Outlook → Legacy Outlook* or *Help → Revert to Legacy Outlook*, depending on the version), or drag single mails to a folder | `.olm` or `.eml` |
| New Outlook for Windows | Save single mails, or use classic Outlook for the export | `.eml` or `.pst` |
| Other mail programs | Most can save mails or mailboxes | `.eml`, `.mbox` |

An `.ost` file is the local copy that Outlook keeps of a mailbox. Export a `.pst` instead if you can; a running Outlook locks its `.ost` file.

Work only on the exported file. The converter never looks for Outlook's own folders and needs no extra macOS permission for them. If macOS or your organization denies access to a file, the converter reports it and stops for that file.

---

## Options

`python -m outlook_markdown inspect <archive> …`

| Option | Meaning |
| :--- | :--- |
| `--show-folders` | show the names of your own mail folders. Without it they appear as `own folder 1`, `own folder 2`, so the result can be shared |

`python -m outlook_markdown convert <archive> … -o <dir>`

| Option | Default | Meaning |
| :--- | :--- | :--- |
| `-o`, `--output` | required | output folder; refused inside a Git repository |
| `--folder NAME` | all | only this mail folder and what is below it (`Project A` or `Inbox/Project A`); may be repeated |
| `--include-discarded` | off | also read Deleted Items, Junk, Drafts and Outbox |
| `--since`, `--until` | no limit | first and last day, `YYYY-MM-DD`, both included |
| `--category` | `uncategorized` | the `category` field and tag of the notes written in this run. With `--overwrite` and without `--category`, each note keeps its category |
| `--timezone` | this computer's | time zone of dates and file names, for example `Europe/Berlin` |
| `--attachments` | `none` | `save` copies each attachment once to `attachments/<sha256>.<ext>`, also for mails that were converted before |
| `--full-body` | off | keep quoted earlier mails in the notes |
| `--overwrite` | off | write existing notes again. `summary`, `action_items` and header fields you added are kept; other text you added to the note is lost |
| `--dry-run` | off | read and count, write nothing |
| `--hub-dir` | none | also copy notes that name an ISO 19650 container to this folder (`<project>/raw/mail`). The output folder must be outside the project |

`python -m outlook_markdown brief <dir>`, where `<dir>` is the output folder of `convert`

| Option | Meaning |
| :--- | :--- |
| `--init` | write a first `_briefs/settings.json` and stop; an existing file is kept |
| `--context FILE` | the registry of haparchida-aec-orchestrator (`<project>/_orchestrator/registry.json`); read only |
| `--hub-dir DIR` | also write `mail_context.jsonl` into this folder (`<project>/raw/mail`); needs `--context`. The output folder must be outside the project |
| `--llm NAME` | `lmstudio`, `ollama`, or `openai` for any local server with this interface; off by default |
| `--llm-url URL` | another address or port on this computer |
| `--model NAME` | the model, if the server offers more than one |
| `--all` | the model reads every mail, not only conversations about drawings |
| `--since DAY` | the model reads only mails from this day on |

`python -m outlook_markdown audit <dir>` checks that notes, records, links, briefs and saved attachments fit together. It changes nothing.

### Exit codes

| Code | Meaning |
| ---: | :--- |
| 0 | finished |
| 1 | the output could not be written; or finished, but a file could not be read, or single mails or attachments could not (see `_library/problems.csv`); for `audit`: problems found |
| 2 | wrong options, a damaged settings file, no local model, the output folder was refused, or `_library/mails.jsonl` is damaged |

---

## The notes

One file per mail: `notes/<year>/<date>_<time>_<subject>_<id>.md`, UTF-8. Date and time are those of arrival, else of sending. Characters that Windows or Obsidian links do not allow become `_`. Very long subjects are cut; with Korean, Chinese or Japanese subjects of more than about 66 characters this is a little earlier than in the macro.

`<id>` is the CRC-32 of the mail's `Message-ID`, the same as in the macro. In the rare case that two mails have the same value, the second one gets another ID. A mail without a `Message-ID` (a draft, for example) gets an ID from its date, sender, subject and text.

Every value in the header is a JSON value on one line, which is also valid YAML:

| Field | Type | Description |
| :--- | :--- | :--- |
| `subject` | text | subject as received |
| `from` | text | display name of the sender, else the address |
| `date`, `time` | text | `YYYY-MM-DD` and `HH:MM` of arrival |
| `category` | text | from `--category` |
| `thread` | text | Obsidian link with the conversation's topic, without `RE:`, `AW:`, `FW:`, `FWD:`, `WG:` |
| `attachments` | list | names and sizes, without pictures from signatures |
| `tags` | list | `outlook`, category, year (`y2026`), quarter (`2026-Q1`), Outlook categories |
| `summary`, `action_items` | yours | empty; what you or another tool write here is kept |

The section **Linked mails** at the end holds the links to the mail that was answered or forwarded, to later answers, and to quoted mails that are not in the archive. It stands between two comment marks and is updated on every run; the rest of an existing note is not touched.

You may move or rename notes inside `notes/`, as long as the ID stays at the end of the file name. The next run finds them and corrects the links. A deleted note is written again from its record. A note that is not stored as UTF-8, or whose header cannot be read when you use `--overwrite`, is left alone and reported.

Examples: [examples/archive](../examples/archive) (a converted conversation with its library) and [examples/work](../examples/work) (a single note in the macro's folder layout). All names and mails are invented.

---

## The library

`_library/` holds the same mails for programs: search, RAG, graphs, statistics.

| File | Content |
| :--- | :--- |
| `mails.jsonl` | one record per mail (schema `outlook_markdown.mail/1`) |
| `threads.jsonl` | one line per conversation: topic, first and last date, mails in order, people, containers |
| `history.jsonl` | earlier mails that exist only as quoted text in another mail |
| `chunks.jsonl` | the senders' own words, without signature and repeated disclaimers, in pieces of up to about 1,200 characters (schema `outlook_markdown.chunk/1`) |
| `catalog.jsonl` | one short line per mail, for lists |
| `nodes.csv`, `edges.csv` | mails, conversations, attachments, containers and quoted mails, and the links between them. `edges.csv` has the columns `source,target,type,reason`, as in pdf-markdown |
| `report.json`, `problems.csv` | counts of the last run, and every item that could not be read or needs a look |

### A mail record

| Field | Meaning |
| :--- | :--- |
| `id`, `doc_id` | the ID in the file name; the first 12 characters of the SHA-256 of `key` |
| `slug`, `note` | file name without ending; path of the note |
| `message_id`, `in_reply_to`, `references`, `conversation_index` | the identifiers in the mail |
| `thread_id` | the conversation |
| `from`, `to`, `cc`, `bcc` | `name` and `email` |
| `date_local`, `sent_utc`, `received_utc` | local time of arrival; times in UTC |
| `found_in` | every archive and folder where this mail was found |
| `item`, `fingerprint` | where the mail stands in the archive; a short hash of its text |
| `attachments` | name, size, type, `sha256`, `inline` (signature pictures), `problem` |
| `containers` | ISO 19650 container IDs in the subject or an attachment name |
| `text`, `main_text` | the sender's own words; the same without signature and disclaimers |
| `quoted_parts` | the quoted earlier mails, one by one |
| `role`, `role_evidence`, `role_conflict` | new mail, reply, forward …, and why |
| `reply_to`, `forward_of`, `link_source` | the linked mail, and what proved the link: `in_reply_to`, `references`, `conversation_index`, `quoted_text` |
| `parent_missing` | `true` if the answered mail is not in the archive and the link leads to the nearest earlier one |
| `quotes`, `answers_in_quote`, `same_text_as` | quoted mails; answers typed into the quoted text; a mail with the same text |
| `body_source` | the version of the mail that was read: `html`, `plain`, `rtf`, `mixed` (several texts) or `none` |
| `full_body` | `true` if the note was written with `--full-body` |
| `hidden_text`, `warnings` | text the sender made invisible; things to check (see [below](#reasons-and-warnings)) |

### A chunk

`id`, `doc_id`, `slug`, `kind` (`text` or `quoted`), `section`, `text`, `anchor`, `items`, `thread_id`, `date` and `flags`. The names follow the chunks of haparchida-pdf-markdown where they apply, so one search index can hold both. `items` holds the first 12 characters of each attachment's SHA-256, which is the `doc_id` that pdf-markdown gives the same file. Embeddings are not included.

---

## Mail briefs

`brief` writes `_briefs/`. Run it again after every `convert`; a second run on the same mails changes nothing.

| File | Content |
| :--- | :--- |
| `drawings/<ID>.md` | the timeline of one drawing: date, from and to, what is said, the sentence, link to the note |
| `overview.md` | all drawings named in mails, newest first |
| `briefs.jsonl` | one line per mail that names a drawing or was read by the model (schema `outlook_markdown.brief/1`) |
| `settings.json` | yours; see below |
| `seen.json` | when each mail was first read here, so that an old archive that arrives late can be told from a mail that was known |
| `ai_readings.jsonl` | the model's answers. Delete it to have all mails read again |

The pages are written again by every run. A page you wrote yourself or changed is kept, and the new one stands beside it (`<ID>_2.md`). The notes are not changed. A damaged file here is reported by `audit` and made good by the next `brief`.

### Settings

| Field | Meaning |
| :--- | :--- |
| `container_pattern` | how drawing IDs look, as a regular expression; empty for ISO 19650 names with seven fields. IDs in the hub's registry are always found |
| `status_words` | words for `wip`, `shared`, `published` and `archived`, German and English to start with. Add the words of your project |
| `parties` | for each mail domain (or single address) the `role`, such as `client` or `architect`, and `may_approve`: `true`, `false`, or `null` if you do not know |
| `topics`, `disciplines` | the labels the model may use |

**Roles.** The hub gets a role only from this list, so that a name typed in as a role never leaves your folder: client, client representative, project manager, architect, landscape architect, interior architect, structural engineer, mep engineer, electrical engineer, fire engineer, civil engineer, building physics, surveyor, checking engineer, authority, consultant, bim manager, document control, site manager, contractor, subcontractor, supplier, facility manager, user, appointing party, lead appointed party, appointed party. Common German names (Bauherr, Architekt, Tragwerksplaner, Prüfingenieur, Behörde …) are translated. Anything else is shown there as "other"; `brief` says which ones. Your own pages keep the words you typed.

### Statements

| Field | Meaning |
| :--- | :--- |
| `container`, `found_by` | the drawing, and how it was found: `id`, `attachment`, `file name`, `title`, `subject`, `conversation` or `model` |
| `key`, `value` | `revision` (sent, or said to be valid), `status` (`wip`, `shared`, `published`, `archived`) or `suitability` (such as `S2`) |
| `revision` | the revision it is about, or empty |
| `quote` | the sentence, word for word |
| `applies_from` | a start date in the sentence ("valid from 1 April") |
| `approver` | for approvals: `true` or `false` if the sender may or may not approve, `null` if not set |
| `read_by` | `rule` or `ai` |

The fixed rules read a sentence only if they understand every word of it. After the drawing, the revision, the status words and the date are taken out, only a short list of plain words may be left (the, is, has been, attached, hiermit, wurde …). The sentence needs a verb (a subject does not), and only one, and it may speak of one plan only. So these give nothing, and wait for you or for the model:

- wishes, plans, conditions, questions, hearsay, limits ("approved for tender", "bedingt freigegeben");
- other things ("the invoice is approved"), also in a conversation about one drawing;
- two drawings, unless the sentence is as plain as "A and B are approved"; two revisions; "C ersetzt B"; "the plan is invalid, here is rev C";
- past states ("rev C was a draft"), and "rev C is approved" without a drawing in a mail that also names another plan;
- everything below a heading or a line such as "Still open:", a line that goes on in a list ("… is approved" and then "- for tender only"), table rows, boxes to tick, struck-out words, sentences of more than 2,000 characters;
- a date that cannot be tied to the statement, and a date without a year that is more than 120 days from the mail.

In file names, a suitability code (`_S2_`) or paper size (`_A3`) is not taken for a revision, and names such as "Comments on …_P01.docx" give none.

A revision such as "rev 2" is written as in the hub's register ("P02") if only one fits.

### The optional model

The model runs on your own computer, for example in LM Studio or Ollama. Start its server first. Other addresses are refused, and no proxy is used. Models that Ollama runs on its own servers (names ending in `-cloud` or `:cloud`) are refused as well. It reads only conversations about drawings, and each mail once; interrupted runs go on where they stopped. After three failures in a row it stops; mails that failed are tried last in the next run. One answer may take five minutes. Of a long mail it gets the first sentences, up to 6,000 characters. It also writes a one-line summary and the labels topic, discipline and type into `briefs.jsonl`. With a newer or longer register, mails that were read already are not read again.

Expect mistakes. Everything a model read is marked "AI reading, check the mail", in the timeline and in the hub. Measured results: [test-results.md](test-results.md#5-mail-briefs).

### What the hub gets

`mail_context.jsonl` (schema `outlook_markdown.context/1`) is an extract for haparchida-aec-orchestrator 0.2.0 or newer, which shows it beside its own questions and decisions. It never becomes part of the registry. `--hub-dir` needs `--context`, because only drawings of the register are written. One JSON object per line; the first is a summary (`kind: "summary"`, `mails`, `statements`, `last_mail`), every other one a statement:

| Field | Meaning |
| :--- | :--- |
| `schema`, `kind` | `outlook_markdown.context/1`, `statement` |
| `id`, `mail_id` | statement ID; the mail's ID, which stands at the end of its note's file name |
| `sent`, `imported` | when the mail was sent (UTC, or empty), and when it was first read here |
| `applies_from`, `container`, `revision`, `key`, `value`, `approver`, `read_by` | as above |
| `from_role`, `to_roles` | roles from the settings; never names or addresses |

It holds no names, addresses, subjects, quotes or file names, because the hub can pass its data on to an AI assistant. Roles, status, suitability and revisions are written only in a known form; what does not fit, and drawings the register does not know, are left out and counted. The file may have 16 MB, which is what the hub reads. An example is in [examples/for_the_hub](../examples/for_the_hub).

---

## What is left out, and where it is reported

| Item | Shown by `convert` and `inspect` | In `problems.csv` |
| :--- | :--- | :--- |
| Deleted Items, Junk, Drafts, Outbox | counted | no |
| Meeting items, contacts, tasks, delivery and read reports | counted | no |
| Mails outside `--folder`, `--since`, `--until` | counted | no |
| Encrypted mails (S/MIME, PGP), damaged mails, mails over 64 MB of text | counted | yes |
| Attachments that cannot be read, or over 512 MB | counted | yes |
| A repaired or doubtful mail body, or another mail under a known `Message-ID` | counted as `warning` | yes |
| Notes or attachments that could not be written, notes that were left alone | counted | yes |
| `.msg` and `.emlx` files and file links in a folder | counted | yes |

A row stays in `problems.csv` until the item has been read without the problem.

### Reasons and warnings

| Value | Meaning |
| :--- | :--- |
| `not_saved` | an attachment could not be saved; the next run with `--attachments save` tries again |
| `not_written` | a note could not be written, for example because the file is locked |
| `note_left_alone` | a note is not stored as UTF-8 or its header cannot be read, so it was not changed |
| `unsupported_format` | a `.msg` or `.emlx` file, or a link to another file |
| `hidden_text`, `only_hidden_text` | the mail holds text the sender made invisible; or nothing else |
| `html_shorter_than_plain` | the formatted version held much less text than the plain one, so the plain one was used |
| `empty_body` | the mail has content, but no text was found in it |
| `damaged_html` | the formatted version could not be read in full |
| `rtf_unreadable`, `recipients_unreadable` | this part of a mail in a `.pst` or `.ost` file could not be read |
| `repaired_xml` | a damaged mail in an `.olm` file was repaired before reading |
| `too_many_parts` | the mail has more parts than the converter reads; the rest was left out |
| `same_id_other_content` | another mail with the same `Message-ID` but other content exists; both were kept |

---

## Limits and troubleshooting

- **Formats:** no `.msg` files, calendars, contacts, tasks or live mailboxes. An Apple Mail mailbox folder (`Name.mbox`) works; its `.emlx` files do not.
- **Layout:** tables become Markdown tables where they hold data; pictures in the text are not shown. Colours are lost, so "my answers in red" needs the original.
- **Attached mails** are listed as attachments and not converted themselves.
- **Times in `.olm` files** carry no time zone. They are read as UTC.
- **Dates and file names** depend on the time zone. Use the same `--timezone` on every computer.
- **One run at a time:** do not run two conversions into the same output folder at once.

| Message | Cause and help |
| :--- | :--- |
| `the file is protected by a password` | The converter does not open protected files. Export again without a password |
| `reading .pst and .ost files needs the optional library libpff` | `pip install libpff-python` |
| `access denied by the operating system` | macOS or Windows does not allow this program to read the file. Copy the exported file to a normal folder of yours. The converter does not try to get around the lock |
| `is inside a git repository` | Choose another output folder |
| `mails.jsonl is damaged` | Move that file away and convert your archives again. Existing notes are kept as they are |
| `belong to the same project` | With `--hub-dir`, put the output folder outside the project, or cde-json links every mail twice |
| `no local model server answers` | Start the server in LM Studio or Ollama, or give its address with `--llm-url` |
| `choose a model with --model` | The server offers several models; name one |
| `is not a registry of haparchida-aec-orchestrator` | `--context` needs `<project>/_orchestrator/registry.json`; run `sync` in the project first |
| `unknown time zone` on Windows | `pip install tzdata` |
| `The output cannot be written` | The disk is full or the folder is protected. On Windows also: a path is limited to 260 characters, and a note needs up to about 120 of them. Use a short output folder such as `C:\MailNotes` |
| The first run after a conversion is slow on a Mac | macOS checks every new file when it is opened for the first time |
