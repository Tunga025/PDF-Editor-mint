Unicode true
!include MUI2.nsh
!include x64.nsh
!include WinVer.nsh
!include FileFunc.nsh

!define OLD_APP "PDF ไทย"  ; the name up to version 1.2.1
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFThai"
Name "${APP} ${LABEL}"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\PDFThai"
InstallDirRegKey HKCU "Software\PDFThai" "InstallDir"
RequestExecutionLevel user   ; installs for the current user, no administrator needed
SetCompressor /SOLID lzma
SetCompressorDictSize 64
VIProductVersion ${VERSION}.0
VIAddVersionKey /LANG=1054 "ProductName" "${APP}"
VIAddVersionKey /LANG=1054 "FileDescription" "ตัวติดตั้ง ${APP}"
VIAddVersionKey /LANG=1054 "FileVersion" "${LABEL}"
VIAddVersionKey /LANG=1054 "LegalCopyright" ""

!define MUI_ICON "../../data/icon.ico"
!define MUI_UNICON "../../data/icon.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\PDFThai.exe"
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipWhenUpdating
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_PAGE_CUSTOMFUNCTION_PRE SkipWhenUpdating
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Thai"

; "/UPDATE": started by the program itself. It asks nothing, waits for the program to close and opens it again.
Var Updating

Function SkipWhenUpdating
  StrCmp $Updating 1 0 +2
  Abort
FunctionEnd

Function .onInstSuccess
  StrCmp $Updating 1 0 +2
  Exec '"$INSTDIR\PDFThai.exe"'
FunctionEnd

Function .onInit
  StrCpy $Updating 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/UPDATE" $1
  ${IfNot} ${Errors}
    StrCpy $Updating 1
    SetAutoClose true
  ${EndIf}
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
  ${OrIfNot} ${AtLeastBuild} 17763
    MessageBox MB_ICONSTOP "โปรแกรมนี้ใช้ได้กับ Windows 10 (รุ่น 1809 ขึ้นไป) หรือ Windows 11 แบบ 64 บิต" /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

; The program keeps its own .exe open while it runs; ask before replacing it.
!macro CLOSED un
Function ${un}WaitClosed
  StrCpy $1 0
  again:
  IfFileExists "$INSTDIR\PDFThai.exe" 0 done
  ClearErrors
  FileOpen $0 "$INSTDIR\PDFThai.exe" a
  IfErrors 0 close
  ${If} $Updating == 1
  ${AndIf} $1 < 120  ; half seconds
    Sleep 500
    IntOp $1 $1 + 1
    Goto again
  ${EndIf}
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "กรุณาบันทึกงานและปิด ${APP} ก่อน แล้วกดลองอีกครั้ง" /SD IDCANCEL IDRETRY again
  Abort
  close:
  FileClose $0
  done:
FunctionEnd
!macroend
!insertmacro CLOSED ""
!insertmacro CLOSED "un."

; Only folders this installer creates are removed, never the whole install folder,
; because the person may have chosen a folder that holds other files.
!macro REMOVE_FILES
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\lib"
  RMDir /r "$INSTDIR\licenses"
  Delete "$INSTDIR\PDFThai.exe"
  Delete "$INSTDIR\python313.dll"
  Delete "$INSTDIR\python3.dll"
  Delete "$INSTDIR\python313._pth"
  Delete "$INSTDIR\vcruntime140.dll"
  Delete "$INSTDIR\vcruntime140_1.dll"
!macroend

Section
  Call WaitClosed
  !insertmacro REMOVE_FILES
  SetOutPath "$INSTDIR"
  File /r "${STAGE}/*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  Delete "$SMPROGRAMS\${OLD_APP}.lnk"
  Delete "$DESKTOP\${OLD_APP}.lnk"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\PDFThai.exe"
  CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\PDFThai.exe"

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
SectionEnd

Section "Uninstall"
  Call un.WaitClosed
  !insertmacro REMOVE_FILES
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
SectionEnd
