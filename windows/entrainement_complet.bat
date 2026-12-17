@echo off
rem Entrainement complet : 15 a 20 epoques, seuils, evaluation sur la validation, audit.
cd /d "%~dp0.."
set PYTHONUTF8=1
if not exist .venv\Scripts\python.exe (
  echo Environnement absent : lance d'abord windows\installer.bat
  pause
  exit /b 1
)
.venv\Scripts\python.exe run.py 
echo.
echo Termine. Resultats dans outputs\reports.
pause
