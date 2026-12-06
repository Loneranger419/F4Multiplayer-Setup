@echo off
rem Starts the Fallout 4 co-op launcher on Windows. All it needs is Python 3.9 or newer.
rem Double-click it for the window, or give it options in a console:
rem     launch.bat --check      launch.bat --update      launch.bat --help
setlocal
cd /d "%~dp0"

rem --- find a Python that is new enough (the Microsoft Store placeholder fails this test) ---
set "CHECK=import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
set "PY="
set "PYW="
py -3 -c "%CHECK%" >nul 2>nul && set "PY=py -3" && set "PYW=pyw -3"
if not defined PY python -c "%CHECK%" >nul 2>nul && set "PY=python" && set "PYW=pythonw"
if not defined PY goto nopython
if "%PY%"=="py -3" (where pyw >nul 2>nul || set "PYW=")
if "%PY%"=="python" (where pythonw >nul 2>nul || set "PYW=")

rem --- packages listed in requirements.txt go into a private .venv, never into the system Python ---
rem     (the launcher needs none today, so this part is skipped)
findstr /r /c:"^[ ]*[^# ]" requirements.txt >nul 2>nul
if errorlevel 1 goto run
if not exist ".venv\Scripts\python.exe" goto setup
fc /b requirements.txt ".venv\requirements.installed" >nul 2>nul && goto usevenv

:setup
echo Setting up the launcher's Python packages in .venv (first start, or requirements.txt changed)...
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || goto setupfailed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto setupfailed
copy /y requirements.txt ".venv\requirements.installed" >nul

:usevenv
set "PY=.venv\Scripts\python.exe"
set "PYW="
if exist ".venv\Scripts\pythonw.exe" set "PYW=.venv\Scripts\pythonw.exe"

:run
rem No options: open the window and let this console close.
if not "%~1"=="" goto console
if not defined PYW goto console
start "" %PYW% launcher.pyw
exit /b 0

:console
rem One block, which cmd reads whole before running it: --self-update may replace this file meanwhile.
rem Double-clicked and something went wrong: keep the console open so the message can be read.
(
    %PY% f4m.py %*
    if errorlevel 1 if "%~1"=="" pause
    rem "call" reads the exit code when this line runs, not when the block was read
    call exit /b %%errorlevel%%
)

:nopython
echo Python 3.9 or newer is needed, and it wasn't found.
echo Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH" in its installer,
echo then start this again.
pause
exit /b 1

:setupfailed
echo.
echo Couldn't set up the Python packages in .venv. Check the internet connection and start this again.
pause
exit /b 1
