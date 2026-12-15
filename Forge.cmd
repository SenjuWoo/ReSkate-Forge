@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not "%~1"=="" goto run
call "%~dp0Forge.cmd" doctor
echo.
echo ReSkateForge is available. Run Forge.cmd --help for all commands.
rem Pause only for an Explorer double-click, which starts: cmd /c ""<this file>" "
rem Agent shells and terminals start cmd /c ""<file>"" or reuse a console: no pause.
set "FORGE_TAIL=%CMDCMDLINE:~-2%"
set "FORGE_TAIL=%FORGE_TAIL:"=%"
if "%FORGE_TAIL%"==" " pause
exit /b 0
:run
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    py -3 -m reskateforge %*
) else (
    python -m reskateforge %*
)
exit /b %ERRORLEVEL%
