@echo off
setlocal
cd /d "%~dp0..\.."

echo ==========================================
echo       AUTOBIBLE AI - WINDOWS PREP
echo ==========================================

where py >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python Launcher is required on the build computer.
    pause
    exit /b 1
)

echo.
echo [1/4] Preparing Python environment and AI models...
py -3.11 install.py
if errorlevel 1 goto failed

echo.
echo [2/4] Installing desktop build dependencies...
.venv\Scripts\python.exe -m pip install -r desktop\requirements.txt
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install pillow
if errorlevel 1 goto failed
.venv\Scripts\python.exe -m pip install pytest
if errorlevel 1 goto failed
.venv\Scripts\python.exe desktop\windows\complete_runtime.py
if errorlevel 1 goto failed
.venv\Scripts\python.exe desktop\windows\full_acceptance.py
if errorlevel 1 goto failed

if errorlevel 1 goto failed
.venv\Scripts\python.exe desktop\windows\create_icon.py
if errorlevel 1 goto failed

echo.
echo [3/4] Checking required model files...
if not exist models\vosk\ (
    echo ERROR: Vosk model directory is missing.
    goto failed
)

if not exist models\semantic\all-MiniLM-L6-v2\onnx\model.onnx (
    echo ERROR: MiniLM ONNX model is missing.
    goto failed
)

if not exist data\autobible.db (
    echo ERROR: Bible database is missing.
    goto failed
)

echo.
echo [4/4] Checking desktop build tools...
.venv\Scripts\python.exe -m PyInstaller --version
if errorlevel 1 goto failed

echo.
echo ==========================================
echo WINDOWS BUILD ENVIRONMENT PREPARED
echo ==========================================
echo You can now run build_windows.bat on Windows.
pause
exit /b 0

:failed
echo.
echo PREPARATION FAILED. Check the error above.
pause
exit /b 1
