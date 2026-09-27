@echo off
mkdir "C:\Users\movov\Videos\BlobbyWorld\output\episode3" 2>nul
echo Directory created or already exists.
if exist "C:\Users\movov\Videos\BlobbyWorld\output\episode3\song.mp3" (
    echo FOUND: song.mp3 exists. Proceeding.
) else (
    echo NOT FOUND: song.mp3 missing. STOP.
)
pause