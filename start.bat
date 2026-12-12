@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist "backend\.venv\Scripts\python.exe" goto setup
if not exist "frontend\dist\index.html" goto setup
echo TeleDrive откроется в браузере. Для остановки нажмите Ctrl+C.
"backend\.venv\Scripts\python.exe" backend\start.py
if errorlevel 1 goto failed
exit /b 0
:setup
echo Запустите setup.bat для первоначальной установки.
:failed
pause
exit /b 1
