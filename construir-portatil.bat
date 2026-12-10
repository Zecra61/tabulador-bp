@echo off
rem Construye la version portatil en dist\TabuladorBP (decision U9).
rem Esa carpeta se copia tal cual a otro Windows y funciona sin instalar nada.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo  Abre primero el tabulador una vez con Tabulador.bat para que se instale.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m herramientas.construir_portatil
if errorlevel 1 (
  pause
  exit /b 1
)
echo.
echo  Lista: copia la carpeta dist\TabuladorBP entera al otro ordenador.
pause
