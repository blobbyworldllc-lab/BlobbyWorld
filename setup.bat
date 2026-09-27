@echo off
echo ============================================================
echo  BLOBBY WORLD — First-Time Setup
echo ============================================================

:: Step 1: Create Python 3.12 virtual environment
echo.
echo [1/5] Setting up Python 3.12 virtual environment...
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 (
        echo   ERROR: Python 3.12 not found. Install from https://www.python.org/downloads/
        pause
        exit /b 1
    )
    echo   Virtual environment created: .venv
) else (
    echo   Virtual environment already exists — skipping creation
)

:: Step 2: Install Python dependencies into venv
echo.
echo [2/5] Installing Python packages into .venv...
.venv\Scripts\python.exe -m pip install --upgrade pip >nul 2>&1
.venv\Scripts\python.exe -m pip install manim moviepy edge-tts Pillow numpy scipy pydub mutagen
if errorlevel 1 (
    echo   ERROR: pip install failed. See output above.
    pause
    exit /b 1
)
echo   Packages installed OK

:: Step 3: Install FFmpeg
echo.
echo [3/5] Checking FFmpeg...
where ffmpeg >nul 2>&1
if %errorlevel% neq 0 (
    echo   FFmpeg NOT found. Installing via winget...
    winget install --id Gyan.FFmpeg --exact --accept-package-agreements --accept-source-agreements
) else (
    echo   FFmpeg found OK
)

:: Step 4: Check signature image
echo.
echo [4/5] Checking signature image...
if exist "branding\blobby_world_signature.png" (
    echo   Signature image OK
) else (
    echo   WARNING: Place BlobbyWorld.png as branding\blobby_world_signature.png
    echo   Without it, episodes will use a text fallback logo.
)

:: Step 5: Run dependency check
echo.
echo [5/5] Running system check...
.venv\Scripts\python.exe main.py --check

echo.
echo ============================================================
echo  Setup complete!  Use these commands to run BlobbyWorld:
echo.
echo    .venv\Scripts\python.exe main.py --idea "Blobby helps Wobble feel better"
echo    .venv\Scripts\python.exe main.py --check
echo ============================================================
pause
