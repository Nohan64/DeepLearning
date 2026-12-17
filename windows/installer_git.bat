@echo off
rem Installe Git pour Windows (avec Git Bash et la connexion GitHub) puis relie ce dossier au depot de l'equipe.
cd /d "%~dp0.."
set GIT="%ProgramFiles%\Git\cmd\git.exe"
if not exist %GIT% (
  echo Installation de Git pour Windows...
  winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements
)
if not exist %GIT% (
  echo Git n'a pas pu etre installe. Telecharge-le sur https://git-scm.com/download/win puis relance.
  pause
  exit /b 1
)
%GIT% config --global user.name "Hadi Al Serghani"
%GIT% config --global user.email "hadiserghani7@gmail.com"
%GIT% config --global init.defaultBranch main
if not exist .git (
  echo Liaison du dossier avec github.com/Nohan64/DeepLearning...
  %GIT% init
  %GIT% remote add origin https://github.com/Nohan64/DeepLearning.git
  %GIT% fetch origin main
  %GIT% reset origin/main
)
%GIT% status --short
echo.
echo Git est pret. Pour publier tes changements : double-clic sur windows\publier_sur_github.bat
pause
