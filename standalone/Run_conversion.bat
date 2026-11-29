@echo off
setlocal
title RESQML - Present-day depth conversion
pushd "%~dp0"
if errorlevel 1 goto location_error
call :run_workflow
set "workflow_result=%errorlevel%"
echo.
if not "%workflow_result%"=="0" echo The workflow did not finish. Read the error above before trying again.
echo Press any key to close this window.
pause >nul
popd
exit /b %workflow_result%

:run_workflow
py -3 -c "import sys; sys.exit(not sys.version_info >= (3,12))" >nul 2>&1
if not errorlevel 1 goto use_py
python -c "import sys; sys.exit(not sys.version_info >= (3,12))" >nul 2>&1
if not errorlevel 1 goto use_python
echo Python 3.12 or newer was not found.
echo Install Python for Windows with the Python launcher, then double-click this file again.
exit /b 1

:use_py
py -3 "%~dp0run_windows_workflow.py"
exit /b %errorlevel%

:use_python
python "%~dp0run_windows_workflow.py"
exit /b %errorlevel%

:location_error
echo Could not open the bundle folder. Extract the ZIP before running this file.
pause
exit /b 1
