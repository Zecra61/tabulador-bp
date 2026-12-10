@echo off
rem Tabulador BP: arranque con doble clic (arquitectura §7).
rem La primera vez crea el entorno de Python e instala las dependencias desde
rem vendor\wheels, sin internet. Despues abre el tabulador sin ventana negra.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if exist ".venv\instalado.ok" goto arrancar

rem Sin la marca, pero con un entorno que ya funciona (p. ej. creado a mano o
rem copiado de otro sitio): se pone la marca y se arranca, sin borrar nada.
if not exist ".venv\Scripts\pythonw.exe" goto instalar
".venv\Scripts\python.exe" -c "import flask, waitress, openpyxl" >nul 2>&1
if errorlevel 1 goto instalar
echo ok> ".venv\instalado.ok"
goto arrancar

:instalar
echo.
echo  Tabulador BP: preparando la primera vez (tarda un minuto)...
echo.
if exist ".venv" rmdir /s /q ".venv"

set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto crear_entorno
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto crear_entorno

echo  No encuentro Python 3.10 o posterior en este ordenador.
echo  Instalalo desde python.org (marcando "Add python.exe to PATH") y vuelve a probar.
pause
exit /b 1

:crear_entorno
%PY% -m venv .venv
if errorlevel 1 goto fallo_entorno

".venv\Scripts\python.exe" -m pip install --no-index --find-links vendor\wheels -r requirements.txt
if not errorlevel 1 goto instalado

echo.
echo  No se pudo instalar sin internet desde vendor\wheels. Probando por internet...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fallo_instalacion

:instalado
echo ok> ".venv\instalado.ok"

:arrancar
start "" ".venv\Scripts\pythonw.exe" -m tabulador
exit /b 0

:fallo_entorno
echo  No se pudo crear el entorno de Python (.venv).
pause
exit /b 1

:fallo_instalacion
echo  No se pudieron instalar las dependencias. Revisa el mensaje de arriba.
if exist ".venv" rmdir /s /q ".venv"
pause
exit /b 1
