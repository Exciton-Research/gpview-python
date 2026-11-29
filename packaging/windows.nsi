Unicode True
Target amd64-unicode
!include "MUI2.nsh"
Name "GPView Python"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\GPView-Python"
InstallDirRegKey HKCU "Software\GPView-Python" "InstallDir"
RequestExecutionLevel user
SetCompressor zlib
SetDatablockOptimize off
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\python\pythonw.exe"
!define MUI_FINISHPAGE_RUN_PARAMETERS '-I $\"$INSTDIR\launch.py$\"'
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Section "GPView desktop"
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\GPView-Python" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GPView-Python" "DisplayName" "GPView Python"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GPView-Python" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GPView-Python" "DisplayIcon" "$INSTDIR\gpview.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GPView-Python" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GPView-Python" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GPView-Python" "NoRepair" 1
  CreateDirectory "$SMPROGRAMS\GPView Python"
  SetOutPath "$DOCUMENTS"
  CreateShortcut "$SMPROGRAMS\GPView Python\GPView.lnk" "$INSTDIR\python\pythonw.exe" '-I "$INSTDIR\launch.py"' "$INSTDIR\gpview.ico"
  CreateShortcut "$DESKTOP\GPView Python.lnk" "$INSTDIR\python\pythonw.exe" '-I "$INSTDIR\launch.py"' "$INSTDIR\gpview.ico"
SectionEnd
Section "Uninstall"
  Delete "$DESKTOP\GPView Python.lnk"
  Delete "$SMPROGRAMS\GPView Python\GPView.lnk"
  RMDir "$SMPROGRAMS\GPView Python"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\GPView-Python"
  DeleteRegKey HKCU "Software\GPView-Python"
  !include "${UNINSTALL_FILES}"
SectionEnd
