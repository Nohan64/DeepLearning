@echo off
rem Installe l'environnement d'entrainement (Python, PyTorch CUDA, bibliotheques). Double-clic.
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
