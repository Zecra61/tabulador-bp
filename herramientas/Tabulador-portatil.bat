@echo off
rem Tabulador BP, version portatil (decision U9): no instala nada.
rem Usa el Python de la carpeta "python" y abre el tabulador en el navegador.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist "python\pythonw.exe" goto falta_python

start "" "python\pythonw.exe" -m tabulador
exit /b 0

:falta_python
echo.
echo  Falta la carpeta "python" junto a este archivo.
echo  Copia la carpeta del tabulador completa (con todo lo que tiene dentro).
echo.
pause
exit /b 1
