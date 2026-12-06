@echo off
rem Starts the widget without a console window. For error output, run: .venv\Scripts\python main.py
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
