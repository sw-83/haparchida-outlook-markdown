# Tested and not tested

This page says what was checked in `haparchida-outlook-markdown` 0.9.2 and what was not. The macro supports local, documented project correspondence. It makes **no claim of conformance** with any standard, law or regulation.

## Tested

| What | How | Result |
| :--- | :--- | :--- |
| The module file | Read as text: plain ASCII, Windows line endings (CRLF), the three public macros are present, no personal paths | passed |
| Helper logic (file names, CRC-32, YAML values, category and subject handling) | 22 cases on a Python copy of the helper functions, outside Outlook (2026-12-02, version 0.9.0; the copy is not included in this repository) | 22 of 22 passed |
| The note format | Four notes written by hand in the documented format, plus the example note, read by two other tools of the series | `haparchida-cde-json` linked 3 of 5 notes, `haparchida-aec-orchestrator` 2 of 5; details in [test-results.md](test-results.md) |

## Not tested

| What | Why it matters |
| :--- | :--- |
| **The macro itself in Outlook** | It was written on macOS and has never been run in Outlook for Windows. Run the built-in `OMD_SelfTest` first, then export one unimportant e-mail. |
| `OMD_SelfTest` | Written, but not run yet. It needs Outlook for Windows too. |
| Real e-mails | Encodings, attachments and duplicate detection were not checked on real messages. |
| Outlook 2016 to 2024, encrypted or IRM-protected mail, collapsed conversations | The behaviour described in [reference.md](reference.md) follows from the code and has not been observed. |

## Limits

- It needs classic Outlook on Windows. The new Outlook, Outlook for Mac and Outlook on the web do not run VBA macros.
- It lists attachments by name and size and does not copy them.
- The notes are ordinary text files that anyone with access can edit. They are working copies, not evidence or an archive.
- Notes contain names and e-mail addresses. The macro refuses export folders inside a Git repository, but you remain responsible for data protection and for your organization's rules.
