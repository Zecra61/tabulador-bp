@echo off
rem Crea en el escritorio el acceso directo «Tabulador BP» (arquitectura §7).
rem Se ejecuta una sola vez. Apunta a Tabulador.bat, ventana minimizada, con el icono de marca\.
chcp 65001 >nul
setlocal
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$escritorio = [Environment]::GetFolderPath('Desktop');" ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $escritorio 'Tabulador BP.lnk'));" ^
  "$s.TargetPath = (Join-Path (Get-Location) 'Tabulador.bat');" ^
  "$s.WorkingDirectory = (Get-Location).Path;" ^
  "$s.WindowStyle = 7;" ^
  "$s.IconLocation = (Join-Path (Get-Location) 'marca\icono.ico');" ^
  "$s.Description = 'Tabulador de torneos de debate BP';" ^
  "$s.Save(); Write-Host ('Acceso directo creado en ' + $escritorio)"
if errorlevel 1 (
  echo No se pudo crear el acceso directo.
  pause
  exit /b 1
)
pause
