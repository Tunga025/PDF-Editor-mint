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
!include "texts.nsh"

!define OLDEST_APP "PDF ไทย"  ; the name up to version 1.2.1
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFThai"
Name "${APP} ${LABEL}" "${APP_IN_DIALOGS} ${LABEL}"  ; NSIS wants a second & where a single one would underline a letter
Caption "${APP}"
UninstallCaption "${APP}"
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
Var IsNew            ; 1 when the folder holds no program yet, so that stopping halfway leaves nothing broken
Var Speech           ; th or en, as in the program's own settings
Var WantsDesktopIcon
Var IsDone
Var Page
Var Heading
Var Step
Var Bar
Var Percent
Var Folder
Var DesktopBox
Var OpenBox

; ---- how things look ----

!define INK 0x23272e
!define SOFT 0x464a52
!define CHECKBOX 2  ; the kind of control, as cover.c counts them
!define AT_LEFT 0
!define AT_RIGHT 2
!define LEFT_EDGE 366
!define PAGE_WIDE 382

!macro TEXT Y LINES LINE_HIGH SIZE IS_BOLD COLOR WORDS
  cover::text $Page ${LEFT_EDGE} ${Y} ${PAGE_WIDE} ${LINES} ${LINE_HIGH} ${SIZE} ${IS_BOLD} ${COLOR} ${AT_LEFT} "${WORDS}"
!macroend
!macro HEADING WORDS
  !insertmacro TEXT 196 1 32 210 1 ${INK} "${WORDS}"
  Pop $Heading
!macroend
!macro BODY LINES WORDS
  !insertmacro TEXT 230 ${LINES} 22 140 0 ${SOFT} "${WORDS}"
  Pop $Step
!macroend
!macro BAR
  cover::bar $Page ${LEFT_EDGE} 326 ${PAGE_WIDE} 18
  Pop $Bar
  cover::text $Page 648 350 100 1 20 130 1 ${SOFT} ${AT_RIGHT} "0%"
  Pop $Percent
!macroend

!macro NEW_PAGE MAIN OTHER
  nsDialogs::Create 1018
  Pop $Page
  cover::page $Page "${MAIN}" "${OTHER}"
!macroend

; Asks or tells something in the language in use. FLAGS are those of MessageBox, with what follows the text.
!macro ASK FLAGS WORDS AFTER
  Push $0
  cover::pick "$Speech" "${WORDS}"
  Pop $0
  MessageBox ${FLAGS} "$0" ${AFTER}
  Pop $0
!macroend

; The parts that the installer and the uninstaller share: NSIS wants each function twice.
!macro SHARED un on TITLE
Function ${on}onGUIInit
  InitPluginsDir
  File "/oname=$PLUGINSDIR\backdrop.bmp" "${BACKDROP}"
  File "/oname=$PLUGINSDIR\regular.ttf" "look/Anuphan-Regular.ttf"
  File "/oname=$PLUGINSDIR\semibold.ttf" "look/Anuphan-SemiBold.ttf"
  cover::open "$PLUGINSDIR\backdrop.bmp" "$PLUGINSDIR\regular.ttf" "$PLUGINSDIR\semibold.ttf" "$Speech" "${TITLE}" "${TAGLINE}"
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

Function ${un}ReadLanguage
  ReadRegStr $Speech HKCU "Software\PDFThai\PDFThai" "language"
  ${If} $Speech != "en"
    StrCpy $Speech "th"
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
    cover::fill $Bar $0
    SendMessage $Percent ${WM_SETTEXT} 0 "STR:$0%"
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
    cover::change $Step "${WORDS}"
  ${EndIf}
!macroend

; ---- the pages of the installer ----

Function .onInit
  StrCpy $Updating 0
  StrCpy $IsDone 0
  Call ReadLanguage
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  ${IfNot} ${Errors}
    StrCpy $Updating 1
  ${EndIf}
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
  ${OrIfNot} ${AtLeastBuild} 17763
    !insertmacro ASK MB_ICONSTOP "${WINDOWS_TOO_OLD}" "/SD IDOK"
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
  ; Someone who has thrown the icon away doesn't get it back.
  ${IfNot} ${FileExists} "$DESKTOP\${APP}.lnk"
  ${AndIfNot} ${FileExists} "$DESKTOP\${FORMER_APP}.lnk"
  ${AndIfNot} ${FileExists} "$DESKTOP\${OLDEST_APP}.lnk"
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
  !insertmacro NEW_PAGE "${INSTALL}" "${CANCEL}"
  !insertmacro HEADING "${WELCOME}"
  !insertmacro BODY 3 "${WHAT_IT_DOES}"
  cover::folder $Page 366 307
  cover::text $Page 405 306 343 1 24 150 0 ${INK} ${AT_LEFT} "${WHERE}"
  Pop $0
  cover::field $Page 405 331 249 33 "$INSTDIR"
  Pop $Folder
  ${NSD_CreateButton} 0 0 0 0 ""
  Pop $0
  cover::dress $0 0 666 331 82 33 "${CHOOSE}"
  ${NSD_OnClick} $0 ChooseFolder
  ${NSD_CreateCheckbox} 0 0 0 0 ""
  Pop $DesktopBox
  cover::dress $DesktopBox ${CHECKBOX} 366 376 300 29 "${WITH_ICON}"
  ${NSD_SetState} $DesktopBox $WantsDesktopIcon
FunctionEnd

Function UpdatePage
  ${VersionCompare} "${VERSION}" "$OldVersion" $0
  ${Select} $0
    ${Case} 0
      !insertmacro NEW_PAGE "${INSTALL_AGAIN}" "${CANCEL}"
      !insertmacro HEADING "${SAME_VERSION}"
      !insertmacro BODY 2 "${SAME_VERSION_MORE}"
    ${Case} 2
      !insertmacro NEW_PAGE "${GO_BACK}" "${CANCEL}"
      !insertmacro HEADING "${NEWER_VERSION}"
      !insertmacro BODY 2 "${NEWER_VERSION_MORE}"
    ${CaseElse}
      !insertmacro NEW_PAGE "${UPDATE}" "${CANCEL}"
      !insertmacro HEADING "${OLDER_VERSION}"
      !insertmacro BODY 2 "${OLDER_VERSION_MORE}"
  ${EndSelect}
  !insertmacro TEXT 300 1 24 150 1 ${INK} "${WHAT_STAYS}"
  Pop $0
  !insertmacro TEXT 326 3 22 140 0 ${SOFT} "${WHAT_STAYS_MORE}"
  Pop $0
FunctionEnd

Function ChooseFolder
  Pop $0
  ${NSD_GetText} $Folder $1
  cover::pick "$Speech" "${CHOOSE_FOLDER}"
  Pop $2
  nsDialogs::SelectFolderDialog "$2" "$1"
  Pop $0
  ${If} $0 == error
    Return
  ${EndIf}
  Push $0
  Call WithOwnFolder
  Pop $0
  ${NSD_SetText} $Folder "$0"
FunctionEnd

; The program always gets a folder of its own: takes a path from the stack and puts back one that ends with PDFThai.
Function WithOwnFolder
  Exch $0
  Push $1
  StrCpy $1 $0 1 -1
  ${If} $1 == "\"
    StrCpy $0 $0 -1
  ${EndIf}
  ${GetFileName} "$0" $1
  ${If} $1 != "PDFThai"
    StrCpy $0 "$0\PDFThai"
  ${EndIf}
  Pop $1
  Exch $0
FunctionEnd

Function StartLeave
  cover::language
  Pop $Speech
  ${If} $OldVersion != ""
    Return
  ${EndIf}
  ${NSD_GetState} $DesktopBox $WantsDesktopIcon
  Call CheckFolder
FunctionEnd

; Stays on the page when the program can't be put into the folder that is typed there.
Function CheckFolder
  ${NSD_GetText} $Folder $0
  ${GetRoot} "$0" $1
  ${If} $1 == ""  ; no drive and no computer in front
    !insertmacro ASK MB_ICONEXCLAMATION "${FOLDER_IS_NOT_WHOLE}" ""
    Abort
  ${EndIf}
  Push $0
  Call WithOwnFolder
  Pop $INSTDIR
  ${NSD_SetText} $Folder "$INSTDIR"
  ClearErrors
  ${DriveSpace} "$1\" "/D=F /S=M" $2
  ${IfNot} ${Errors}
  ${AndIf} $2 < ${MEGABYTES}
    !insertmacro ASK MB_ICONEXCLAMATION "${DRIVE_IS_FULL}" ""
    Abort
  ${EndIf}
  ClearErrors
  CreateDirectory "$INSTDIR"
  FileOpen $2 "$INSTDIR\try.tmp" w
  ${If} ${Errors}
    !insertmacro ASK MB_ICONEXCLAMATION "${FOLDER_IS_CLOSED}" ""
    Abort
  ${EndIf}
  FileClose $2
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
  !insertmacro NEW_PAGE "${GO_ON}" "${CANCEL}"
  !insertmacro HEADING "${CLOSE_FIRST}"
  !insertmacro BODY 3 "${CLOSE_FIRST_MORE}"
  nsDialogs::Show
FunctionEnd

Function BusyLeave
  cover::language
  Pop $Speech
  Call IsOpen
  Pop $0
  ${If} $0 == 1
    !insertmacro STEP "${STILL_OPEN}"
    Abort
  ${EndIf}
FunctionEnd

Function WorkShow
  FindWindow $Page "#32770" "" $HWNDPARENT
  cover::page $Page "" ""
  ${If} $OldVersion == ""
    !insertmacro HEADING "${INSTALLING}"
  ${Else}
    !insertmacro HEADING "${UPDATING}"
  ${EndIf}
  !insertmacro BODY 1 "${KEEP_OPEN}"
  !insertmacro BAR
  StrCpy $IsNew 1
  ${If} ${FileExists} "$INSTDIR\PDFThai.exe"
    StrCpy $IsNew 0
  ${Else}
    cover::stoppable "${CANCEL}"
  ${EndIf}
  cover::failing $Heading $Step "${NOT_INSTALLED}" "${NOT_INSTALLED_MORE}" "${CLOSE}"
FunctionEnd

Function DonePage
  StrCpy $IsDone 1
  ${If} $Updating == 1
    Abort
  ${EndIf}
  !insertmacro NEW_PAGE "${FINISH}" ""
  ${If} $OldVersion == ""
    !insertmacro HEADING "${INSTALLED}"
  ${Else}
    !insertmacro HEADING "${UPDATED}"
  ${EndIf}
  ${If} $WantsDesktopIcon == 1
    !insertmacro BODY 1 "${OPEN_FROM_START_OR_ICON}"
  ${Else}
    !insertmacro BODY 1 "${OPEN_FROM_START}"
  ${EndIf}
  ${NSD_CreateCheckbox} 0 0 0 0 ""
  Pop $OpenBox
  cover::dress $OpenBox ${CHECKBOX} 366 326 300 29 "${OPEN_NOW}"
  ${NSD_Check} $OpenBox
  nsDialogs::Show
FunctionEnd

Function DoneLeave
  ${NSD_GetState} $OpenBox $0
  ${If} $0 == ${BST_CHECKED}
    Exec '"$INSTDIR\PDFThai.exe"'
  ${EndIf}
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
  Call un.ReadLanguage
FunctionEnd

Function un.AskPage
  !insertmacro NEW_PAGE "${REMOVE}" "${KEEP}"
  !insertmacro HEADING "${REMOVE_IT}"
  !insertmacro BODY 2 "${REMOVE_IT_MORE}"
  nsDialogs::Show
FunctionEnd

Function un.BusyPage
  Call un.IsOpen
  Pop $0
  ${If} $0 == 0
    Abort
  ${EndIf}
  !insertmacro NEW_PAGE "${GO_ON_REMOVING}" "${CANCEL}"
  !insertmacro HEADING "${CLOSE_FIRST}"
  !insertmacro BODY 3 "${CLOSE_FIRST_REMOVING}"
  nsDialogs::Show
FunctionEnd

Function un.BusyLeave
  Call un.IsOpen
  Pop $0
  ${If} $0 == 1
    !insertmacro STEP "${STILL_OPEN_REMOVING}"
    Abort
  ${EndIf}
FunctionEnd

Function un.WorkShow
  cover::language
  Pop $Speech
  FindWindow $Page "#32770" "" $HWNDPARENT
  cover::page $Page "" ""
  !insertmacro HEADING "${REMOVING}"
  !insertmacro BODY 1 "${KEEP_OPEN}"
  !insertmacro BAR
  cover::failing $Heading $Step "${NOT_REMOVED}" "${NOT_REMOVED_MORE}" "${CLOSE}"
FunctionEnd

Function un.GonePage
  StrCpy $IsDone 1
  !insertmacro NEW_PAGE "${FINISH}" ""
  !insertmacro HEADING "${REMOVED}"
  !insertmacro BODY 1 "${REMOVED_MORE}"
  nsDialogs::Show
FunctionEnd

!insertmacro SHARED "" "." "${TITLE}"
!insertmacro SHARED "un." "un." "${REMOVING_TITLE}"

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
    !insertmacro STEP "${WAITING}"
    Sleep 500
    IntOp $1 $1 + 1
    Goto again
  ${EndIf}
  !insertmacro ASK MB_RETRYCANCEL|MB_ICONEXCLAMATION "${CLOSE_AND_RETRY}" "/SD IDCANCEL IDRETRY retry"
  Abort
  retry:
  Pop $0
  Goto again
FunctionEnd
!macroend
!insertmacro CLOSED ""
!insertmacro CLOSED "un."

; Only folders this installer creates are removed, never the whole install folder,
; because the person may have chosen a folder that holds other files.
!macro REMOVE_FOLDER un NAME PERCENT
  RMDir /r "$INSTDIR\${NAME}"
  !if "${un}" == "un."
    !insertmacro PERCENT "un." ${PERCENT}
  !endif
!macroend
!macro REMOVE_FILES un
  !insertmacro REMOVE_FOLDER "${un}" "app" 25
  !insertmacro REMOVE_FOLDER "${un}" "lib\site\fontTools" 35
  !insertmacro REMOVE_FOLDER "${un}" "lib\site" 55
  !insertmacro REMOVE_FOLDER "${un}" "lib\std\__pycache__" 65
  !insertmacro REMOVE_FOLDER "${un}" "lib\std\encodings" 80
  !insertmacro REMOVE_FOLDER "${un}" "lib" 90
  !insertmacro REMOVE_FOLDER "${un}" "licenses" 95
  Delete "$INSTDIR\PDFThai.exe"
  Delete "$INSTDIR\python313.dll"
  Delete "$INSTDIR\python3.dll"
  Delete "$INSTDIR\python313._pth"
  Delete "$INSTDIR\vcruntime140.dll"
  Delete "$INSTDIR\vcruntime140_1.dll"
!macroend

!macro REMOVE_SHORTCUTS NAME
  Delete "$SMPROGRAMS\${NAME}.lnk"
  Delete "$DESKTOP\${NAME}.lnk"
!macroend

; Between two files: goes back when the person has pressed the button to stop. Only new installations have it.
Function StopIfAsked
  ${If} ${Silent}
    Return
  ${EndIf}
  cover::stopped
  Pop $0
  ${If} $0 == 0
    Return
  ${EndIf}
  SetOutPath "$TEMP"  ; Windows doesn't delete the folder that a program is in
  !insertmacro REMOVE_FILES ""
  RMDir "$INSTDIR"
  SetErrorLevel 1
  cover::done
  Quit
FunctionEnd

; Written by build.py between the files.
!macro REACHED NUMBER
  !insertmacro PERCENT "" ${NUMBER}
  Call StopIfAsked
!macroend

Section
  Call WaitClosed
  !insertmacro REMOVE_FILES ""
  !include "${FILES}"  ; written by build.py: every file, and how far it is
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  !insertmacro REMOVE_SHORTCUTS "${OLDEST_APP}"
  !insertmacro REMOVE_SHORTCUTS "${FORMER_APP}"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\PDFThai.exe"
  ${If} $WantsDesktopIcon == 1
    CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\PDFThai.exe"
  ${EndIf}

  ; Offer the program under "Open with"; the default PDF program is left alone.
  WriteRegStr HKCU "Software\Classes\PDFThai.Document" "" "เอกสาร PDF"
  WriteRegStr HKCU "Software\Classes\PDFThai.Document\DefaultIcon" "" "$INSTDIR\PDFThai.exe,1"
  WriteRegStr HKCU "Software\Classes\PDFThai.Document\shell\open\command" "" '"$INSTDIR\PDFThai.exe" "%1"'
  WriteRegStr HKCU "Software\Classes\.pdf\OpenWithProgids" "PDFThai.Document" ""
  WriteRegStr HKCU "Software\Classes\Applications\PDFThai.exe" "FriendlyAppName" "${APP}"
  WriteRegStr HKCU "Software\Classes\Applications\PDFThai.exe\DefaultIcon" "" "$INSTDIR\PDFThai.exe,1"
  WriteRegStr HKCU "Software\Classes\Applications\PDFThai.exe\shell\open\command" "" '"$INSTDIR\PDFThai.exe" "%1"'

  ; Lets Windows list the program under Settings > Default apps.
  WriteRegStr HKCU "Software\PDFThai\Capabilities" "ApplicationName" "${APP}"
  WriteRegStr HKCU "Software\PDFThai\Capabilities" "ApplicationDescription" "อ่าน แก้ไข พิมพ์ และรวมไฟล์ PDF"
  WriteRegStr HKCU "Software\PDFThai\Capabilities\FileAssociations" ".pdf" "PDFThai.Document"
  WriteRegStr HKCU "Software\RegisteredApplications" "PDFThai" "Software\PDFThai\Capabilities"

  WriteRegStr HKCU "Software\PDFThai" "InstallDir" "$INSTDIR"
  ${IfNot} ${Silent}  ; the program then speaks the language chosen here
    WriteRegStr HKCU "Software\PDFThai\PDFThai" "language" "$Speech"
  ${EndIf}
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
    Sleep 400  ; so that the full bar can be seen
  ${EndIf}
SectionEnd

Section "Uninstall"
  SetAutoClose true  ; goes on to the last page; AutoCloseWindow only counts for the installer
  Call un.WaitClosed
  !insertmacro PERCENT "un." 5
  !insertmacro REMOVE_FILES "un."
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  !insertmacro REMOVE_SHORTCUTS "${APP}"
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
  !insertmacro PERCENT "un." 100
  ${IfNot} ${Silent}
    cover::done
    Sleep 400
  ${EndIf}
SectionEnd
