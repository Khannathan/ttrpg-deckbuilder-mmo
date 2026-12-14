@echo off
setlocal
cd /d "%~dp0"
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 (
  echo Please install Python 3.11 or later from https://www.python.org/downloads/windows/
  echo Select Add Python to PATH during setup. Then reopen this file.
  pause
  exit /b 1
)
%PY% server.py %*
if errorlevel 1 pause
endlocal
