; Custom NSIS script for Wiki Desktop.
; Included via `nsis.include` in electron-builder.yml.
;
; Macros called by electron-builder at the appropriate install/uninstall phase:
;   customUnInstall — executed just BEFORE the main uninstall removes files.

; ── Uninstall ──────────────────────────────────────────────────────────────────
; Goals:
;   1. Kill any running Wiki.exe processes so NSIS can delete locked files.
;   2. Remove the runtime user-data directory that the app created:
;        %APPDATA%\Wiki   →  venv/, sqlite db, config.json, logs, ...
;      (Electron userData path on Windows = %APPDATA%\<productName>)

!macro customUnInstall
  ; ── Step 1: Stop running processes ──────────────────────────────────────────
  ; /F  = force kill
  ; /T  = also kill child processes (Python/uvicorn server spawned by the app)
  ; taskkill exits non-zero when no process matched — that's fine, ignore it.
  nsExec::ExecToLog 'taskkill /F /IM "Wiki.exe" /T'
  nsExec::ExecToLog 'taskkill /F /IM "wiki.exe" /T'

  ; Give the OS a moment to release file handles before we delete.
  Sleep 1500

  ; ── Step 2: Force-remove the installation directory ──────────────────────────
  ; NSIS's default uninstaller only removes files it tracked at install-time.
  ; Any extra files written by the app (cache, resources, etc.) would leave
  ; the directory non-empty → RMDir silently skips it.
  ; We forcibly remove $INSTDIR here; the normal uninstall loop will then
  ; encounter already-deleted files and silently skip them — no error occurs.
  RMDir /r "$INSTDIR"

  ; ── Step 3: Remove runtime user-data ─────────────────────────────────────────
  ; $APPDATA = C:\Users\<current-user>\AppData\Roaming  (resolved at uninstall time)
  ; Electron sets userData = %APPDATA%\<productName>  →  %APPDATA%\wiki-desktop
  RMDir /r "$APPDATA\wiki-desktop"
  ; Also clean up legacy path in case productName changed
  RMDir /r "$APPDATA\Wiki"
!macroend
