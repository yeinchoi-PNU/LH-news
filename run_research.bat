@echo off

rem LH-news: process "find department work" requests from the GitHub site right now (instead of waiting for 08:00),

rem then upload the results to GitHub. Double-click to run.

chcp 65001 > nul

cd /d "%~dp0"

set PATH=C:\Program Files\Git\cmd;%PATH%

if not exist data\logs mkdir data\logs

set LOG=data\logs\pc-run.log



echo ===== %date% %time% research start ===== >> %LOG%

git pull --rebase --autostash >> %LOG% 2>&1

py -X utf8 research.py

git add data\research data\research.js >> %LOG% 2>&1

git commit -m "research (PC) %date%" >> %LOG% 2>&1

git push >> %LOG% 2>&1

echo ===== %date% %time% research end ===== >> %LOG%

pause

