@echo off
rem Banks Client Register - the 06:00 daily run (register + job cards). Started by Windows Task Scheduler.
rem Reads only what changed since the last good run. Mailboxes are only ever read.
cd /d "%~dp0"
echo ===== %date% %time% >> output\daily_task.log
"C:\Users\maxwe\AppData\Local\Python\pythoncore-3.15-64\python.exe" register\run_all.py >> output\daily_task.log 2>&1
