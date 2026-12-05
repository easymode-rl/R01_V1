@echo off
setlocal
rem Source release of the #0659 challenger. Supports --bank-compose, --outcome-learn and --skill-switchboard.
where py.exe >nul 2>nul
if errorlevel 1 goto python
py -3 -B "%~dp0r01.py" %*
exit /b %errorlevel%
:python
python -B "%~dp0r01.py" %*
exit /b %errorlevel%
