@echo off
rem Essai rapide du cross-encodeur : 200 paires, 1 epoque (quelques minutes).
cd /d "%~dp0.."
set PYTHONUTF8=1
if not exist .venv\Scripts\python.exe (
  echo Environnement absent : lance d'abord windows\installer.bat
  pause
  exit /b 1
)
.venv\Scripts\python.exe run.py --quick
echo.
echo Termine. Resultats dans outputs\reports.
pause
