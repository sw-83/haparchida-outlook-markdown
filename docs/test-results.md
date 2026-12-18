# haparchida-outlook-markdown: test results

What was run, on what, and with which result. The inputs other than the invented mails in `tests/` are not part of this repository.

- **Date:** 2026-12-16
- **Version:** `haparchida-outlook-markdown` 0.11.0
- **Environment:** macOS 27.2 on an Apple Mac; Python 3.13.11 with libpff-python 20261030, and Python 3.10 without it

## 1. Automated tests

`python -m unittest`: 282 of 282 passed on both Python versions, in about 45 seconds.

## 2. Public sample archives

| File | From | Mails read | Other items |
| :--- | :--- | ---: | :--- |
| `Outlook.pst` | Aspose.Email-for-.NET | 14 | 2 meeting items, 1 contact |
| `SampleOstFile.ost` | Aspose.Email-for-.NET | 80 | 11 meeting items, 1 report |
| `SampleOLM.olm` | Aspose.Email-for-.NET | 22 | none |
| `outlook_example.olm` | OLMReader | 7 | none |
| `dist-list.pst` | java-libpst | 0 | 2 meeting items, 2 contacts |
| `PersonalStorage.pst` | Aspose.Email-for-.NET | 0 | none (empty) |
| `passworded.pst` | java-libpst | refused | protected by a password |
| `passwordprotectedPST.pst` | Aspose.Email-for-.NET | refused | protected by a password |

Converted together with `--include-discarded --attachments save`: 123 mails read, 108 notes, 15 duplicates merged, 98 conversations, 1 mail known only from a quote, 107 chunks, 138 links, no unreadable item, 12 attachment files saved. A second run wrote no note. `audit` found no problem. The projects and their licenses are named in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

## 3. Volume and reply links

20,000 invented mails with known reply links, as one `.mbox` file (37 MB). 400 mails were left out on purpose. One in five replies had no reply header, only the quoted text.

| Links | Expected | Result |
| :--- | ---: | :--- |
| Reply or forward with a header | 9,970 | 9,970 correct |
| Reply or forward with quoted text only | 2,556 | 2,556 correct |
| First mail of a conversation | 6,846 | 6,846 without a link, as expected |
| Answered mail missing from the archive | 228 | 153 without a link, 75 linked to the nearest earlier mail and marked |

The first run took 22 seconds and 0.6 GB of memory. The first repetition took 93 seconds and 0.7 GB, because macOS checks every new file when it is first opened; reading fresh copies of the same notes with `cat` was slow in the same way. Later repetitions took 22 seconds (measured with 0.10.0). Invented mails are more regular than real ones, so real results will be less clean.

## 4. In the haparchida series

Six invented mails, written as an `.olm` file, were converted for a test project with the CDE register of the **Duplex Apartment** dataset (BSI (2020) "Duplex Apartment Test Files," buildingSMART International, CC BY 4.0, <https://github.com/buildingsmart-community/Community-Sample-Test-Files>).

| Notes in `raw/mail` | `haparchida-aec-orchestrator sync` | Open questions |
| :--- | ---: | ---: |
| with `--hub-dir` (3 notes that name a container) | 3 linked | 0 |
| all 6 notes copied by hand | 3 linked | 3 |

`haparchida-cde-json convert --link-workspace` linked the same three mails. With the output folder inside the project it linked each of them twice, which is why `--hub-dir` refuses that combination.

---

## 5. Mail briefs

All mails are invented, so real results will be less clean.

**Fixed rules and local model.** 60 short mails in German and English with 35 known statements, almost all of them without a drawing ID ("section B-B revision D no longer applies"). In 32 of the mails there is nothing to find. They were written before the last changes to the rules and not used for tuning. The register had 22 drawings with titles in one of the two languages.

| With `gpt-oss-20b` in LM Studio | Statements |
| :--- | ---: |
| found | 24 of 35 (8 by the fixed rules, 16 by the model) |
| missed | 11 |
| wrong | 1 |
| further right statements, not on the list | 4 |

The wrong one was a status: "The ground floor ventilation was sent back with twelve remarks" was read as "shared". No statement was given to the wrong drawing. The model was given 56 mails and took 364 seconds, about 7 seconds each, on an Apple laptop. For 2 of them it gave no usable answer; such mails are tried again in the next run. Other models and real mails will give other results.

**Traps.** 273 sentences such as "Rev C gets approved on Friday", "Index C wurde versehentlich freigegeben" or "The invoice of March is approved": the fixed rules read nothing from any of them. The sentences are in `tests/data/left_to_people.txt`.

**Volume.** 20,000 mails and a register of 2,000 drawings, fixed rules only: 2.6 seconds and 0.4 GB, 6,714 statements about 1,937 drawings. The repetition took 14 seconds, again because of the first reading of new files.

**With the hub.** On the Duplex project of section 4, `haparchida-aec-orchestrator` 0.2.0 gave the same registry, events, status page and 108 questions, byte for byte, with and without `mail_context.jsonl`. In a second, invented project a newer mail said something else than the decision: the hub showed one hint and no new question, and the hint was gone after the question was answered again. All four combinations of hub 0.1.0 and 0.2.0 with this tool in version 0.10.0 and 0.11.0 worked.

---

## 6. Earlier test of the macro's note format (2026-12-11 and 2026-12-12)

This part was recorded for version 0.9.1 and is unchanged. It is about the macro, which needs Outlook for Windows.

### What was not tested

The macro itself (`ExportSelectedMailsToMarkdown`, `SetExportFolder`, `OMD_SelfTest`) needs Outlook for Windows and was **not run** in this test. No real e-mail was exported or read.

### What was tested

#### The macro file

The `.bas` module was read as text. The three public entry points `ExportSelectedMailsToMarkdown`, `SetExportFolder` and `OMD_SelfTest` are present. The writer saves UTF-8 without a byte-order mark, and `OMD_SelfTest` checks this.

#### The note format

Four e-mail notes were written by hand for the test, in the documented front-matter format, about the **Duplex Apartment** dataset (BSI (2020) "Duplex Apartment Test Files," buildingSMART International, CC BY 4.0, <https://github.com/buildingsmart-community/Community-Sample-Test-Files>). Sender names are placeholders. Together with the synthetic example note of this repository, that made five notes:

| Note | Refers to the project by |
| :--- | :--- |
| example note (meeting minutes) | nothing (not project related) |
| drawing P02 issued for comment | the ISO 19650 container ID in the subject |
| drawing status question | the ISO 19650 container ID in the subject |
| handover of the fridge documents | two attachment file names (product documents) |
| model check issues | the topic of a BCF file, without an ID |

All five notes have the same front-matter keys in the same order as the example note: `subject`, `from`, `date`, `time`, `category`, `thread`, `attachments`, `tags`, `summary`, `action_items`.

#### Linking the notes to the project

The notes were placed in the project folder of `haparchida-aec-orchestrator` (`raw/mail`), next to the outputs of the other converters.

| Reader | Notes linked | How |
| :--- | ---: | :--- |
| `haparchida-cde-json convert --link-workspace` | 3 of 5 | two by the container ID in the subject; the handover note to two document containers by its attachment file names |
| `haparchida-aec-orchestrator sync` | 2 of 5 | by the container ID in the subject (the hub reads attachment names only when they are container IDs) |

The note without a project reference and the BCF note stayed unlinked, as expected. The hub's monitor asks the user about each unlinked note ("Which container does this e-mail note belong to?").

### Limits

- The macro was not run, so the export itself (Outlook folders, encodings of real messages, attachments, deduplication by message ID) is not covered by this run. The macro's own `OMD_SelfTest` is meant to cover part of it in Outlook; it has not been run yet.
- Four hand-written notes are a small sample.
