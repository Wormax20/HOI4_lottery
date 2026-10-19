@echo off
python -X utf8 -B "%~dp0generate_handbook.py" --write
exit /b %errorlevel%
