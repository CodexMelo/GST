@echo off
cd /d "%~dp0"

set "PYTHON="
for %%v in (3.12 3.13 3.11) do (
    if not defined PYTHON (
        py -%%v --version >nul 2>&1 && set "PYTHON=py -%%v"
    )
)
if not defined PYTHON (
    python --version 2>nul | findstr /R "3\.1[123]" >nul && set "PYTHON=python"
)
if not defined PYTHON (
    echo Nenhum Python compativel (3.11-3.13) encontrado.
    pause
    exit /b 1
)

%PYTHON% run.py
pause