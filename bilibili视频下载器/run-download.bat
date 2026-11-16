@echo off
setlocal
set PYTHONIOENCODING=utf-8

echo [1/2] Downloading videos at 1080p (H.264 + AAC, MP4) ...
python "%~dp0download_1080p.py" --url-file "%~dp0videos.txt" --out-dir "%~dp0downloads"
if errorlevel 1 goto :fail

echo.
echo [2/2] Verifying resolution / codecs ...
python "%~dp0verify_videos.py" --dir "%~dp0downloads" --expect 3
if errorlevel 1 goto :fail

echo.
echo Done. Videos are in "%~dp0downloads".
pause
exit /b 0

:fail
echo.
echo Something failed, see the output above.
pause
exit /b 1
