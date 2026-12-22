@echo off
cd /d "%~dp0"
python sync_docs.py
if errorlevel 1 goto error
python -m pip install -r requirements.txt pyinstaller==6.16.0
if errorlevel 1 goto error
python -m PyInstaller --noconfirm --clean FiberStudio.spec
if errorlevel 1 goto error
python tools\publish_release.py dist\FiberStudio
if errorlevel 1 goto error
echo Portable app: dist\FiberStudio\FiberStudio.exe
pause
exit /b 0
:error
echo Build failed. See the message above.
pause
exit /b 1
