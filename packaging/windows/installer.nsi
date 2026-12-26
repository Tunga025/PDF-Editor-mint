; What the installer does. How it looks is drawn by cover.c, a small plugin that build.py compiles.
Unicode true
ManifestDPIAware true
!addplugindir /x86-unicode "${PLUGIN}"
!include nsDialogs.nsh
!include WinMessages.nsh
!include LogicLib.nsh
!include x64.nsh
!include WinVer.nsh
!include FileFunc.nsh
!include WordFunc.nsh

!define OLD_APP "PDF ไทย"  ; the name up to version 1.2.1
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFThai"
Name "${APP} ${LABEL}"
Caption "ติดตั้ง ${APP}"
UninstallCaption "ลบ ${APP}"
!macro NO_SUBTITLE NUMBER
  SubCaption ${NUMBER} " "
  UninstallSubCaption ${NUMBER} " "
!macroend
!insertmacro NO_SUBTITLE 0
!insertmacro NO_SUBTITLE 1
!insertmacro NO_SUBTITLE 2
SubCaption 3 " "
SubCaption 4 " "
OutFile "${OUT}"
Icon "../../data/icon.ico"
UninstallIcon "../../data/icon.ico"
InstallDir "$LOCALAPPDATA\Programs\PDFThai"
InstallDirRegKey HKCU "Software\PDFThai" "InstallDir"
RequestExecutionLevel user   ; installs for the current user, no administrator needed
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ShowInstDetails nevershow
ShowUninstDetails nevershow
AutoCloseWindow true
LoadLanguageFile "${NSISDIR}/Contrib/Language files/Thai.nlf"
VIProductVersion ${VERSION}.0
VIAddVersionKey /LANG=1054 "ProductName" "${APP}"
VIAddVersionKey /LANG=1054 "FileDescription" "ตัวติดตั้ง ${APP}"
VIAddVersionKey /LANG=1054 "FileVersion" "${LABEL}"
VIAddVersionKey /LANG=1054 "LegalCopyright" ""

Page custom StartPage StartLeave
Page custom BusyPage BusyLeave
Page instfiles SkipNothing WorkShow
Page custom DonePage DoneLeave
UninstPage custom un.AskPage
UninstPage custom un.BusyPage un.BusyLeave
UninstPage instfiles un.SkipNothing un.WorkShow
UninstPage custom un.GonePage

Var Updating         ; 1 with "/UPDATE": started by the program itself. It asks nothing, waits for the program to close and opens it again.
Var OldVersion       ; the version that this computer has, such as 1.3.0; empty when there is none
Var WantsDesktopIcon
Var IsDone
Var Action           ; "กำลังติดตั้ง" or "กำลังอัปเดต", before the percentage
Var Page
Var Heading
Var Step
Var Folder
Var DesktopBox

; ---- how things look ----

!define INK 0x1f2a33
!define SOFT 0x46545c
!define PALE 0x55636b
!define BUTTON 0  ; the kinds of controls that cover.c knows
!define CHECKBOX 2

!macro TEXT Y LINES LINE_HIGH SIZE IS_BOLD COLOR WORDS
  cover::text $Page 30 ${Y} 390 ${LINES} ${LINE_HIGH} ${SIZE} ${IS_BOLD} ${COLOR} "${WORDS}"
!macroend
!macro HEADING LINES WORDS
  !insertmacro TEXT 27 ${LINES} 36 26 1 ${INK} "${WORDS}"
  Pop $Heading
!macroend
!macro BODY Y LINES WORDS
  !insertmacro TEXT ${Y} ${LINES} 25 15 0 ${SOFT} "${WORDS}"
  Pop $Step
!macroend

!macro NEW_PAGE MAIN OTHER
  nsDialogs::Create 1018
  Pop $Page
  cover::page $Page "${MAIN}" "${OTHER}"
!macroend

; The parts that the installer and the uninstaller share: NSIS wants each function twice.
!macro SHARED un on
Function ${on}onGUIInit
  InitPluginsDir
  File "/oname=$PLUGINSDIR\regular.ttf" "../../data/ui/IBMPlexSansThaiLooped-Regular.ttf"
  File "/oname=$PLUGINSDIR\semibold.ttf" "../../data/ui/IBMPlexSansThaiLooped-SemiBold.ttf"
  cover::open "$PLUGINSDIR\regular.ttf" "$PLUGINSDIR\semibold.ttf" "IBM Plex Sans Thai Looped SemiBold" "${APP}" "เวอร์ชัน ${LABEL}" "ผู้จัดทำ Nuttachat Kumnerdpetch"
  !if "${un}" == "un."
    cover::fill 100
  !endif
FunctionEnd

Function ${on}onGUIEnd
  cover::close
FunctionEnd

Function ${un}SkipNothing
FunctionEnd

Function ${on}onUserAbort
  ${If} $IsDone == 1  ; closing the last page is no failure
    SetErrorLevel 0
  ${EndIf}
FunctionEnd

; Puts 1 on the stack while the program is open: Windows then keeps its .exe from being written.
Function ${un}IsOpen
  Push $0
  ${IfNot} ${FileExists} "$INSTDIR\PDFThai.exe"
    StrCpy $0 0
  ${Else}
    ClearErrors
    FileOpen $0 "$INSTDIR\PDFThai.exe" a
    ${If} ${Errors}
      StrCpy $0 1
    ${Else}
      FileClose $0
      StrCpy $0 0
    ${EndIf}
  ${EndIf}
  Exch $0
FunctionEnd

; Shows how far it is: percent on the stack.
Function ${un}ShowPercent
  Exch $0
  ${IfNot} ${Silent}
    cover::fill $0
    SendMessage $Heading ${WM_SETTEXT} 0 "STR:$Action $0%"
  ${EndIf}
  Pop $0
FunctionEnd
!macroend

!macro PERCENT un NUMBER
  Push ${NUMBER}
  Call ${un}ShowPercent
!macroend
!macro STEP WORDS
  ${IfNot} ${Silent}
    SendMessage $Step ${WM_SETTEXT} 0 "STR:${WORDS}"
  ${EndIf}
!macroend

; ---- the pages of the installer ----

Function .onInit
  StrCpy $Updating 0
  StrCpy $IsDone 0
  StrCpy $Action "กำลังติดตั้ง"
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  ${IfNot} ${Errors}
    StrCpy $Updating 1
  ${EndIf}
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
  ${OrIfNot} ${AtLeastBuild} 17763
    MessageBox MB_ICONSTOP "โปรแกรมนี้ใช้ได้กับ Windows 10 (รุ่น 1809 ขึ้นไป) หรือ Windows 11 แบบ 64 บิต" /SD IDOK
    Abort
  ${EndIf}
  Call LookForOldVersion
FunctionEnd

Function LookForOldVersion
  StrCpy $OldVersion ""
  StrCpy $WantsDesktopIcon 1
  ${IfNot} ${FileExists} "$INSTDIR\PDFThai.exe"
    Return
  ${EndIf}
  ReadRegStr $0 HKCU "${KEY}" "DisplayVersion"
  ${If} $0 == ""
    Return
  ${EndIf}
  ${WordFind} "$0" " " "+1" $OldVersion
  StrCpy $Action "กำลังอัปเดต"
  ; Someone who has thrown the icon away doesn't get it back.
  ${IfNot} ${FileExists} "$DESKTOP\${APP}.lnk"
  ${AndIfNot} ${FileExists} "$DESKTOP\${OLD_APP}.lnk"
    StrCpy $WantsDesktopIcon 0
  ${EndIf}
FunctionEnd

Function StartPage
  ${If} $Updating == 1
    Abort
  ${EndIf}
  ${If} $OldVersion == ""
    Call FirstPage
  ${Else}
    Call UpdatePage
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function FirstPage
  !insertmacro NEW_PAGE "ติดตั้ง" "ยกเลิก"
  !insertmacro HEADING 1 "ติดตั้งลงในเครื่องนี้"
  !insertmacro BODY 72 2 "อ่าน แก้ไข พิมพ์ และรวมไฟล์ PDF ได้ในโปรแกรมเดียว$\nใช้พื้นที่ประมาณ ${MEGABYTES} MB"
  !insertmacro TEXT 144 1 24 14 0 ${PALE} "เก็บไว้ที่"
  Pop $0
  cover::text $Page 30 179 270 1 26 14 0 ${INK} "$INSTDIR"
  Pop $Folder
  ${NSD_CreateButton} 0 0 0 0 "เลือกที่อื่น…"
  Pop $0
  cover::dress $0 ${BUTTON} 316 175 104 34
  ${NSD_OnClick} $0 ChooseFolder
  ${NSD_CreateCheckbox} 0 0 0 0 "วางไอคอนไว้บนหน้าจอด้วย"
  Pop $DesktopBox
  cover::dress $DesktopBox ${CHECKBOX} 30 217 390 28
  ${NSD_SetState} $DesktopBox $WantsDesktopIcon
FunctionEnd

Function UpdatePage
  ${VersionCompare} "${VERSION}" "$OldVersion" $0
  ${Select} $0
    ${Case} 0
      !insertmacro NEW_PAGE "ติดตั้งอีกครั้ง" "ยกเลิก"
      !insertmacro HEADING 1 "มีเวอร์ชัน ${VERSION} อยู่แล้ว"
      !insertmacro BODY 72 2 "ถ้าโปรแกรมใช้งานได้ปกติ ไม่ต้องติดตั้งซ้ำ$\nถ้าเปิดไม่ได้ กดติดตั้งอีกครั้งเพื่อวางไฟล์ใหม่"
    ${Case} 2
      !insertmacro NEW_PAGE "เปลี่ยนเป็น ${VERSION}" "ยกเลิก"
      !insertmacro HEADING 1 "เครื่องนี้มีเวอร์ชันใหม่กว่า"
      !insertmacro BODY 72 2 "ในเครื่องเป็นเวอร์ชัน $OldVersion$\nตัวติดตั้งนี้เป็นเวอร์ชัน ${VERSION} ซึ่งเก่ากว่า"
    ${CaseElse}
      !insertmacro NEW_PAGE "อัปเดต" "ยกเลิก"
      !insertmacro HEADING 1 "อัปเดตเป็นเวอร์ชัน ${VERSION}"
      !insertmacro BODY 72 2 "เครื่องนี้มีเวอร์ชัน $OldVersion อยู่แล้ว$\nกดอัปเดตเพื่อเปลี่ยนเป็นเวอร์ชันใหม่"
  ${EndSelect}
  cover::line $Page 30 142 390
  !insertmacro TEXT 154 1 25 15 1 ${INK} "สิ่งที่ยังอยู่เหมือนเดิม"
  Pop $0
  !insertmacro TEXT 181 3 25 15 0 ${SOFT} "ไฟล์ PDF ของคุณ$\nลายเซ็นที่บันทึกไว้$\nการตั้งค่าในโปรแกรม"
  Pop $0
FunctionEnd

Function ChooseFolder
  Pop $0
  nsDialogs::SelectFolderDialog "เลือกโฟลเดอร์ที่จะเก็บ ${APP}" "$INSTDIR"
  Pop $0
  ${If} $0 == error
    Return
  ${EndIf}
  ; The program always gets a folder of its own.
  ${GetFileName} "$0" $1
  ${If} $1 != "PDFThai"
    StrCpy $1 $0 1 -1
    ${If} $1 == "\"
      StrCpy $0 $0 -1
    ${EndIf}
    StrCpy $0 "$0\PDFThai"
  ${EndIf}
  StrCpy $INSTDIR $0
  SendMessage $Folder ${WM_SETTEXT} 0 "STR:$INSTDIR"
FunctionEnd

Function StartLeave
  ${If} $OldVersion != ""
    Return
  ${EndIf}
  ${NSD_GetState} $DesktopBox $WantsDesktopIcon
  Call CheckFolder
FunctionEnd

; Stays on the page when the program can't be put into the chosen folder.
Function CheckFolder
  ${GetRoot} "$INSTDIR" $0
  ClearErrors
  ${DriveSpace} "$0\" "/D=F /S=M" $1
  ${IfNot} ${Errors}
  ${AndIf} $1 < ${MEGABYTES}
    MessageBox MB_ICONEXCLAMATION "ที่ว่างในไดรฟ์ $0 ไม่พอ ต้องใช้ประมาณ ${MEGABYTES} MB$\nลบไฟล์ที่ไม่ใช้ หรือกดเลือกที่อื่น"
    Abort
  ${EndIf}
  ClearErrors
  CreateDirectory "$INSTDIR"
  FileOpen $1 "$INSTDIR\try.tmp" w
  ${If} ${Errors}
    MessageBox MB_ICONEXCLAMATION "วางโปรแกรมในโฟลเดอร์นี้ไม่ได้$\n$INSTDIR$\nกดเลือกที่อื่น แล้วลองอีกครั้ง"
    Abort
  ${EndIf}
  FileClose $1
  Delete "$INSTDIR\try.tmp"
  RMDir "$INSTDIR"
FunctionEnd

Function BusyPage
  ${If} $Updating == 1  ; the section waits for the program instead
    Abort
  ${EndIf}
  Call IsOpen
  Pop $0
  ${If} $0 == 0
    Abort
  ${EndIf}
  !insertmacro NEW_PAGE "ติดตั้งต่อ" "ยกเลิก"
  !insertmacro HEADING 2 "ปิดโปรแกรมก่อน$\nแล้วค่อยติดตั้งต่อ"
  !insertmacro BODY 109 3 "${APP} ยังเปิดอยู่ในเครื่องนี้$\nบันทึกงานที่ทำค้างไว้ ปิดโปรแกรม$\nแล้วกดติดตั้งต่อ"
  nsDialogs::Show
FunctionEnd

Function BusyLeave
  Call IsOpen
  Pop $0
  ${If} $0 == 1
    SendMessage $Step ${WM_SETTEXT} 0 "STR:${APP} ยังเปิดอยู่$\nดูที่แถบงานด้านล่างของหน้าจอว่ายังมีหน้าต่างค้างไหม$\nปิดให้ครบ แล้วกดติดตั้งต่อ"
    Abort
  ${EndIf}
FunctionEnd

Function WorkShow
  FindWindow $Page "#32770" "" $HWNDPARENT
  cover::page $Page "" ""
  !insertmacro HEADING 1 "$Action 0%"
  !insertmacro BODY 72 1 "กำลังเตรียมไฟล์"
  !insertmacro TEXT 404 1 24 14 0 ${PALE} "ใช้งานโปรแกรมอื่นไปก่อนได้ ไม่ต้องรอที่หน้านี้"
  Pop $0
  cover::failing $Heading $Step "ติดตั้งไม่สำเร็จ" "เปิดตัวติดตั้งนี้ใหม่ แล้วลองอีกครั้ง" "ปิดหน้านี้"
FunctionEnd

Function DonePage
  StrCpy $IsDone 1
  ${If} $Updating == 1
    Abort
  ${EndIf}
  !insertmacro NEW_PAGE "เปิดโปรแกรม" "ปิดหน้านี้"
  ${If} $OldVersion == ""
    !insertmacro HEADING 1 "ติดตั้งเสร็จแล้ว"
  ${Else}
    !insertmacro HEADING 1 "อัปเดตเสร็จแล้ว"
  ${EndIf}
  StrCpy $0 ""
  ${If} $WantsDesktopIcon == 1
    StrCpy $0 " หรือไอคอนบนหน้าจอ"
  ${EndIf}
  !insertmacro BODY 72 1 "ครั้งต่อไป เปิดได้จากเมนู Start$0"
  nsDialogs::Show
FunctionEnd

Function DoneLeave
  Exec '"$INSTDIR\PDFThai.exe"'
FunctionEnd

Function .onInstSuccess
  ${If} $Updating == 1
    Exec '"$INSTDIR\PDFThai.exe"'
  ${EndIf}
FunctionEnd

; ---- the pages of the uninstaller ----

Function un.onInit
  StrCpy $Updating 0
  StrCpy $IsDone 0
  StrCpy $Action "กำลังลบโปรแกรม เหลืออีก"
FunctionEnd

Function un.AskPage
  !insertmacro NEW_PAGE "ลบโปรแกรม" "ไม่ลบ"
  !insertmacro HEADING 2 "ลบโปรแกรมนี้$\nออกจากเครื่องไหม"
  !insertmacro BODY 109 2 "โปรแกรมและลายเซ็นที่บันทึกไว้จะถูกลบ$\nไฟล์ PDF ของคุณไม่ถูกลบ ยังอยู่ที่เดิม"
  nsDialogs::Show
FunctionEnd

Function un.BusyPage
  Call un.IsOpen
  Pop $0
  ${If} $0 == 0
    Abort
  ${EndIf}
  !insertmacro NEW_PAGE "ลบต่อ" "ยกเลิก"
  !insertmacro HEADING 2 "ปิดโปรแกรมก่อน$\nแล้วค่อยลบต่อ"
  !insertmacro BODY 109 3 "${APP} ยังเปิดอยู่ในเครื่องนี้$\nบันทึกงานที่ทำค้างไว้ ปิดโปรแกรม$\nแล้วกดลบต่อ"
  nsDialogs::Show
FunctionEnd

Function un.BusyLeave
  Call un.IsOpen
  Pop $0
  ${If} $0 == 1
    SendMessage $Step ${WM_SETTEXT} 0 "STR:${APP} ยังเปิดอยู่$\nดูที่แถบงานด้านล่างของหน้าจอว่ายังมีหน้าต่างค้างไหม$\nปิดให้ครบ แล้วกดลบต่อ"
    Abort
  ${EndIf}
FunctionEnd

Function un.WorkShow
  FindWindow $Page "#32770" "" $HWNDPARENT
  cover::page $Page "" ""
  !insertmacro HEADING 1 "$Action 100%"
  !insertmacro BODY 72 1 "กำลังลบไฟล์โปรแกรม"
  cover::failing $Heading $Step "ลบโปรแกรมไม่สำเร็จ" "ปิดโปรแกรมที่เปิดอยู่ แล้วลองลบอีกครั้ง" "ปิดหน้านี้"
FunctionEnd

Function un.GonePage
  StrCpy $IsDone 1
  !insertmacro NEW_PAGE "ปิดหน้านี้" ""
  !insertmacro HEADING 1 "ลบโปรแกรมแล้ว"
  !insertmacro BODY 72 1 "ไฟล์ PDF ของคุณยังอยู่ที่เดิมทุกไฟล์"
  nsDialogs::Show
FunctionEnd

!insertmacro SHARED "" "."
!insertmacro SHARED "un." "un."

; ---- the work ----

; Without its pages, or if the program was opened again meanwhile, the installer waits or asks here.
!macro CLOSED un
Function ${un}WaitClosed
  StrCpy $1 0
  again:
  Call ${un}IsOpen
  Pop $0
  ${If} $0 == 0
    Return
  ${EndIf}
  ${If} $Updating == 1
  ${AndIf} $1 < 120  ; half seconds
    !insertmacro STEP "กำลังรอให้โปรแกรมปิด"
    Sleep 500
    IntOp $1 $1 + 1
    Goto again
  ${EndIf}
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "กรุณาบันทึกงานและปิด ${APP} ก่อน แล้วกดลองอีกครั้ง" /SD IDCANCEL IDRETRY again
  Abort
FunctionEnd
!macroend
!insertmacro CLOSED ""
!insertmacro CLOSED "un."

; Only folders this installer creates are removed, never the whole install folder,
; because the person may have chosen a folder that holds other files.
!macro REMOVE_FOLDER un NAME LEFT
  RMDir /r "$INSTDIR\${NAME}"
  !if "${un}" == "un."
    !insertmacro PERCENT "un." ${LEFT}
  !endif
!macroend
!macro REMOVE_FILES un
  !insertmacro REMOVE_FOLDER "${un}" "app" 80
  !insertmacro REMOVE_FOLDER "${un}" "lib\site\fontTools" 65
  !insertmacro REMOVE_FOLDER "${un}" "lib\site" 50
  !insertmacro REMOVE_FOLDER "${un}" "lib\std\__pycache__" 40
  !insertmacro REMOVE_FOLDER "${un}" "lib\std\encodings" 25
  !insertmacro REMOVE_FOLDER "${un}" "lib" 10
  !insertmacro REMOVE_FOLDER "${un}" "licenses" 5
  Delete "$INSTDIR\PDFThai.exe"
  Delete "$INSTDIR\python313.dll"
  Delete "$INSTDIR\python3.dll"
  Delete "$INSTDIR\python313._pth"
  Delete "$INSTDIR\vcruntime140.dll"
  Delete "$INSTDIR\vcruntime140_1.dll"
!macroend

Section
  Call WaitClosed
  ${If} $OldVersion != ""
    !insertmacro STEP "กำลังเอาไฟล์ของเวอร์ชันเก่าออก"
  ${EndIf}
  !insertmacro REMOVE_FILES ""
  !insertmacro STEP "กำลังวางไฟล์โปรแกรม"
  !include "${FILES}"  ; written by build.py: every file, and how far it is
  SetOutPath "$INSTDIR"
  !insertmacro STEP "กำลังสร้างไอคอนไว้เปิดโปรแกรม"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  Delete "$SMPROGRAMS\${OLD_APP}.lnk"
  Delete "$DESKTOP\${OLD_APP}.lnk"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\PDFThai.exe"
  ${If} $WantsDesktopIcon == 1
    CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\PDFThai.exe"
  ${EndIf}

  ; Offer the program under "Open with"; the default PDF program is left alone.
  WriteRegStr HKCU "Software\Classes\PDFThai.Document" "" "เอกสาร PDF"
  WriteRegStr HKCU "Software\Classes\PDFThai.Document\DefaultIcon" "" "$INSTDIR\PDFThai.exe,0"
  WriteRegStr HKCU "Software\Classes\PDFThai.Document\shell\open\command" "" '"$INSTDIR\PDFThai.exe" "%1"'
  WriteRegStr HKCU "Software\Classes\.pdf\OpenWithProgids" "PDFThai.Document" ""
  WriteRegStr HKCU "Software\Classes\Applications\PDFThai.exe" "FriendlyAppName" "${APP}"
  WriteRegStr HKCU "Software\Classes\Applications\PDFThai.exe\shell\open\command" "" '"$INSTDIR\PDFThai.exe" "%1"'

  ; Lets Windows list the program under Settings > Default apps.
  WriteRegStr HKCU "Software\PDFThai\Capabilities" "ApplicationName" "${APP}"
  WriteRegStr HKCU "Software\PDFThai\Capabilities" "ApplicationDescription" "อ่าน แก้ไข พิมพ์ และรวมไฟล์ PDF"
  WriteRegStr HKCU "Software\PDFThai\Capabilities\FileAssociations" ".pdf" "PDFThai.Document"
  WriteRegStr HKCU "Software\RegisteredApplications" "PDFThai" "Software\PDFThai\Capabilities"

  WriteRegStr HKCU "Software\PDFThai" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "DisplayName" "${APP} ${LABEL}"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${LABEL}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\PDFThai.exe"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" $0
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
  !insertmacro PERCENT "" 100
  ${IfNot} ${Silent}
    cover::done
    Sleep 400  ; so that the full cursor can be seen
  ${EndIf}
SectionEnd

Section "Uninstall"
  SetAutoClose true  ; goes on to the last page; AutoCloseWindow only counts for the installer
  Call un.WaitClosed
  !insertmacro PERCENT "un." 95
  !insertmacro REMOVE_FILES "un."
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${APP}.lnk"
  Delete "$DESKTOP\${APP}.lnk"
  Delete "$LOCALAPPDATA\PDFThai\PDFThai\fonts.json"
  Delete "$LOCALAPPDATA\PDFThai\PDFThai\fonts-2.json"
  RMDir /r "$TEMP\PDFEditorMint-fonts"
  Delete "$LOCALAPPDATA\PDFThai\PDFThai\error.log"
  RMDir /r "$LOCALAPPDATA\PDFThai\PDFThai\signatures"
  RMDir "$LOCALAPPDATA\PDFThai\PDFThai"
  RMDir "$LOCALAPPDATA\PDFThai"
  DeleteRegKey HKCU "Software\Classes\PDFThai.Document"
  DeleteRegValue HKCU "Software\Classes\.pdf\OpenWithProgids" "PDFThai.Document"
  DeleteRegKey HKCU "Software\Classes\Applications\PDFThai.exe"
  DeleteRegKey HKCU "${KEY}"
  DeleteRegValue HKCU "Software\RegisteredApplications" "PDFThai"
  DeleteRegKey HKCU "Software\PDFThai"
  !insertmacro PERCENT "un." 0
  ${IfNot} ${Silent}
    cover::done
    Sleep 400
  ${EndIf}
SectionEnd
