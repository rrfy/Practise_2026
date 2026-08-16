@echo off
setlocal
cd /d "%~dp0"
python -m scripts.demo
if errorlevel 1 exit /b 1
python -m unittest discover -s tests -v
endlocal
