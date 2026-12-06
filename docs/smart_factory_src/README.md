# 스마트팩토리 2027 자료 생성 스크립트

| 파일 | 내용 |
|---|---|
| `content.js` | PPT 내용 (15개 분야: 쉬운 설명, 실행방안 TOP 5, 로드맵, 센서·부품, 목표, 예산, 팁) |
| `items_2027.py` | 엑셀 아이템 300개 (실행 방법, 센서·부품, 착수 시기, 기간, 난이도, 투자 규모, KPI) |
| `build_deck.js` | `../smart_factory_2027_guide.pptx` 생성 (pptxgenjs, react-icons, sharp 필요) |
| `build_xlsx.py` | `../smart_factory_2027_300.xlsx`, `../smart_factory_2027_300.md` 생성 (openpyxl 필요) |
| `build_html.py` + `html_template.html` | `../smart_factory_2027.html` 생성 (파일 하나, 브라우저로 열기) |

내용을 고칠 때는 `content.js` / `items_2027.py`만 수정하고 두 스크립트를 다시 실행하면 됩니다.
가격·효과 수치는 2026년 말 기준 대략적인 참고값입니다.
