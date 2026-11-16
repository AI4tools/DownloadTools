@echo off
setlocal
set PYTHONIOENCODING=utf-8

echo [1/2] Downloading torrents (aria2 engine) ...
python "%~dp0bt_download.py" --url-file "%~dp0bt.txt" --out-dir "%~dp0downloads"
if errorlevel 1 goto :fail

echo.
echo [2/2] Verifying downloaded files ...
python "%~dp0verify_torrent.py" --dir "%~dp0downloads"
if errorlevel 1 goto :fail

echo.
echo Done. Files are in "%~dp0downloads".
pause
exit /b 0

:fail
echo.
echo Something failed, see the output above.
pause
exit /b 1
