Attribute VB_Name = "OutlookToMarkdown"
'==============================================================================
' OUTLOOK TO MARKDOWN  -  save selected Outlook mails as Markdown notes
'------------------------------------------------------------------------------
' Saves each selected mail as one Markdown (.md) file with a YAML header
' (front matter), ready for Obsidian or any other Markdown notes app, and easy
' for AI tools to read:
'
'   <export folder>\<category>\yyyymmdd_hhnnss_<subject>_<id>.md
'
' The macro only READS Outlook. It never changes, moves or deletes mail, and
' it never copies attachments: it lists their names and sizes.
'
' Entry points (Alt+F8, or a Quick Access Toolbar button):
'   ExportSelectedMailsToMarkdown   save the selected mails
'   SetExportFolder                 change the export folder
'   OMD_SelfTest                    check the helper functions on this PC
'
' Keep this file plain ASCII: characters such as umlauts get lost when a .bas
' file passes through git or another editor. Write them as ChrW() codes,
' e.g. ChrW(228) for a-umlaut, ChrW(252) for u-umlaut.
'
' Version 0.9.1 - SPDX-License-Identifier: MIT - see LICENSE and README.md
'==============================================================================
Option Explicit

'============================== CONFIG (edit here) =============================

' Export folder. Leave "" to be asked on first use (suggestion:
' <your profile>\Downloads\Outlook_Markdown). The answer is remembered for your
' Windows user; change it later with SetExportFolder.
' The macro refuses any folder inside a git repository.
Private Const EXPORT_ROOT As String = ""

' True  = keep only the new text of a reply or forward: the body is cut at the
'         first quoted earlier mail ("From:/Sent:" or "Von:/Gesendet:" block,
'         or an "-----Original Message-----" line).
' False = keep the complete body.
Private Const CUT_QUOTED_HISTORY As Boolean = True

' False = a mail that was exported before is skipped, so notes you edited by
'         hand (summary, action_items) are never overwritten.
' True  = export it again and overwrite the file.
Private Const OVERWRITE_EXISTING As Boolean = False

' True = add empty "summary" and "action_items" fields for you or an AI tool
' to fill in.
Private Const ADD_SUMMARY_FIELDS As Boolean = True

' False = leave signature logos and other inline pictures out of the
' attachment list.
Private Const INCLUDE_INLINE As Boolean = False

' Maximum length of the subject part of the file name.
Private Const SUBJECT_MAX As Long = 80

' Ask for confirmation when more items than this are selected.
Private Const CONFIRM_ABOVE As Long = 200

'======================== END OF CONFIG (settings) =============================

Private Const MACRO_VERSION As String = "0.9.1"
Private Const APP_TITLE As String = "Outlook to Markdown"
Private Const APP_KEY As String = "OutlookToMarkdown"
Private Const MAX_PATH_LEN As Long = 240
Private Const OL_MAIL As Long = 43
Private Const OL_BY_VALUE As Long = 1

' MAPI properties read through PropertyAccessor
Private Const PR_INTERNET_MESSAGE_ID As String = "http://schemas.microsoft.com/mapi/proptag/0x1035001F"
Private Const PR_ATTACH_CONTENT_ID As String = "http://schemas.microsoft.com/mapi/proptag/0x3712001F"
Private Const PR_ATTACHMENT_HIDDEN As String = "http://schemas.microsoft.com/mapi/proptag/0x7FFE000B"

' Run state
Private gFso As Object
Private gRoot As String
Private gSaved As Long
Private gExisting As Long
Private gNotMail As Long
Private gFailed As Long

'======================= CONFIG (categories, edit here) ========================

' Categories for the menu, in menu order (1, 2, 3 ...). Each one becomes a
' sub-folder of the export folder and a tag. Add, remove or rename lines
' freely: letters, digits, "_" and "-" only. Keep the comma and underscore at
' the end of every line but the last.
Private Function CategoryTable() As Variant
    CategoryTable = Array( _
        "personal", _
        "work", _
        "project_a", _
        "project_b", _
        "uncategorized")
End Function

'=========================== END OF CONFIG =====================================


'==============================================================================
' ENTRY POINTS
'==============================================================================

' Save the selected mails as Markdown files.
Public Sub ExportSelectedMailsToMarkdown()
    Dim sel As Object, it As Object, cat As String, folder As String, msg As String

    On Error GoTo ErrHandler

    If Application.ActiveExplorer Is Nothing Then
        MsgBox "Open a mail folder and select the mails first.", vbExclamation, APP_TITLE
        Exit Sub
    End If
    Set sel = Application.ActiveExplorer.Selection
    If sel.Count = 0 Then
        MsgBox "No mail selected.", vbExclamation, APP_TITLE
        Exit Sub
    End If
    If sel.Count > CONFIRM_ABOVE Then
        If MsgBox(sel.Count & " items are selected. Export them all?", _
                  vbQuestion + vbYesNo, APP_TITLE) <> vbYes Then Exit Sub
    End If

    If Not PrepareRoot() Then Exit Sub
    If Not ChooseCategory(cat) Then Exit Sub
    folder = gRoot & cat & "\"
    If Not EnsureFolder(folder) Then
        MsgBox "Cannot create the folder:" & vbCrLf & folder, vbCritical, APP_TITLE
        Exit Sub
    End If

    gSaved = 0: gExisting = 0: gNotMail = 0: gFailed = 0
    For Each it In sel
        If SafeLong(it, "Class", 0) = OL_MAIL Then
            ExportOne it, cat, folder
        Else
            gNotMail = gNotMail + 1          ' meetings, tasks, reports ...
        End If
    Next it

    msg = "Saved: " & gSaved & vbCrLf & _
          "Exported before, kept as they are: " & gExisting & vbCrLf & _
          "Not a mail, skipped: " & gNotMail & vbCrLf & _
          "Failed: " & gFailed
    If gFailed > 0 Then msg = msg & vbCrLf & "(details in " & gRoot & "_errors.log)"
    msg = msg & vbCrLf & vbCrLf & "Folder: " & folder
    MsgBox msg, IIf(gFailed = 0, vbInformation, vbExclamation), APP_TITLE
    Exit Sub

ErrHandler:
    MsgBox "The export stopped: " & Err.Description, vbCritical, APP_TITLE
End Sub

' Change the export folder.
Public Sub SetExportFolder()
    Dim r As String
    If Len(EXPORT_ROOT) > 0 Then
        MsgBox "The export folder is fixed in the CONFIG block of this module (EXPORT_ROOT):" & _
               vbCrLf & EXPORT_ROOT, vbInformation, APP_TITLE
        Exit Sub
    End If
    Set gFso = CreateObject("Scripting.FileSystemObject")
    r = AskRoot(GetSetting(APP_KEY, "Settings", "ExportRoot", DefaultRoot()))
    If Len(r) = 0 Then Exit Sub
    If Not ValidateRoot(r) Then Exit Sub
    SaveSetting APP_KEY, "Settings", "ExportRoot", r
    MsgBox "Export folder:" & vbCrLf & r, vbInformation, APP_TITLE
End Sub

' Check the helper functions on this PC. Every line should say PASS.
Public Sub OMD_SelfTest()
    Dim report As String, passed As Long, failed As Long
    Dim parts As Variant, ok As Boolean, tbl As Variant, i As Long
    Dim tmp As String, back As String, st As Object, bytes() As Byte, fname As String

    Set gFso = CreateObject("Scripting.FileSystemObject")

    Check report, passed, failed, "CRC-32 test vector", Crc32Hex("123456789") = "cbf43926"
    Check report, passed, failed, "CRC-32 of empty text", Crc32Hex("") = "00000000"
    Check report, passed, failed, "JSON escaping", _
        JsonStr("a""b\c" & vbLf & vbTab) = """a\""b\\c\n\t"""
    Check report, passed, failed, "JSON keeps umlauts", _
        JsonStr("Pl" & ChrW(228) & "ne") = """Pl" & ChrW(228) & "ne"""

    Check report, passed, failed, "File name: colons and slashes", _
        SafeFilePart("RE: Meeting: A/B?", 60) = "RE_ Meeting_ A_B_"
    Check report, passed, failed, "File name: line break and tab", _
        SafeFilePart("Plan" & vbCrLf & "A" & vbTab & "B", 60) = "Plan A B"
    Check report, passed, failed, "File name: empty subject", SafeFilePart("  ...  ", 60) = "no_subject"
    Check report, passed, failed, "File name: trailing dot", SafeFilePart("Plan.", 60) = "Plan"
    Check report, passed, failed, "File name: length limit", Len(SafeFilePart(String$(200, "x"), 60)) = 60
    fname = BuildFileName(DateSerial(2026, 1, 15) + TimeSerial(10, 30, 0), String$(300, "x"), "1a2b3c4d", 200)
    Check report, passed, failed, "File name: date, time and id", _
        (Left$(fname, 16) = "20260115_103000_") And (Right$(fname, 12) = "_1a2b3c4d.md")
    Check report, passed, failed, "File name: path stays short", 200 + Len(fname) <= MAX_PATH_LEN

    Check report, passed, failed, "Tag from category", TagSafe("Project A & B") = "Project_A_B"
    Check report, passed, failed, "Numeric tag gets a letter", TagSafe("2026") = "t2026"
    parts = SplitCategories("Project A; Invoice,  Site ")
    ok = (UBound(parts) = 2)
    If ok Then ok = (parts(0) = "Project A") And (parts(1) = "Invoice") And (parts(2) = "Site")
    Check report, passed, failed, "Outlook categories split", ok
    Check report, passed, failed, "No Outlook categories", UBound(SplitCategories("")) = -1

    Check report, passed, failed, "Thread: reply prefixes", StripReplyPrefixes("AW: WG: Re: Plan A") = "Plan A"
    Check report, passed, failed, "Thread: repeated prefix", StripReplyPrefixes("AW:AW: Plan") = "Plan"
    Check report, passed, failed, "Thread: Fwd", StripReplyPrefixes("Fwd: Offer") = "Offer"
    Check report, passed, failed, "Thread: colon inside the subject", _
        StripReplyPrefixes("Software: update") = "Software: update"
    Check report, passed, failed, "Thread: word starting with Re", _
        StripReplyPrefixes("Rework: plan") = "Rework: plan"

    Check report, passed, failed, "Body: line breaks and blank lines", _
        CleanBody("a" & vbCrLf & vbCrLf & vbCrLf & vbCrLf & "b  ") = "a" & vbLf & vbLf & "b"
    Check report, passed, failed, "Quote cut: English header", _
        CutQuotedHistory("Thanks." & vbLf & vbLf & String$(32, "_") & vbLf & "From: A" & vbLf & _
                         "Sent: Monday" & vbLf & "To: B" & vbLf & vbLf & "Old text") = "Thanks."
    Check report, passed, failed, "Quote cut: German header", _
        CutQuotedHistory("Danke." & vbLf & "Von: A" & vbLf & "Gesendet: Montag" & vbLf & "Alt") = "Danke."
    Check report, passed, failed, "Quote cut: Original Message line", _
        CutQuotedHistory("OK." & vbLf & "-----Original Message-----" & vbLf & "Old") = "OK."
    Check report, passed, failed, "Quote cut: 'Von:' in normal text is kept", _
        CutQuotedHistory("Hello," & vbLf & "Von: 3 plans, 2 are ready." & vbLf & "More text") = _
        "Hello," & vbLf & "Von: 3 plans, 2 are ready." & vbLf & "More text"
    Check report, passed, failed, "Quote cut: a pure forward is kept", _
        CutQuotedHistory("From: A" & vbLf & "Sent: Monday" & vbLf & "Text") = _
        "From: A" & vbLf & "Sent: Monday" & vbLf & "Text"

    tbl = CategoryTable()
    For i = LBound(tbl) To UBound(tbl)
        Check report, passed, failed, "Category name '" & tbl(i) & "'", SafeFolderName(CStr(tbl(i))) = tbl(i)
    Next i

    ' UTF-8 round trip, written without BOM
    tmp = Environ$("TEMP") & "\omd_selftest_" & Format$(Now, "hhnnss") & ".txt"
    WriteUtf8 tmp, "Gr" & ChrW(252) & ChrW(223) & "e" & vbLf
    back = ReadUtf8(tmp)
    Check report, passed, failed, "UTF-8 round trip", back = "Gr" & ChrW(252) & ChrW(223) & "e" & vbLf
    Set st = CreateObject("ADODB.Stream")
    st.Type = 1: st.Open: st.LoadFromFile tmp
    bytes = st.Read(3): st.Close
    Check report, passed, failed, "No UTF-8 BOM", Not (bytes(0) = &HEF And bytes(1) = &HBB And bytes(2) = &HBF)
    Check report, passed, failed, "UTF-8 empty file", EmptyFileRoundTrip(tmp)
    Check report, passed, failed, "Reserved folder name guarded", SafeFolderName("CON") = "CON_"
    On Error Resume Next
    gFso.DeleteFile tmp
    On Error GoTo 0

    MsgBox "Self-test " & MACRO_VERSION & ": " & passed & " passed, " & failed & " failed." & _
           vbCrLf & vbCrLf & report, IIf(failed = 0, vbInformation, vbExclamation), APP_TITLE
End Sub


'==============================================================================
' EXPORT OF ONE MAIL
'==============================================================================

' Write one mail. Errors are counted and logged; the export goes on.
Private Sub ExportOne(ByVal mail As Object, ByVal cat As String, ByVal folder As String)
    Dim stage As String, subj As String, received As Date, key As String
    Dim fullPath As String, body As String

    On Error GoTo ErrHandler

    stage = "read"
    subj = SafeText(mail, "Subject")
    received = MailTime(mail)
    ' Stable id: the Message-ID (the same in every mailbox), else the EntryID.
    key = PropText(mail, PR_INTERNET_MESSAGE_ID)
    If Len(key) = 0 Then key = SafeText(mail, "EntryID")

    stage = "file name"
    fullPath = folder & BuildFileName(received, subj, Crc32Hex(key), Len(folder))
    If gFso.FileExists(fullPath) And Not OVERWRITE_EXISTING Then
        gExisting = gExisting + 1
        Exit Sub
    End If

    stage = "body"
    body = CleanBody(CStr(mail.Body))      ' direct access: an unreadable mail counts as failed
    If CUT_QUOTED_HISTORY Then body = CutQuotedHistory(body)

    stage = "write"
    WriteUtf8 fullPath, BuildMarkdown(mail, subj, received, cat, body)
    gSaved = gSaved + 1
    Exit Sub

ErrHandler:
    gFailed = gFailed + 1
    LogError stage, Err.Number, Err.Description, subj
End Sub

' Received time; for drafts and unsent mails the sent or creation time.
Private Function MailTime(ByVal mail As Object) As Date
    MailTime = SafeDate(mail, "ReceivedTime")
    If MailTime = 0 Then MailTime = SafeDate(mail, "SentOn")
    If MailTime = 0 Then MailTime = SafeDate(mail, "CreationTime")
    If MailTime = 0 Then MailTime = Now
End Function

' yyyymmdd_hhnnss_<subject>_<id>.md, short enough for Windows paths.
Private Function BuildFileName(ByVal received As Date, ByVal subj As String, _
                               ByVal id As String, ByVal folderLen As Long) As String
    Dim stamp As String, maxSubj As Long
    stamp = Format$(received, "yyyymmdd_hhnnss")
    maxSubj = MAX_PATH_LEN - folderLen - Len(stamp) - Len(id) - 5     ' two "_" and ".md"
    If maxSubj > SUBJECT_MAX Then maxSubj = SUBJECT_MAX
    If maxSubj < 10 Then maxSubj = 10
    BuildFileName = stamp & "_" & SafeFilePart(subj, maxSubj) & "_" & id & ".md"
End Function

' Front matter (every value a JSON literal, which is also valid YAML) and body.
Private Function BuildMarkdown(ByVal mail As Object, ByVal subj As String, ByVal received As Date, _
                               ByVal cat As String, ByVal body As String) As String
    Dim fm As String, tags As Collection, cats As Variant, i As Long, thread As String, title As String

    Set tags = New Collection
    AddTag tags, "outlook"
    AddTag tags, cat
    AddTag tags, "y" & Format$(received, "yyyy")
    AddTag tags, Format$(received, "yyyy") & "-Q" & DatePart("q", received)
    cats = SplitCategories(SafeText(mail, "Categories"))
    For i = LBound(cats) To UBound(cats)
        AddTag tags, CStr(cats(i))
    Next i

    thread = ThreadName(mail, subj)
    title = OneLine(subj)
    If Len(title) = 0 Then title = "(no subject)"

    fm = "---" & vbLf
    fm = fm & "subject: " & JsonStr(subj) & vbLf
    fm = fm & "from: " & JsonStr(SafeText(mail, "SenderName")) & vbLf
    fm = fm & "date: " & JsonStr(Format$(received, "yyyy-mm-dd")) & vbLf
    fm = fm & "time: " & JsonStr(Format$(received, "hh:nn")) & vbLf
    fm = fm & "category: " & JsonStr(cat) & vbLf
    fm = fm & "thread: " & JsonStr("[[" & thread & "]]") & vbLf
    fm = fm & "attachments: " & AttachmentList(mail) & vbLf
    fm = fm & "tags: " & JsonList(tags) & vbLf
    If ADD_SUMMARY_FIELDS Then
        fm = fm & "summary: """"" & vbLf
        fm = fm & "action_items: []" & vbLf
    End If
    fm = fm & "---" & vbLf & vbLf

    BuildMarkdown = fm & _
        "# " & title & vbLf & vbLf & _
        "**Thread:** [[" & thread & "]]" & vbLf & vbLf & _
        "## Content" & vbLf & vbLf & _
        body & vbLf
End Function

' Attachment names and sizes, as a JSON list. Nothing is copied.
Private Function AttachmentList(ByVal mail As Object) As String
    Dim c As Collection, atts As Object, a As Object, i As Long, nm As String, kind As Long
    Set c = New Collection
    Set atts = mail.Attachments
    For i = 1 To atts.Count
        Set a = atts.Item(i)
        nm = SafeText(a, "FileName")
        If Len(nm) = 0 Then nm = SafeText(a, "DisplayName")
        If Len(nm) = 0 Then nm = "attachment " & i
        kind = SafeLong(a, "Type", OL_BY_VALUE)
        If INCLUDE_INLINE Or Not IsInlineAttachment(a, nm, kind) Then
            c.Add OneLine(nm) & " (" & HumanSize(SafeLong(a, "Size", 0)) & ")"
        End If
    Next i
    AttachmentList = JsonList(c)
End Function

' Signature logos and pictures pasted into the text.
Private Function IsInlineAttachment(ByVal a As Object, ByVal nm As String, ByVal kind As Long) As Boolean
    Dim hidden As Boolean, cid As String, ext As String, dotPos As Long
    If kind <> OL_BY_VALUE Then Exit Function
    On Error Resume Next
    hidden = False
    hidden = a.PropertyAccessor.GetProperty(PR_ATTACHMENT_HIDDEN)
    cid = ""
    cid = a.PropertyAccessor.GetProperty(PR_ATTACH_CONTENT_ID)
    On Error GoTo 0
    If hidden Then
        IsInlineAttachment = True
        Exit Function
    End If
    If Len(cid) = 0 Then Exit Function
    dotPos = InStrRev(nm, ".")
    If dotPos = 0 Then Exit Function
    ext = LCase$(Mid$(nm, dotPos + 1))
    If InStr(1, "|png|jpg|jpeg|gif|bmp|emf|wmf|", "|" & ext & "|") > 0 Then
        IsInlineAttachment = (SafeLong(a, "Size", 0) <= 102400)
    End If
End Function

Private Sub AddTag(ByVal tags As Collection, ByVal t As String)
    Dim v As Variant
    t = TagSafe(t)
    If Len(t) = 0 Then Exit Sub
    For Each v In tags
        If StrComp(CStr(v), t, vbTextCompare) = 0 Then Exit Sub
    Next v
    tags.Add t
End Sub


'==============================================================================
' THREADS AND QUOTED TEXT
'==============================================================================

' Name of the conversation, used as an Obsidian link: [[thread name]].
Private Function ThreadName(ByVal mail As Object, ByVal subj As String) As String
    Dim t As String
    t = SafeText(mail, "ConversationTopic")      ' Outlook's subject without RE:/AW:
    If Len(Trim$(t)) = 0 Then t = subj
    ThreadName = SafeFilePart(StripReplyPrefixes(t), SUBJECT_MAX)
End Function

' Remove reply and forward prefixes at the START of a subject only, also when
' repeated: "AW: WG: Re: Plan" -> "Plan". "Software: update" stays as it is.
Private Function StripReplyPrefixes(ByVal s As String) As String
    Dim prefixes As Variant, i As Long, p As String, rest As String, changed As Boolean
    prefixes = Array("RE", "AW", "FW", "FWD", "WG")
    s = Trim$(s)
    Do
        changed = False
        For i = LBound(prefixes) To UBound(prefixes)
            p = prefixes(i)
            If StrComp(Left$(s, Len(p)), p, vbTextCompare) = 0 Then
                rest = LTrim$(Mid$(s, Len(p) + 1))
                If Left$(rest, 1) = ":" Then
                    s = Trim$(Mid$(rest, 2))
                    changed = True
                    Exit For
                End If
            End If
        Next i
    Loop While changed
    StripReplyPrefixes = s
End Function

' Cut the body at the first quoted earlier mail. A mail that has no text of
' its own above the quote (a plain forward) is kept complete.
Private Function CutQuotedHistory(ByVal s As String) As String
    Dim lines As Variant, i As Long, cutAt As Long, lastOwn As Long, part() As String

    CutQuotedHistory = s
    lines = Split(s, vbLf)
    cutAt = -1
    For i = LBound(lines) To UBound(lines)
        If IsQuoteStart(lines, i) Then
            cutAt = i
            Exit For
        End If
    Next i
    If cutAt <= 0 Then Exit Function

    ' drop empty lines and separator lines ("_____", "-----") above the quote
    lastOwn = cutAt - 1
    Do While lastOwn >= 0
        If Not IsBlankOrRule(CStr(lines(lastOwn))) Then Exit Do
        lastOwn = lastOwn - 1
    Loop
    If lastOwn < 0 Then Exit Function

    ReDim part(0 To lastOwn)
    For i = 0 To lastOwn
        part(i) = lines(i)
    Next i
    CutQuotedHistory = Join(part, vbLf)
End Function

' True when line i starts a quoted earlier mail: "-----Original Message-----",
' or a line that STARTS with "From:"/"Von:" followed within 4 lines by
' "Sent:", "Gesendet:", "Date:" or "Datum:" (Outlook's reply header, EN/DE).
Private Function IsQuoteStart(ByRef lines As Variant, ByVal i As Long) As Boolean
    Dim t As String, j As Long, lastLine As Long

    t = Replace(LTrim$(lines(i)), "*", "")
    If Left$(t, 5) = "-----" Then
        If InStr(1, t, "Original Message", vbTextCompare) > 0 Or InStr(1, t, "Urspr", vbTextCompare) > 0 Then
            IsQuoteStart = True
            Exit Function
        End If
    End If
    If Not (StartsWithText(t, "From:") Or StartsWithText(t, "Von:")) Then Exit Function

    lastLine = i + 4
    If lastLine > UBound(lines) Then lastLine = UBound(lines)
    For j = i + 1 To lastLine
        t = Replace(LTrim$(lines(j)), "*", "")
        If StartsWithText(t, "Sent:") Or StartsWithText(t, "Gesendet:") Or _
           StartsWithText(t, "Date:") Or StartsWithText(t, "Datum:") Then
            IsQuoteStart = True
            Exit Function
        End If
    Next j
End Function

Private Function IsBlankOrRule(ByVal t As String) As Boolean
    t = Trim$(t)
    IsBlankOrRule = (Len(t) = 0) Or Not (t Like "*[!_=-]*")
End Function

Private Function StartsWithText(ByVal s As String, ByVal prefix As String) As Boolean
    StartsWithText = (StrComp(Left$(s, Len(prefix)), prefix, vbTextCompare) = 0)
End Function


'==============================================================================
' EXPORT FOLDER AND LOG
'==============================================================================

Private Function DefaultRoot() As String
    DefaultRoot = Environ$("USERPROFILE") & "\Downloads\Outlook_Markdown\"
End Function

Private Function AskRoot(ByVal suggestion As String) As String
    AskRoot = Trim$(Replace(InputBox("Folder for the exported mails (it is created if missing):" & vbCrLf & vbCrLf & _
        "Mail can contain personal data. Do not choose a folder inside a git repository " & _
        "or a folder that is shared or synced with other people.", APP_TITLE, suggestion), """", ""))
End Function

' Resolve the export folder, check it and create it.
Private Function PrepareRoot() As Boolean
    Dim r As String
    Set gFso = CreateObject("Scripting.FileSystemObject")
    r = EXPORT_ROOT
    If Len(r) = 0 Then r = GetSetting(APP_KEY, "Settings", "ExportRoot", "")
    If Len(r) = 0 Then
        r = AskRoot(DefaultRoot())
        If Len(r) = 0 Then Exit Function
        If Not ValidateRoot(r) Then Exit Function
        SaveSetting APP_KEY, "Settings", "ExportRoot", r
    ElseIf Not ValidateRoot(r) Then
        Exit Function
    End If
    If Right$(r, 1) <> "\" Then r = r & "\"
    If Not EnsureFolder(r) Then
        MsgBox "Cannot create the export folder:" & vbCrLf & r, vbCritical, APP_TITLE
        Exit Function
    End If
    gRoot = r
    PrepareRoot = True
End Function

' A full path, and not inside a git repository: exports there could be
' committed and published by accident.
Private Function ValidateRoot(ByVal r As String) As Boolean
    Dim p As String, prev As String
    If Not (r Like "[A-Za-z]:\*" Or Left$(r, 2) = "\\") Then
        MsgBox "Please give a full folder path, for example:" & vbCrLf & DefaultRoot(), vbExclamation, APP_TITLE
        Exit Function
    End If
    If gFso Is Nothing Then Set gFso = CreateObject("Scripting.FileSystemObject")
    p = r
    If Right$(p, 1) = "\" Then p = Left$(p, Len(p) - 1)
    Do While Len(p) > 0 And p <> prev
        If gFso.FolderExists(p & "\.git") Or gFso.FileExists(p & "\.git") Then
            MsgBox "This folder is inside a git repository:" & vbCrLf & p & vbCrLf & vbCrLf & _
                "Mail can contain personal data. In a repository it could be committed and published." & vbCrLf & _
                "Please choose another folder.", vbCritical, APP_TITLE
            Exit Function
        End If
        prev = p
        p = gFso.GetParentFolderName(p)
    Loop
    ValidateRoot = True
End Function

' Create a folder and any missing parent folders.
Private Function EnsureFolder(ByVal p As String) As Boolean
    Dim parentDir As String
    If Right$(p, 1) = "\" Then p = Left$(p, Len(p) - 1)
    If Len(p) = 0 Then Exit Function
    If gFso.FolderExists(p) Then
        EnsureFolder = True
        Exit Function
    End If
    parentDir = gFso.GetParentFolderName(p)
    If Len(parentDir) > 0 And parentDir <> p Then
        If Not EnsureFolder(parentDir) Then Exit Function
    End If
    On Error Resume Next
    gFso.CreateFolder p
    On Error GoTo 0
    EnsureFolder = gFso.FolderExists(p)
End Function

' One line per failed mail in <export folder>\_errors.log.
Private Sub LogError(ByVal stage As String, ByVal num As Long, ByVal desc As String, ByVal subj As String)
    On Error Resume Next
    AppendUtf8 gRoot & "_errors.log", Format$(Now, "yyyy-mm-dd hh:nn:ss") & vbTab & stage & vbTab & _
        num & vbTab & OneLine(desc) & vbTab & OneLine(Left$(subj, 80)) & vbLf
End Sub

' Numbered category menu. False when cancelled or invalid.
Private Function ChooseCategory(ByRef cat As String) As Boolean
    Dim tbl As Variant, i As Long, n As Long, nCat As Long, prompt As String, answer As String
    tbl = CategoryTable()
    nCat = UBound(tbl) - LBound(tbl) + 1
    prompt = "Category for the selected mails (type the number):" & vbCrLf & vbCrLf
    For i = 1 To nCat
        prompt = prompt & i & " - " & tbl(LBound(tbl) + i - 1) & vbCrLf
    Next i
    answer = Trim$(InputBox(prompt, APP_TITLE))
    If Len(answer) = 0 Then Exit Function                ' Cancel
    If answer Like "#" Or answer Like "##" Then n = CLng(answer)
    If n < 1 Or n > nCat Then
        MsgBox "Please type a number from 1 to " & nCat & ". Nothing was exported.", vbExclamation, APP_TITLE
        Exit Function
    End If
    cat = SafeFolderName(CStr(tbl(LBound(tbl) + n - 1)))
    ChooseCategory = True
End Function


'==============================================================================
' HELPERS
'==============================================================================

' A property as text; "" when it is missing or cannot be read.
Private Function SafeText(ByVal obj As Object, ByVal propName As String) As String
    Dim v As Variant
    On Error Resume Next
    v = Empty
    v = CallByName(obj, propName, VbGet)
    If IsNull(v) Or IsEmpty(v) Or IsObject(v) Then Exit Function
    SafeText = CStr(v)
End Function

Private Function SafeLong(ByVal obj As Object, ByVal propName As String, ByVal fallback As Long) As Long
    Dim v As Variant
    SafeLong = fallback
    On Error Resume Next
    v = Empty
    v = CallByName(obj, propName, VbGet)
    If IsNumeric(v) And Not IsEmpty(v) Then SafeLong = CLng(v)
End Function

' 0 when missing or Outlook's "none" date (year 4501).
Private Function SafeDate(ByVal obj As Object, ByVal propName As String) As Date
    Dim v As Variant
    On Error Resume Next
    v = Empty
    v = CallByName(obj, propName, VbGet)
    If IsDate(v) Then
        If Year(v) < 4500 Then SafeDate = CDate(v)
    End If
End Function

Private Function PropText(ByVal obj As Object, ByVal tag As String) As String
    Dim v As Variant
    On Error Resume Next
    v = Empty
    v = obj.PropertyAccessor.GetProperty(tag)
    If IsNull(v) Or IsEmpty(v) Or IsArray(v) Then Exit Function
    PropText = Trim$(CStr(v))
End Function

' Outlook's category string uses "," or ";" depending on regional settings.
Private Function SplitCategories(ByVal s As String) As Variant
    Dim raw As Variant, out() As String, i As Long, n As Long, t As String
    raw = Split(Replace(s, ";", ","), ",")
    ReDim out(0 To 0)
    n = -1
    For i = LBound(raw) To UBound(raw)
        t = Trim$(raw(i))
        If Len(t) > 0 Then
            n = n + 1
            ReDim Preserve out(0 To n)
            out(n) = t
        End If
    Next i
    If n = -1 Then
        SplitCategories = Array()
    Else
        SplitCategories = out
    End If
End Function

' A JSON string literal (also a valid YAML double-quoted string).
Private Function JsonStr(ByVal s As String) As String
    Dim i As Long, ch As String, code As Long, out As String
    For i = 1 To Len(s)
        ch = Mid$(s, i, 1)
        code = AscW(ch)
        If code < 0 Then code = code + 65536
        Select Case code
            Case 34: out = out & "\"""
            Case 92: out = out & "\\"
            Case 10: out = out & "\n"
            Case 13: out = out & "\r"
            Case 9: out = out & "\t"
            Case 0 To 31, 127, 8232, 8233
                out = out & "\u" & Right$("000" & LCase$(Hex$(code)), 4)
            Case Else: out = out & ch
        End Select
    Next i
    JsonStr = """" & out & """"
End Function

Private Function JsonList(ByVal c As Collection) As String
    Dim v As Variant, out As String
    For Each v In c
        If Len(out) > 0 Then out = out & ", "
        out = out & JsonStr(CStr(v))
    Next v
    JsonList = "[" & out & "]"
End Function

' Part of a Windows file name: no control or reserved characters, no
' trailing dot or space, at most maxLen characters, never empty.
Private Function SafeFilePart(ByVal s As String, ByVal maxLen As Long) As String
    Dim i As Long, ch As String, code As Long, out As String
    For i = 1 To Len(s)
        ch = Mid$(s, i, 1)
        code = AscW(ch)
        If code < 0 Then code = code + 65536
        If code < 32 Or code = 127 Then
            out = out & " "
        ElseIf InStr(1, "\/:*?""<>|#^[]%;{}", ch, vbBinaryCompare) > 0 Then
            out = out & "_"
        Else
            out = out & ch
        End If
    Next i
    Do While InStr(out, "  ") > 0
        out = Replace(out, "  ", " ")
    Loop
    out = Trim$(out)
    If Len(out) > maxLen Then out = Left$(out, maxLen)
    ' do not cut an emoji (surrogate pair) in half
    If Len(out) > 0 Then
        code = AscW(Right$(out, 1))
        If code < 0 Then code = code + 65536
        If code >= 55296 And code <= 56319 Then out = Left$(out, Len(out) - 1)
    End If
    Do While Len(out) > 0
        If Right$(out, 1) = "." Or Right$(out, 1) = " " Then
            out = Left$(out, Len(out) - 1)
        Else
            Exit Do
        End If
    Loop
    If Len(out) = 0 Then out = "no_subject"
    SafeFilePart = out
End Function

' Category folder name: letters, digits, "_" and "-" only.
Private Function SafeFolderName(ByVal s As String) As String
    Dim i As Long, ch As String, out As String
    s = Trim$(s)
    For i = 1 To Len(s)
        ch = Mid$(s, i, 1)
        If ch Like "[A-Za-z0-9_-]" Then
            out = out & ch
        Else
            out = out & "_"
        End If
    Next i
    If Len(out) = 0 Then out = "uncategorized"
    If InStr(1, "|CON|PRN|AUX|NUL|COM1|COM2|COM3|COM4|COM5|COM6|COM7|COM8|COM9|" & _
                "LPT1|LPT2|LPT3|LPT4|LPT5|LPT6|LPT7|LPT8|LPT9|", "|" & UCase$(out) & "|") > 0 Then
        out = out & "_"
    End If
    SafeFolderName = out
End Function

' Obsidian tag: letters (incl. umlauts), digits, "_", "-", "/"; never purely numeric.
Private Function TagSafe(ByVal s As String) As String
    Dim i As Long, ch As String, out As String, code As Long
    s = Trim$(s)
    For i = 1 To Len(s)
        ch = Mid$(s, i, 1)
        code = AscW(ch)
        If code < 0 Then code = code + 65536
        If ch Like "[A-Za-z0-9_/-]" Or code >= 192 Then
            out = out & ch
        Else
            out = out & "_"
        End If
    Next i
    Do While InStr(out, "__") > 0
        out = Replace(out, "__", "_")
    Loop
    If Len(out) > 0 And IsNumeric(out) Then out = "t" & out
    TagSafe = out
End Function

Private Function OneLine(ByVal s As String) As String
    OneLine = Trim$(Replace(Replace(Replace(s, vbCr, " "), vbLf, " "), vbTab, " "))
End Function

' Normalise line breaks, drop trailing spaces, collapse runs of empty lines.
Private Function CleanBody(ByVal s As String) As String
    Dim lines As Variant, i As Long
    s = Replace(s, vbCrLf, vbLf)
    s = Replace(s, vbCr, vbLf)
    s = Replace(s, ChrW(160), " ")
    lines = Split(s, vbLf)
    For i = LBound(lines) To UBound(lines)
        lines(i) = RTrim$(Replace(lines(i), vbTab, "    "))
    Next i
    s = Join(lines, vbLf)
    Do While InStr(s, vbLf & vbLf & vbLf) > 0
        s = Replace(s, vbLf & vbLf & vbLf, vbLf & vbLf)
    Loop
    Do While Left$(s, 1) = vbLf
        s = Mid$(s, 2)
    Loop
    Do While Right$(s, 1) = vbLf
        s = Left$(s, Len(s) - 1)
    Loop
    CleanBody = s
End Function

Private Function HumanSize(ByVal n As Long) As String
    If n >= 1048576 Then
        HumanSize = Format$(n / 1048576, "0.0") & " MB"
    ElseIf n >= 1024 Then
        HumanSize = Format$(n / 1024, "0") & " KB"
    Else
        HumanSize = n & " B"
    End If
End Function

' CRC-32 (IEEE, as zlib.crc32) of the ASCII bytes of s, as 8 lower-case hex
' digits. Message-IDs and EntryIDs are ASCII.
Private Function Crc32Hex(ByVal s As String) As String
    Static tbl(0 To 255) As Long, ready As Boolean
    Dim i As Long, j As Long, c As Long, crc As Long, b() As Byte

    If Not ready Then
        For i = 0 To 255
            c = i
            For j = 0 To 7
                If (c And 1) <> 0 Then
                    c = (((c And &HFFFFFFFE) \ 2) And &H7FFFFFFF) Xor &HEDB88320
                Else
                    c = ((c And &HFFFFFFFE) \ 2) And &H7FFFFFFF
                End If
            Next j
            tbl(i) = c
        Next i
        ready = True
    End If

    crc = &HFFFFFFFF
    If Len(s) > 0 Then
        b = StrConv(s, vbFromUnicode)
        For i = LBound(b) To UBound(b)
            crc = (((crc And &HFFFFFF00) \ &H100) And &HFFFFFF) Xor tbl((crc And &HFF) Xor b(i))
        Next i
    End If
    crc = Not crc
    Crc32Hex = Right$("0000000" & LCase$(Hex$(crc)), 8)
End Function

' UTF-8 without BOM (ADODB writes a 3-byte BOM; switch to binary at 0, then skip it).
Private Sub WriteUtf8(ByVal path As String, ByVal txt As String)
    Dim st As Object, bin As Object
    Set st = CreateObject("ADODB.Stream")
    st.Type = 2: st.Charset = "utf-8": st.Open
    st.WriteText txt
    st.Position = 0
    st.Type = 1
    If st.Size >= 3 Then st.Position = 3
    Set bin = CreateObject("ADODB.Stream")
    bin.Type = 1: bin.Open
    If st.Size > st.Position Then st.CopyTo bin
    bin.SaveToFile path, 2
    bin.Close
    st.Close
End Sub

' Read a UTF-8 file. ReadText returns Null when there is no text to read,
' so an empty file gives "".
Private Function ReadUtf8(ByVal path As String) As String
    Dim st As Object, v As Variant
    Set st = CreateObject("ADODB.Stream")
    st.Type = 2: st.Charset = "utf-8": st.Open
    st.LoadFromFile path
    v = st.ReadText
    st.Close
    If IsNull(v) Then Exit Function
    ReadUtf8 = v
    If Left$(ReadUtf8, 1) = ChrW(65279) Then ReadUtf8 = Mid$(ReadUtf8, 2)   ' BOM
End Function

Private Sub AppendUtf8(ByVal path As String, ByVal txt As String)
    Dim existing As String
    If gFso.FileExists(path) Then existing = ReadUtf8(path)
    WriteUtf8 path, existing & txt
End Sub

' Self-test: write and read back an empty file. An error counts as FAIL
' instead of stopping the self-test.
Private Function EmptyFileRoundTrip(ByVal path As String) As Boolean
    On Error GoTo ErrHandler
    WriteUtf8 path, ""
    EmptyFileRoundTrip = (ReadUtf8(path) = "")
    Exit Function
ErrHandler:
    EmptyFileRoundTrip = False
End Function

Private Sub Check(ByRef report As String, ByRef passed As Long, ByRef failed As Long, _
                  ByVal label As String, ByVal ok As Boolean)
    If ok Then
        passed = passed + 1
        report = report & "PASS  " & label & vbCrLf
    Else
        failed = failed + 1
        report = report & "FAIL  " & label & vbCrLf
    End If
End Sub
