@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3.8 not found. Install it from python.org - last version that supports Windows 7. & pause & exit /b 1)
python -c "import numpy" 2>nul || python -m pip install numpy
python engine_audio_import.py --gui %*
