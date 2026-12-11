@echo off
if /i "%~1"=="--prepare-only" (
    call "%~dp0Start-CSS.cmd" --coding-prepare
    exit /b
)
if /i "%~1"=="--check-gateway" (
    call "%~dp0Start-CSS.cmd" --december-check
    exit /b
)
call "%~dp0Start-CSS.cmd" --coding-input
exit /b %ERRORLEVEL%
