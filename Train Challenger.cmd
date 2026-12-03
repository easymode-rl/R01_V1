@echo off
setlocal
where py.exe >nul 2>nul
if errorlevel 1 goto python
py -3 -B "%~dp0r01.py" %*
exit /b %errorlevel%
:python
python -B "%~dp0r01.py" %*
exit /b %errorlevel%