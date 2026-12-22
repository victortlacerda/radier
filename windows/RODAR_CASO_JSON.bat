@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Arraste o JSON do app (_plaxis3d.json) ou um caso.json: monta, calcula e le os resultados.
cd /d "%~dp0.."
if "%~1"=="" (echo Arraste um .json sobre este arquivo. & pause & exit /b)
echo O projeto aberto no PLAXIS 3D vai ser fechado. Salve antes o que precisar.
pause
%PY% programa_radier.py "%~1"
pause
