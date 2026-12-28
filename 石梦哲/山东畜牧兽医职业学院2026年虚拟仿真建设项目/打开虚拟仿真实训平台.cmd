@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PLATFORM_PYTHON=%CD%\01_软件系统\Python运行时\python.exe"
if not exist "%PLATFORM_PYTHON%" set "PLATFORM_PYTHON=python.exe"
"%PLATFORM_PYTHON%" -I -B -c "import sys, sqlite3, ssl, ctypes; sys.exit(sys.version_info < (3, 10))" >nul 2>&1
if errorlevel 1 (
  echo 项目内 Python 运行时缺失或损坏，且未能使用所选解释器。请恢复 01_软件系统\Python运行时，或在运行时目录缺失时使用 Python 3.10 及以上版本。
  pause
  exit /b 1
)
set "PYTHONUTF8=1"
"%PLATFORM_PYTHON%" -X utf8 -B "01_软件系统\统一教学门户\start_platform.py" %*
set "RESULT=%ERRORLEVEL%"
popd
if not "%RESULT%"=="0" pause
exit /b %RESULT%
