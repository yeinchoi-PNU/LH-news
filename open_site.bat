@echo off
rem LH-news: open the site on this PC (http://localhost:8780).
rem The "find department work" button works instantly here. Close this window to stop.
chcp 65001 > nul
cd /d "%~dp0"
start "" http://localhost:8780
py -X utf8 serve.py 8780
pause
