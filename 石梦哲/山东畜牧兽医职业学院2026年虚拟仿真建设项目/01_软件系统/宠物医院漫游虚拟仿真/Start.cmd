@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PROJECT_TEMP=%~dp0..\..\07_测试验收\.work\temp"
if not exist "%PROJECT_TEMP%\" mkdir "%PROJECT_TEMP%" || exit /b 1
set "TEMP=%PROJECT_TEMP%"
set "TMP=%PROJECT_TEMP%"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
python -B server.py %*
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%
