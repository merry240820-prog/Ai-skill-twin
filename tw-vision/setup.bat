@echo off
rem Windows 검사 PC용 셋업
cd /d %~dp0
python -m venv .venv
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
python -m twvision demo --out demo
if not exist config.yaml copy config.example.yaml config.yaml
python -m twvision setup -c config.yaml
echo 검사 시작: .venv\Scripts\activate.bat ^&^& python -m twvision run -c config.yaml --show
