@echo off
rem Publie les changements du dossier sur GitHub (jamais le jeu de base, l'audio, .venv ni les checkpoints : voir .gitignore).
cd /d "%~dp0.."
set GIT="%ProgramFiles%\Git\cmd\git.exe"
if not exist .git (
  echo Lance d'abord windows\installer_git.bat
  pause
  exit /b 1
)
%GIT% pull --rebase --autostash origin main
%GIT% add -A
%GIT% status --short
set /p MSG=Message du commit (ce que tu as change) : 
if "%MSG%"=="" set MSG=Mise a jour
%GIT% commit -m "%MSG%"
%GIT% push -u origin main
pause
