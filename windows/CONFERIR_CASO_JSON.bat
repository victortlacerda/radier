@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
rem Arraste um .json: mostra o resumo e os avisos, sem abrir o PLAXIS.
cd /d "%~dp0.."
if "%~1"=="" (%PY% programa_radier.py exemplos\radier_exemplo_plaxis3d.json --so-conferir) else (%PY% programa_radier.py "%~1" --so-conferir)
pause
