@echo off
setlocal
set PYTHONIOENCODING=utf-8

rem 抖音在国内直连，不需要代理的话把下面的 --proxy 参数删掉即可。
set "PROXY_ARGS=--proxy http://127.0.0.1:7897"

echo [1/2] Downloading douyin videos ...
python "%~dp0douyin_download.py" --url-file "%~dp0douyin.txt" --out-dir "%~dp0downloads" %PROXY_ARGS%
if errorlevel 1 goto :fail

echo.
echo [2/2] Verifying files ...
python "%~dp0verify_videos.py" --dir "%~dp0downloads"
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
