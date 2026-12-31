@echo off
rem Double-click this file to start Box Clicker on Windows.
cd /d "%~dp0"

set "PY=python"
set "PYW=pythonw"
where py >nul 2>nul && (set "PY=py" & set "PYW=pyw")

where %PY% >nul 2>nul || (
    echo Python was not found.
    echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH",
    echo then double-click this file again.
    pause
    exit /b 1
)

rem One-time setup: install the mouse/keyboard package if it is missing.
%PY% -c "import pynput" 2>nul || (
    echo Installing pynput ^(one-time setup^)...
    %PY% -m pip install --disable-pip-version-check pynput || (
        echo Could not install pynput. Try running:  %PY% -m pip install pynput
        pause
        exit /b 1
    )
)

start "" %PYW% box_clicker.py
