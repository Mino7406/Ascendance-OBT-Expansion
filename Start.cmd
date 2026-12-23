@echo off
rem ============================================================
rem  Menu of the kit. Its name comes from NAME.txt.
rem
rem  [UTF-8 BOOTSTRAP - keep this block pure ASCII]
rem  This file is UTF-8 without BOM. cmd.exe parses script bytes
rem  using the current console code page. On a Windows with another
rem  code page (936, 949, 932) the symbols below are mis-decoded
rem  and lines are split into broken commands.
rem  Fix: switch to 65001 first, then re-enter this file once with
rem  a sentinel argument so the whole file is parsed as UTF-8.
rem ============================================================
if /i "%~1"=="--utf8" goto utf8_ready
chcp 65001 >nul 2>&1
rem Path is expanded inside the child cmd, within quotes, so "&" in it is safe.
set "MHW_SELF=%~f0"
"%ComSpec%" /s /c ""%%MHW_SELF%%" --utf8"
exit /b

:utf8_ready
chcp 65001 >nul 2>&1
setlocal DisableDelayedExpansion

cd /d "%~dp0"

set "PS=powershell -NoProfile -ExecutionPolicy Bypass -File"
if exist "%~dp0_runtime\pwsh\pwsh.exe" set "PS="%~dp0_runtime\pwsh\pwsh.exe" -NoProfile -ExecutionPolicy Bypass -File"
if exist "%~dp0..\_runtime\pwsh\pwsh.exe" set "PS="%~dp0..\_runtime\pwsh\pwsh.exe" -NoProfile -ExecutionPolicy Bypass -File"

set "KITPS="
set "CORE="
if exist "%~dp0_b\stub\stub_server.py" set "CORE=%~dp0_b"
if exist "%~dp0_b\stub\stub_server.py" set "KITPS=%~dp0_kit\kit"
if defined CORE goto core_found
if exist "%~dp0..\_b\stub\stub_server.py" set "CORE=%~dp0..\_b"
if exist "%~dp0..\_b\stub\stub_server.py" set "KITPS=%~dp0kit"
if defined CORE goto core_found

cls
echo ============================================================
echo   Core folder _b not found
echo ============================================================
echo.
echo   Current: "%~dp0"
echo   Looked in: "%~dp0_b"
echo             "%~dp0..\_b"
echo.
echo   Make sure the ZIP is fully extracted and _b is next to Start.cmd.
echo.
pause
exit /b 1

:core_found
if exist "%KITPS%\status.ps1" goto kit_found
cls
echo ============================================================
echo   Kit script folder not found
echo ============================================================
echo.
echo   Looked in: "%KITPS%"
echo.
pause
exit /b 1

:kit_found
set "KITNAME=Offline kit"
for /F "usebackq eol=# tokens=1,* delims==" %%a in ("%CORE%\..\NAME.txt") do if "%%a"=="SHORT" set "KITNAME=%%b"
title %KITNAME%
for /F %%a in ('echo prompt $E ^| cmd') do set "ESC=%%a"
%PS% "%KITPS%\content.ps1" -AfterUpdate
if errorlevel 1 pause

:menu
cls
call :banner
call :quickstatus
echo.
:menu_en
echo   ■ Game
echo   [1]  Install         make certificates, trust certificate, patch game
echo   [2]  Start           fake server + hosts on, launch game (hosts cleared when game closes)
echo   [3]  Stop            stop fake server + restore hosts
echo.
echo   %ESC%[91m[+]  Main-game monsters  Extract from main game / install or repair (requires Monster Hunter Wilds)%ESC%[0m
echo.
echo   ■ Save
echo   [4]  Beta save       continue with your official-beta character
echo   [5]  Main save       merge main-game gear, items, money and unlock layered gear (main save untouched)
echo   [C]  Temp camps      set up or remove every temporary camp in the three regions
echo.
echo   ■ Settings
echo   [6]  Launch mode     now: %ST_MODE%
echo   [7]  Reset           undo everything this tool changed (do this before the next beta or full release)
echo   [9]  Advanced        detailed status / time and period / log folder / crash logs
echo.
call :guardnote
set "SEL="
set /p "SEL=  Choose a number, + or C: "

:menu_sel
if "%SEL%"=="+" goto do_content
if /i "%SEL%"=="C" goto do_camps
if "%SEL%"=="1" goto do_install
if "%SEL%"=="2" goto do_start
if "%SEL%"=="3" goto do_stop
if "%SEL%"=="4" goto do_betasave
if "%SEL%"=="5" goto do_mainsave
if "%SEL%"=="6" goto do_mode
if "%SEL%"=="7" goto do_uninstall
if "%SEL%"=="9" goto advanced
goto menu

:advanced
cls
call :banner
echo.
:advanced_en
echo   Advanced menu
echo.
echo   [1]  Status          server / hosts / certificate / game
echo   [3]  Time / period   check beta period and token expiry
echo   [4]  Open log folder
echo   [5]  Crash logs      collect the crashed run's logs into a Desktop ZIP (nothing is sent)
echo   [0]  Back
echo.
set "SEL="
set /p "SEL=  Choose a number: "

:advanced_sel
if "%SEL%"=="1" goto do_status
if "%SEL%"=="3" goto do_time
if "%SEL%"=="4" goto do_logs
if "%SEL%"=="5" goto do_crashlog
goto menu

rem ------------------------------------------------------------
:guardnote
if not exist "%CORE%\logs\main_guard.flag" exit /b 0
for /F %%a in ('echo prompt $E ^| cmd') do set "ESC=%%a"
echo   %ESC%[96m* Detected that Monster Hunter Wilds (main game) was started.%ESC%[0m
echo   %ESC%[96m   The safety guard stopped the fake server and restored hosts (now in the stopped state).%ESC%[0m
:guardnote_done
echo.
del "%CORE%\logs\main_guard.flag" >nul 2>&1
exit /b 0


:banner
set "KITVER="
if exist "%CORE%\..\VERSION" set /p KITVER=<"%CORE%\..\VERSION"
echo ============================================================
if defined KITVER (echo   %KITNAME%  v%KITVER%) else (echo   %KITNAME%)
echo ============================================================
exit /b 0

:quickstatus
set "ST_STUB=off"
set "ST_HOSTS=not set"
set "ST_CA=not set"
set "ST_MODE=Run exe directly (default)"
:qs_run
set "ST_FILE=%TEMP%\_kit_st_%RANDOM%%RANDOM%.txt"
%PS% "%KITPS%\status.ps1" -Quick >"%ST_FILE%" 2>nul
if exist "%ST_FILE%" (
  for /f "usebackq tokens=1,* delims==" %%a in ("%ST_FILE%") do (
    if "%%a"=="STUB"  set "ST_STUB=%%b"
    if "%%a"=="HOSTS" set "ST_HOSTS=%%b"
    if "%%a"=="CA"    set "ST_CA=%%b"
    if "%%a"=="MODE" set "ST_MODE=%%b"
  )
  del "%ST_FILE%" >nul 2>&1
)
echo.
:qs_en
echo   Status:  server %ST_STUB%   ^|   hosts %ST_HOSTS%   ^|   certificate %ST_CA%
exit /b 0

rem ------------------------------------------------------------
:do_install
cls
%PS% "%KITPS%\install.ps1"
echo.
pause
goto menu

:do_start
cls
%PS% "%KITPS%\start.ps1"
echo.
pause
goto menu

:do_stop
cls
%PS% "%KITPS%\stop.ps1"
if errorlevel 1 (
    echo.
    pause
) else (
    timeout /t 4 >nul
)
goto menu

:do_status
cls
%PS% "%KITPS%\status.ps1"
echo.
pause
goto menu

:do_time
cls
%PS% "%KITPS%\time.ps1"
echo.
pause
goto menu

:do_crashlog
cls
%PS% "%KITPS%\crashlog.ps1"
echo.
pause
goto menu

:do_mode
cls
%PS% "%KITPS%\mode.ps1"
echo.
pause
goto menu

:do_betasave
cls
%PS% "%KITPS%\betasave.ps1"
echo.
pause
goto menu

:do_content
cls
%PS% "%KITPS%\content.ps1"
echo.
pause
goto menu

:do_camps
cls
%PS% "%KITPS%\camps.ps1"
if errorlevel 10 goto menu
echo.
pause
goto menu

:do_mainsave
cls
%PS% "%KITPS%\mainsave.ps1"
echo.
pause
goto menu


:do_uninstall
cls
%PS% "%KITPS%\uninstall.ps1"
echo.
pause
goto menu

:do_logs
if not exist "%CORE%\logs\" goto no_logs
start "" "%CORE%\logs"
goto menu
:no_logs
echo   No log folder yet. Try [2] Start first.
timeout /t 2 >nul
goto menu

