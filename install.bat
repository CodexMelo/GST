@echo off
cd /d "%~dp0"

REM Seleciona um Python compativel (3.11-3.13). Python 3.14+ nao suporta onnxruntime.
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
    echo Instale o Python 3.12 em https://www.python.org/downloads/ e execute novamente.
    pause
    exit /b 1
)

echo Usando: %PYTHON%
%PYTHON% -m pip install --upgrade pip
%PYTHON% -m pip install -r requirements.txt
echo Instalacao concluida.
pause