# The optional macro for classic Outlook on Windows

`OutlookToMarkdown.bas` is a VBA macro that saves the e-mails you select in classic Outlook as Markdown notes. You do not need it to convert an archive: the Python package in this repository does that without Outlook. Use the macro when you want to save a few e-mails while you work in Outlook.

> **Status: macro version 0.9.2, unchanged since 2026-12-15 apart from its folder.** It has **not yet been run in Outlook on Windows**. Run `OMD_SelfTest` first and please report any issues.

| Macro | What it does |
|---|---|
| `ExportSelectedMailsToMarkdown` | saves the selected e-mails, one note each |
| `SetExportFolder` | changes the export folder |
| `OMD_SelfTest` | checks the helper functions; run it before the first export |

**Same notes as the converter.** The macro and the Python package write the same file name, the same ten front-matter fields and the same 8-character ID, so a mail saved by both can be recognised. Three differences: the macro sorts the notes into one sub-folder per category, it uses Outlook's plain-text body, and it writes no `_library/` and no "Linked mails" section.

It is read-only on Outlook: it never alters, moves, tags or deletes mail, never copies attachments (it lists names and sizes), makes no network calls, and refuses export folders inside a Git repository. It needs no add-ins; it uses only COM objects that come with Windows (`Scripting.FileSystemObject`, `ADODB.Stream`).

**Requirements:** classic Outlook for Windows (Microsoft 365, Outlook 2016–2024), with macros permitted in the Trust Center. The new Outlook for Windows and Outlook for Mac do not run VBA macros.

---

## 1. Install

1. Download [`OutlookToMarkdown.bas`](OutlookToMarkdown.bas) using GitHub's **Download raw file** button. Keep its Windows CRLF line endings intact (`.gitattributes` preserves them automatically).
2. In Outlook: *File → Options → Trust Center → Trust Center Settings → Macro Settings*. Enable macros according to your organization's policy (or sign the VBA project with `SelfCert.exe`).
3. Press `Alt+F11` to open the VBA Editor, then *File → Import File…* and select `OutlookToMarkdown.bas`.
4. Run *Debug → Compile Project* (must finish with no error), then save (`Ctrl+S`).
5. Press `Alt+F8`, select `OMD_SelfTest`, and click **Run**. With the default categories, the first line must read `Self-test 0.9.2: 35 passed, 0 failed.` The list below it may be cut off, because Outlook limits the length of a message box.
6. *(Optional)* Add a toolbar shortcut via *File → Options → Quick Access Toolbar → Choose commands from: Macros → `ExportSelectedMailsToMarkdown`*.

## 2. Export Emails

1. Select one or more emails in Outlook.
2. Run `ExportSelectedMailsToMarkdown` (`Alt+F8` or toolbar button).
3. On first run, confirm or choose an export folder (defaults to `%USERPROFILE%\Downloads\Outlook_Markdown\`; remembered per Windows user).
4. Enter the category number from the menu. Notes are written to `<export_folder>\<category>\`.

To change the export folder, the categories or how quoted replies are cut, edit the `CONFIG` block at the top of the module; every setting is described [below](#configuration-config-block-at-top-of-module).

## 3. Uninstall

1. Open the VBA Editor (`Alt+F11`), right-click `OutlookToMarkdown` → **Remove…** → **No**.
2. *(Optional)* Remove the saved export path at `HKEY_CURRENT_USER\Software\VB and VBA Program Settings\OutlookToMarkdown`.

---

## Configuration (`CONFIG` block at top of module)

| Setting | Default | Description |
| :--- | :--- | :--- |
| `EXPORT_ROOT` | `""` | `""` prompts once and remembers; or set a fixed path like `"D:\Notes\Mail\"`. |
| `CategoryTable()` | `personal`, `work`, `project_a`, `project_b`, `uncategorized` | Menu categories (sub-folders and tags). Letters, digits, `_`, `-` only. |
| `CUT_QUOTED_HISTORY` | `True` | Trim quoted earlier replies (`False` keeps the entire plain-text body). |
| `OVERWRITE_EXISTING` | `False` | `True` overwrites already-exported notes instead of skipping them. |
| `ADD_SUMMARY_FIELDS` | `True` | Include empty `summary` and `action_items` YAML fields. |
| `INCLUDE_INLINE` | `False` | `True` includes signature logos/inline images in `attachments`. |
| `SUBJECT_MAX` | `80` | Max subject characters in exported filenames. |
| `CONFIRM_ABOVE` | `200` | Prompt for confirmation above this many selected items. |

**Body and quoted history (`CUT_QUOTED_HISTORY = True`):** line endings become LF, tabs and spaces are tidied, and quoted earlier e-mails are cut from `-----Original Message-----` or from a `From:` / `Von:` line that is followed within 4 lines by `Sent:`, `Gesendet:`, `Date:` or `Datum:`. A plain forward with no new text above the quote is kept completely.

---

## Limits & Troubleshooting

- **Mail items only:** meeting requests, tasks, and delivery receipts are skipped and counted in the summary dialog.
- **Encrypted / IRM mail:** S/MIME or IRM-protected messages cannot be read by VBA and are logged in `_errors.log`.
- **Collapsed conversations:** expand threads before selecting so Outlook passes every message in the selection.
- **Plain text body:** rich HTML layout and embedded tables/images are not converted to Markdown tables.
- **Changing a mail's category:** exporting a mail again under another category creates a second note in the new category folder. Delete the old note first.

| Symptom | Cause & Fix |
| :--- | :--- |
| Import errors or code collapses onto one line | CRLF line endings were converted to LF. Re-download with **Download raw file**. |
| `Ambiguous name detected` | An older module defines the same macro names. Remove the duplicate module in `Alt+F11`. |
| `This folder is inside a git repository` | Pick a local non-Git folder via `SetExportFolder`. |
| `Failed > 0` after export | Inspect `_errors.log` in your export folder (timestamp, stage, error code, subject). |
| Macros do not run | Check Outlook Trust Center macro settings or sign the module with `SelfCert.exe`. |

When you change the module, keep it plain ASCII with Windows line endings (CRLF).
