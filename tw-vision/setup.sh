#!/usr/bin/env bash
# 검사 PC 초기 셋업: 가상환경 → 패키지 설치 → 자체 시험(demo) → 셋업 마법사
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
echo "== 1) 자체 시험: 합성 트리거 영상으로 양품 무알람 / 뒤집힘·꼬임 보빈 검출 확인 =="
python -m twvision demo --out demo
echo "== 2) 현장 셋업: 양품 생산 중에 실행 =="
[ -f config.yaml ] || cp config.example.yaml config.yaml
python -m twvision setup -c config.yaml
echo "== 완료. 검사 시작: . .venv/bin/activate && python -m twvision run -c config.yaml --show =="
