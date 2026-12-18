@echo off
rem Affiche les SMS recus chez OVH (tes reponses).
cd /d "%~dp0"
call .venv\Scripts\activate
python -m app.essai_ovh reponses
pause
