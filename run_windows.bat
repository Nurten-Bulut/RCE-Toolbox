@echo off
rem RCE Toolbox launcher for Windows. Double-click this file.
setlocal
cd /d "%~dp0"
if not exist "requirements.txt" goto notextracted
if not exist "app.py" goto notextracted
if exist ".venv\Scripts\python.exe" goto start
set "PYEXE="
call :try python
call :try py -3
for %%D in ("%USERPROFILE%\anaconda3" "%USERPROFILE%\miniconda3" "%USERPROFILE%\miniforge3" "%LOCALAPPDATA%\anaconda3" "%LOCALAPPDATA%\miniconda3" "C:\ProgramData\anaconda3" "C:\ProgramData\miniconda3" "C:\anaconda3" "C:\miniconda3") do call :try "%%~D\python.exe"
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :try "%%~D\python.exe"
for /d %%D in ("C:\Program Files\Python3*") do call :try "%%~D\python.exe"
if not defined PYEXE goto nopython
echo Python found: %PYEXE%
echo First start: installing the required packages. This takes a few minutes.
%PYEXE% -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed_install
:start
echo Starting RCE Toolbox. A browser tab opens. Close this window to stop the program.
".venv\Scripts\python.exe" -m streamlit run app.py --browser.gatherUsageStats false
pause
exit /b 0
:try
if defined PYEXE exit /b 0
%* -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if not errorlevel 1 set PYEXE=%*
exit /b 0
:notextracted
echo The other files of the toolbox were not found next to this file.
echo If you opened this file inside the ZIP: close this window, right-click the
echo ZIP file, choose "Extract All", and start run_windows.bat in the extracted folder.
pause
exit /b 1
:nopython
echo Python 3.10 or newer was not found on this computer.
echo Install it from https://www.python.org/downloads/ and tick
echo "Add python.exe to PATH" on the first page of the installer.
echo Then start this file again.
pause
exit /b 1
:failed_install
rmdir /s /q .venv
:failed
echo The installation failed. Check the internet connection and start this file again.
pause
exit /b 1
