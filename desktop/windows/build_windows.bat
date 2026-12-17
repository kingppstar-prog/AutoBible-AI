@echo off
setlocal
cd /d "%~dp0..\.."

echo ==========================================
echo        AUTOBIBLE AI WINDOWS BUILD
echo ==========================================

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Windows Python environment missing.
    echo Run prepare_windows_build.bat first.
    pause
    exit /b 1
)

if not exist "desktop\windows\AutoBibleAI.spec" (
    echo ERROR: PyInstaller specification missing.
    pause
    exit /b 1
)

if not exist "data\autobible.db" (
    echo ERROR: Populated Bible database missing.
    pause
    exit /b 1
)

if not exist "models\vosk\am" (
    echo WARNING: Vosk model folder not found at expected path.
    echo Check the installed Vosk model directory.
    pause
    exit /b 1
)

echo.
echo Building AutoBibleAI.exe...
".venv\Scripts\python.exe" -m PyInstaller --clean --noconfirm desktop\windows\AutoBibleAI.spec

if errorlevel 1 goto failed

if not exist "dist\AutoBibleAI.exe" (
    echo ERROR: Executable was not generated.
    goto failed
)

echo.
echo ==========================================
echo BUILD SUCCESSFUL
echo Executable: dist\AutoBibleAI.exe
echo ==========================================
pause
exit /b 0

:failed
echo.
echo BUILD FAILED. Review the errors above.
pause
exit /b 1
