@echo off
rem Starts BillBook without a console window.
cd /d "%~dp0"
start "" pythonw main.py
