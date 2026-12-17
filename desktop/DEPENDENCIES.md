# AutoBible AI Desktop Dependencies

## Core application
Installed by the root install.py:
- numpy
- onnxruntime
- tokenizers
- sounddevice
- vosk==0.3.45

## Desktop and packaging
Installed from desktop/requirements.txt:
- pywebview
- pyinstaller

## Important
- Build the Windows application on Windows.
- Do not run the Windows packaging process in Termux.
- Include the Vosk speech model and MiniLM model in the packaged application.
- The Windows installer must account for the Microsoft Edge WebView2 Runtime.
