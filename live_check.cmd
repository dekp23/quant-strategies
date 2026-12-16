@echo off
rem Run the tests, then every bot and strategy once on live data. No API key, no orders.
rem Extra arguments go to astra\agent.py, for example: live_check.cmd --only macro-regime,aqr-tsmom
rem Results: out\astra\DATE\ (one .txt per script, progress.md, memo.md) and out\live_check.log
setlocal
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python was not found. Install Python 3.10 or later from python.org, then run this again.
  pause
  exit /b 1
)
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))"
if errorlevel 1 (
  echo Python 3.10 or later is needed, or the Python on this PC could not start.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto failed
set "VPY=.venv\Scripts\python.exe"
if not exist out mkdir out
echo Installing packages, this can take a few minutes the first time...
"%VPY%" -m pip install -q -r strategies\requirements.txt -r bots\requirements.txt pytest > out\live_check.log 2>&1
if errorlevel 1 goto failed
if not defined SEC_USER_AGENT (
  echo.
  echo The SEC asks every script for a contact. Type your name and email, for example: Jane Doe jane@mail.com
  echo It is sent only to sec.gov. Press Enter to skip the two SEC bots.
  set /p "SEC_USER_AGENT=Contact: "
)
echo Running the offline tests...
"%VPY%" -m pytest -q >> out\live_check.log 2>&1
if errorlevel 1 (echo Some tests FAILED, see out\live_check.log) else (echo Tests passed.)
echo Running on live data. A full run takes about 5 minutes.
"%VPY%" astra\agent.py --dry-run %*
echo.
echo Finished. Results are in out\astra
pause
exit /b 0
:failed
echo Setup failed. See out\live_check.log
pause
exit /b 1
