@echo off
setlocal
set "SCRIPT=%~dp0m1v5_control.py"
set "URL=http://127.0.0.1:8765/"
set "PYW="
for %%P in (
    "C:\Program Files\Python314\pythonw.exe"
    "C:\Program Files\Python313\pythonw.exe"
    "C:\Program Files\Python312\pythonw.exe"
    "C:\Program Files\Python311\pythonw.exe"
) do if not defined PYW if exist %%~P set "PYW=%%~P"
if not defined PYW for /f "delims=" %%P in ('where pythonw.exe 2^>nul') do if not defined PYW set "PYW=%%P"
if not defined PYW set "PYW=pythonw.exe"

powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 '%URL%' | Out-Null); exit 0 } catch { exit 1 }"
if errorlevel 1 (
    start "" "%PYW%" "%SCRIPT%" serve --port 8765 --no-browser
    powershell -NoProfile -Command "for ($i=0; $i -lt 25; $i++) { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 '%URL%' | Out-Null; break } catch { Start-Sleep -Milliseconds 200 } }"
)
start "" "%URL%"
