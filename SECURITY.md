# Security & Privacy Policy

## Scope
`haparchida-outlook-markdown` runs on your own computer. The converter reads exported mail archives and writes Markdown, JSON and CSV files; the optional macro runs inside classic Outlook for Windows. Both store no credentials and make no network calls, with one exception that is off by default: `brief --llm` sends the text of mails to a language-model server on the same computer. Only loopback addresses are accepted, without proxy or redirect.

Mail archives are treated as untrusted input:
- password-protected and encrypted files are refused, and access denied by the operating system is not worked around;
- nothing is unpacked under a name taken from the archive; XML with entity declarations is refused; mails and attachments have size limits;
- text that a sender made invisible is kept out of the notes and reported;
- pictures from the web and code blocks for note apps in a mail's text are written as plain text, so opening a note does not load or run them;
- cells that a spreadsheet could run as a formula are defused in the CSV files;
- a mail that gives orders to the language model can at most change a reading about a drawing, its summary or its labels: the model has no tools, its answers are checked against the sentence, and every reading is marked "AI reading";
- what `brief --hub-dir` writes for the orchestrator holds no names, addresses, subjects or mail text;
- output folders inside a Git repository are refused.

Saved attachments (`--attachments save`) are copied unchanged and are **not** scanned for malware. `.pst` and `.ost` files are parsed by the external library libpff; keep it up to date.

## Reporting a Vulnerability or Privacy Issue
If you discover a security bug, unintended data exposure, or unsafe file handling:

1. **Do not** open a public issue that contains personal or company e-mail.
2. Report privately via **GitHub Security Advisories** (*Security → Advisories → Report a vulnerability*).
3. Include the version, your operating system, the archive type and steps to reproduce with invented mails. The output of `inspect` shows counts only and is safe to share; `problems.csv` contains folder names.

## User Responsibility
Notes and records contain personal data from your mailbox. Never write them into a Git repository, a shared network drive or a public cloud folder, and delete them when you no longer need them.
