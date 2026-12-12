@echo off
rem Double-clique sur ce fichier pour ouvrir Alien Luminosite.
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw alien_luminosite.py
) else (
    python alien_luminosite.py
    if errorlevel 1 pause
)
