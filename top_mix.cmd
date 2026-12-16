@echo off
rem The $500 test suite, then start or check the paper trial. Paper only: no orders, no accounts.
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run live_check.cmd once first: it sets up Python for this folder.
  pause
  exit /b 1
)
if not exist out mkdir out
echo Running, this takes about a minute...
".venv\Scripts\python.exe" strategies\top-mix\strategy.py > out\top-mix_suite.txt 2>&1
type out\top-mix_suite.txt
echo.
echo ---------------- SPY and T-bills ----------------
".venv\Scripts\python.exe" strategies\top-mix\strategy.py spy-bills --capital 500 > out\top-mix_spy-bills.txt 2>&1
type out\top-mix_spy-bills.txt
echo.
echo ---------------- known mixes ----------------
".venv\Scripts\python.exe" strategies\top-mix\strategy.py mixes --capital 500 > out\top-mix_mixes.txt 2>&1
type out\top-mix_mixes.txt
echo.
echo ---------------- paper trial ----------------
".venv\Scripts\python.exe" strategies\top-mix\strategy.py trial --capital 500 > out\top-mix_trial.txt 2>&1
type out\top-mix_trial.txt
echo.
echo Saved in out\top-mix_suite.txt and out\top-mix_trial.txt
pause
