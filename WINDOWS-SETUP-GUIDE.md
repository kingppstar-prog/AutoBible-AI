# AutoBible AI — Windows Build & Installation Guide

## What this package contains

- AutoBible AI frontend and backend
- Populated KJV Bible database
- Desktop application launcher
- PyInstaller Windows build configuration
- Inno Setup installer configuration
- Automated preparation and build scripts
- Backend tests and supporting files

## Requirements for the developer's Windows computer

- Windows 10 or Windows 11, 64-bit
- Python 3.11 (64-bit)
- Internet connection for initial dependency and AI model downloads
- Inno Setup 6
- Microsoft Edge WebView2 Runtime

## STEP 1 — Extract the project

1. Copy AutoBibleAI-Windows-Source.zip to Windows.
2. Extract the ZIP.
3. Open the extracted AutoBibleAI folder.
4. Confirm that desktop, backend, frontend and data folders exist.

## STEP 2 — Prepare the build environment

Open the desktop/windows folder.

Double-click:

prepare_windows_build.bat

Wait for dependency installation and model downloads to finish.

Do not close the window while preparation is running.

## STEP 3 — Build the desktop executable

Double-click:

build_windows.bat

Wait for PyInstaller to finish.

The expected executable is:

dist\AutoBibleAI.exe

## STEP 4 — Compile the installer

Install Inno Setup 6 if it is not already installed.

Make sure ISCC.exe is available in the Windows PATH.

Open desktop/windows and double-click:

build_installer.bat

The expected installer is:

desktop\windows\Output\AutoBibleAI-Setup.exe

## STEP 5 — Test installation

1. Install AutoBibleAI-Setup.exe.
2. Launch AutoBible AI from the desktop shortcut.
3. Confirm Genesis 1:1 loads.
4. Check that Bible navigation works.
5. Test preview and manual approval.
6. Test the microphone and live speech recognition.
7. Test audio devices and voice recognition.
8. Disconnect the internet and test offline Bible access.
9. Restart the application and confirm saved data remains.

## Important

This is a developer build process, not the end user's installation process.

End users should only need the final AutoBibleAI-Setup.exe.

The Windows executable and installer must be built and tested on Windows.

The initial preparation script downloads dependencies and AI models.
Do not assume the final installer is fully offline until WebView2,
microphone capture, speech recognition and offline operation have
been tested on a clean Windows installation.

Additional Bible translations will be distributed through the
official AutoBible AI website and imported into the application.
