@echo off
pushd "%~dp0..\..\AIGateway.CSS"
dotnet run --launch-profile Gemma4_December2026
set "CSS_GATEWAY_EXIT=%ERRORLEVEL%"
popd
pause
exit /b %CSS_GATEWAY_EXIT%
