@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "UV_CACHE_DIR=%CD%\.cache\uv"
set "UV_PYTHON_DOWNLOADS=never"
set "PIP_CACHE_DIR=%CD%\.cache\pip"
set "npm_config_cache=%CD%\.cache\npm"
where node.exe >nul 2>nul || goto nodeerror
where npm.cmd >nul 2>nul || goto nodeerror
node -e "if (+process.versions.node.split('.')[0]<22)process.exit(1)" || goto nodeerror
echo [1/3] Подготовка локального окружения Python
where uv.exe >nul 2>nul
if errorlevel 1 goto python
uv sync --directory backend --locked --no-dev --inexact
if errorlevel 1 goto failed
goto frontend
:python
where python.exe >nul 2>nul || goto pyerror
python -c "import sys; assert (3,13) <= sys.version_info[:2] < (3,15)" || goto pyerror
python -m venv backend\.venv || goto failed
backend\.venv\Scripts\python.exe -m pip install --require-hashes -r backend\requirements.txt || goto failed
:frontend
echo [2/3] Установка пакетов интерфейса
cd frontend
call npm.cmd ci --no-fund --no-audit
if errorlevel 1 goto failed
echo [3/3] Сборка TeleDrive
call npm.cmd run build
if errorlevel 1 goto failed
echo Установка завершена. Откройте start.bat.
exit /b 0
:nodeerror
echo Установите Node.js 24 LTS с npm. См. docs\INSTALLATION.md
goto failed
:pyerror
echo Установите Python 3.14 с поддержкой venv и tkinter.
:failed
echo Установка не завершена. Проверьте сообщения выше.
pause
exit /b 1
