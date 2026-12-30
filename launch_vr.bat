@echo off
rem Set GODOT to your Godot 4.8 binary. Without it the PATH and the Tools folder are searched.
if not defined GODOT for /f "delims=" %%G in ('where godot 2^>nul ^& dir /b /s "%USERPROFILE%\Tools\Godot_v4*_win64_console.exe" 2^>nul') do if not defined GODOT set "GODOT=%%G"
if not defined GODOT (echo Godot not found. Set the variable GODOT to the Godot 4.8 binary. & pause & exit /b 1)
"%GODOT%" --path "%~dp0." --xr-mode on -- --vr %*
