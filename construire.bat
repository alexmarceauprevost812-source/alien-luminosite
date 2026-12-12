@echo off
rem Fabrique l'installateur sur ton propre PC (facultatif : GitHub le fait tout seul).
rem Il faut Python, puis Inno Setup :  winget install JRSoftware.InnoSetup
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller || goto :erreur
python -m PyInstaller --noconfirm --clean --windowed --name AlienLuminosite --icon logo.ico --add-data "boitier.png;." --add-data "logo.ico;." --add-data "profils;profils" alien_luminosite.py || goto :erreur
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
"%ISCC%" installateur\alien-luminosite.iss || goto :erreur
echo.
echo Installateur pret : dist\AlienLuminosite-Installateur.exe
pause
exit /b 0
:erreur
echo.
echo Quelque chose a manque. Lis le message au-dessus.
pause
exit /b 1
