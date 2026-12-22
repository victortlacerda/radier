@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Abre o app: radier, solo, calculo no PLAXIS 3D e resultados na mesma tela.
cd /d "%~dp0"
title App de radier - deixe esta janela aberta
%PY% app_radier.py %*
if errorlevel 1 pause
