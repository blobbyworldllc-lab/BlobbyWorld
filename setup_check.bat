@echo off
rem Paths are relative to this file's folder (the repo root), wherever it is cloned.
mkdir "%~dp0output\episode3" 2>nul
echo Directory created or already exists.
if exist "%~dp0output\episode3\song.mp3" (
    echo FOUND: song.mp3 exists. Proceeding.
) else (
    echo NOT FOUND: song.mp3 missing. STOP.
)
pause
