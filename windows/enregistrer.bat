@echo off
rem Ouvre la page d enregistrement (phrase, micro, fichier range tout seul). Usage : double-clic.
cd /d "%~dp0.."
set PYTHONUTF8=1
if not exist .venv\Scripts\python.exe (
  echo Environnement absent : lance d abord windows\installer.bat
  pause
  exit /b 1
)
set /p QUI=Ton prenom (Hadi, Noe ou Nohan) : 
.venv\Scripts\python.exe src\record_team.py --qui %QUI%
pause
