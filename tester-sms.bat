@echo off
rem Envoie un SMS de test par OVH a ton numero.
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate
pip install -q -r requirements.txt
set /p NUMERO=Ton numero de portable (06...) : 
python -m app.essai_ovh %NUMERO%
pause
