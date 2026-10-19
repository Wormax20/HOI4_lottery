@echo off
python -X utf8 -B "%~dp0generate_handbook.py" --check
exit /b %errorlevel%
