# Tested and not tested

This page says what was checked in `haparchida-outlook-markdown` 0.11.0 and what was not. The tool supports local, documented project correspondence. It makes **no claim of conformance** with any standard, law or regulation. Numbers and dates are in [test-results.md](test-results.md).

## Tested

| What | How | Result |
| :--- | :--- | :--- |
| The converter | 282 automated tests with invented mails, on Python 3.10 (without libpff) and 3.13 (with libpff), macOS | all passed |
| The same mail from four sources | one invented mail as `.eml`, `.mbox`, `.olm` and from a stand-in for the `.pst` library | same file name, same note, same attachment hash |
| Same format as the macro | the note is compared byte for byte with the macro's example note, which was written by hand in the documented format | identical |
| Real archive files | six small public sample archives (`.pst`, `.ost`, `.olm`) | 123 mails read, 108 notes, 15 duplicates merged |
| Protected files | two public password-protected `.pst` files | refused |
| Volume and reply links | 20,000 invented mails with known links, 400 of them left out on purpose | no wrong link that is not marked as such |
| Safety | output in a Git repository, hostile file names, XML entities, oversized items, text that imitates the note format, spreadsheet formulas, mail text with web pictures or scripts for note apps | refused or made harmless |
| Your own text | notes edited by hand, then a new run, a lost or damaged library, `--overwrite`, Windows line ends, a locked folder | kept; with `--overwrite` only the header fields, as documented |
| Speed on hostile mails | inputs of 300 KB made to be slow, such as 60,000 open tags | time grows in step with the size |
| Use in the series | invented mails through `haparchida-aec-orchestrator` and `haparchida-cde-json` | linked as expected |
| Mail briefs: fixed rules | 273 trap sentences in German and English (wishes, plans, conditions, hearsay, other things than drawings) | nothing is read from any of them |
| Mail briefs: local model | 60 invented mails with known answers that were not used for tuning, with `gpt-oss-20b` in LM Studio | 24 of 35 statements found, 11 missed, 1 wrong (a status); no drawing matched wrongly |
| Mail briefs in the hub | joint run with haparchida-aec-orchestrator 0.2.0, old and new versions of both in all four combinations, and the Duplex test project | the hub's registry, questions and their number do not change |
| Privacy of the hub file | planted names, addresses, phone numbers, subjects and quotes, also as roles | none of them in `mail_context.jsonl` |

## Not tested

| What | Why it matters |
| :--- | :--- |
| **Real mailboxes** | The public samples are small and old (2006 to 2018). Compare a few notes with the originals, and look at `problems.csv`. |
| Mail briefs on real mails | Nobody has counted yet how many statements and hints are right and useful in a real project. Invented sentences are clearer than real ones. |
| Other models | Only one local model was measured. Others can be better or worse. |
| Windows and Linux | The code avoids system-specific parts, and file names follow the Windows rules, but nobody has run it there yet. |
| `.pst` and `.ost` files of several gigabytes | Speed and memory were measured with `.mbox` only. |
| `.olm` files from current versions of Outlook for Mac | Microsoft publishes no description of the format. The reader follows sample archives. |
| S/MIME or IRM-protected mails in `.pst` files | They should be listed as encrypted; only invented cases were tried. |
| **The macro in Outlook** | It was written on macOS and has never been run in Outlook for Windows. `OMD_SelfTest` has not been run either. |

## Limits

- Hidden text is found by size, `display:none`, visibility, opacity, white text on a white ground, text moved off the page, simple style classes and Word's hidden font. Other tricks, such as light grey or half-transparent text, clipped or scaled boxes and text behind a picture, are not recognised. Struck-out text stays in the note as `~~text~~`.
- Own and quoted text are separated by rules. Unusual mail programs or languages can defeat them; the complete quoted parts stay in the record, and `--full-body` keeps everything in the note.
- A conversation is linked as well as the mails' identifiers allow. Links found only by quoted text are marked `quoted_text`.
- Notes are ordinary text files that anyone with access can edit. They are working copies, not evidence or an archive. Keep the exported file.
- Notes and records hold personal data. You remain responsible for data protection and for your organization's rules.
