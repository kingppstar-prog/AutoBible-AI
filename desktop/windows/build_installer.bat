@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo       AUTOBIBLE AI INSTALLER BUILD
echo ==========================================

if not exist "..\..\dist\AutoBibleAI.exe" (
    echo ERROR: AutoBibleAI.exe not found.
    echo Run build_windows.bat first.
    pause
    exit /b 1
)

where ISCC.exe >nul 2>&1
if errorlevel 1 (
    echo ERROR: Inno Setup compiler not found.
    echo Install Inno Setup on this Windows computer.
    pause
    exit /b 1
)

echo.
echo Compiling AutoBibleAI-Setup.exe...

ISCC.exe AutoBibleAI.iss

if errorlevel 1 goto failed

echo.
echo ==========================================
echo INSTALLER BUILD COMPLETED
echo Check desktop\windows\Output
echo ==========================================
pause
exit /b 0

:failed
echo.
echo INSTALLER BUILD FAILED.
pause
exit /b 1
