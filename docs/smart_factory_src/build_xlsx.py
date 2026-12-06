"""전선공장 스마트팩토리 2027 실행계획 엑셀 + 마크다운 생성.

실행: python3 build_xlsx.py <출력 폴더>
  - items_2027.py (아이템 300개)와 content.js (PPT 내용: 센서·로드맵·목표)를 함께 사용
"""
import json
import math
import os
import subprocess
import sys

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

from items_2027 import COST, ITEMS, OWNER

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..")
XLSX = os.path.join(OUT_DIR, "smart_factory_2027_300.xlsx")
MD = os.path.join(OUT_DIR, "smart_factory_2027_300.md")

content = json.loads(subprocess.check_output(["node", "-e", "console.log(JSON.stringify(require('./content.js')))"], cwd=HERE))
CATS = content["categories"]

FONT = "맑은 고딕"  # 한글이 깨지지 않는 기본 업무용 글꼴
DARK, COPPER, LIGHT = "22313F", "C8642B", "F1F3F5"
INPUT_FILL = PatternFill("solid", fgColor="FFF4C2")
PHASE_FILL = {"준비": "D5E2F0", "시범": "F6DFAE", "확대": "EEC7AE", "정착": "C5E4DA"}
thin = Side(style="thin", color="D5DAE0")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
PLAN = "2027 실행계획"
LEGEND = "읽는 법"


def units(t):
    """대략적인 글자 폭 (엑셀 열 너비 단위)."""
    u = 0.0
    for ch in str(t):
        o = ord(ch)
        u += 1.85 if (0xAC00 <= o <= 0xD7A3 or 0x3130 <= o <= 0x318F or ch in "‘’“”·→×★") else 1.05
    return u


def fit_rows(ws, first_row, widths, min_h=18, line_h=14):
    """줄바꿈되는 칸 내용에 맞춰 행 높이를 정함 (열기 프로그램마다 자동 맞춤이 달라서)."""
    for row in ws.iter_rows(min_row=first_row, max_row=ws.max_row):
        need = 1
        for c in row:
            w = widths.get(c.column_letter)
            if c.value is None or w is None or str(c.value).startswith("="):
                continue
            n = sum(max(1, math.ceil(units(part) / max(1.0, w - 1.5))) for part in str(c.value).split("\n"))
            need = max(need, n)
        ws.row_dimensions[row[0].row].height = max(min_h, need * line_h + 6)


def f(bold=False, color="1E2329", size=10):
    return Font(name=FONT, bold=bold, color=color, size=size)


def header(ws, row, values, widths=None):
    for i, v in enumerate(values, 1):
        c = ws.cell(row=row, column=i, value=v)
        c.font = f(True, "FFFFFF")
        c.fill = PatternFill("solid", fgColor=DARK)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[ws.cell(row=row, column=i).column_letter].width = w
    ws.row_dimensions[row].height = 30


def body(c, wrap=True, center=False, bold=False, color="1E2329"):
    c.font = f(bold, color)
    c.alignment = Alignment(horizontal="center" if center else "left", vertical="center", wrap_text=wrap)
    c.border = BORDER


wb = Workbook()

# ---------------- 읽는 법 ----------------
ws0 = wb.active
ws0.title = LEGEND
ws0.column_dimensions["A"].width = 3
ws0.column_dimensions["B"].width = 26
for col in "CDEFGHIJ":
    ws0.column_dimensions[col].width = 13
ws0.column_dimensions["C"].width = 60
r = 2
ws0.cell(row=r, column=2, value="전선공장 스마트팩토리 2027 실행계획 — 아이템 300개").font = f(True, COPPER, 16)
r += 1
ws0.cell(row=r, column=2, value="15개 분야 × 20개 아이템마다 ‘어떻게 하는지 · 무엇이 필요한지 · 언제 · 얼마나’를 정리했어요. PPT ‘전선공장 스마트팩토리 2027 실행 가이드’와 함께 보세요.").font = f()
r += 2

ws0.cell(row=r, column=2, value="열(칸) 설명").font = f(True, DARK, 12)
r += 1
cols = [
    ("실행 방법", "이 아이템을 실제로 하는 순서·방법 (이렇게 해요)"),
    ("필요한 센서·부품·SW", "사야 하거나 준비할 센서·장비·프로그램"),
    ("착수 시기", "Q1~Q4 = 2027년 분기 / 2028+ = 2027년에는 검토·설계만 하고 2028년 이후 실행"),
    ("기간(개월)", "착수부터 효과 확인까지 걸리는 대략적인 기간"),
    ("난이도", "하: 우리 인력으로 가능 · 중: 외부 업체 일부 도움 · 상: 설비사·전문업체와 큰 변경"),
    ("투자 규모", "S / M / L / XL (아래 기준표). ‘금액대’ 열은 기준표에서 자동으로 찾아와요"),
    ("성과 지표(KPI)", "잘 됐는지 확인하는 숫자 목표 (예시값)"),
    ("바로 시작", "자동 계산: 난이도 ‘하’ + 투자 ‘S’ + 착수 Q1·Q2 이면 ★ 바로 시작"),
    ("진행 상태 · 담당자 · 메모", "노란 칸은 직접 채워 쓰는 칸이에요 (진행 상태는 목록에서 선택)"),
]
for k, v in cols:
    body(ws0.cell(row=r, column=2, value=k), bold=True)
    body(ws0.cell(row=r, column=3, value=v))
    r += 1
r += 1

ws0.cell(row=r, column=2, value="투자 규모 기준표").font = f(True, DARK, 12)
r += 1
for i, v in enumerate(["코드", "금액대 (2026년 말 기준 대략적인 참고값, 부가세·설치비 별도)"], 2):
    c = ws0.cell(row=r, column=i, value=v)
    c.font = f(True, "FFFFFF")
    c.fill = PatternFill("solid", fgColor=DARK)
    c.alignment = Alignment(horizontal="center", vertical="center")
    c.border = BORDER
r += 1
cost_first = r
for code, label in COST.items():
    body(ws0.cell(row=r, column=2, value=code), center=True, bold=True)
    body(ws0.cell(row=r, column=3, value=label))
    r += 1
cost_last = r - 1
ws0.cell(row=r, column=2, value="※ 금액은 공장 규모·사양·업체에 따라 크게 달라요. 실제 투자 전 견적과 시범 결과로 확인하세요.").font = f(color="5A6470")
r += 2

fit_rows(ws0, 4, {"C": 60})
ws0.sheet_view.showGridLines = False

# ---------------- 2027 실행계획 ----------------
ws = wb.create_sheet(PLAN)
heads = ["No", "분야", "아이템", "실행 방법 (이렇게 해요)", "필요한 센서·부품·SW", "착수 시기", "기간\n(개월)", "난이도", "투자\n규모",
         "투자 금액대", "성과 지표 (KPI)", "바로 시작", "담당 (제안)", "진행 상태", "메모"]
header(ws, 1, heads, [5, 17, 34, 46, 28, 9, 7, 7, 7, 14, 22, 12, 17, 11, 24])
n = 0
for cat, rows in ITEMS.items():
    assert len(rows) == 20, cat
    for item, how, parts, start, months, diff, cost, kpi in rows:
        assert start in ("Q1", "Q2", "Q3", "Q4", "2028+") and diff in ("하", "중", "상") and cost in COST, item
        n += 1
        rr = n + 1
        vals = [n, cat, item, how, parts, start, months, diff, cost,
                f"=IFERROR(VLOOKUP(I{rr},'{LEGEND}'!$B${cost_first}:$C${cost_last},2,FALSE),\"\")",
                kpi, f'=IF(AND(H{rr}="하",I{rr}="S",OR(F{rr}="Q1",F{rr}="Q2")),"★ 바로 시작","")',
                OWNER[cat[:2]], "미착수", None]
        for i, v in enumerate(vals, 1):
            c = ws.cell(row=rr, column=i, value=v)
            body(c, center=i in (1, 6, 7, 8, 9, 12, 14), bold=i == 3)
        for i in (14, 15):
            ws.cell(row=rr, column=i).fill = INPUT_FILL
assert n == 300
fit_rows(ws, 2, {"C": 34, "D": 46, "E": 28, "K": 22, "M": 17})
ws.freeze_panes = "D2"
ws.auto_filter.ref = f"A1:O{n + 1}"
dv = DataValidation(type="list", formula1='"미착수,진행중,완료,보류"', allow_blank=True, showDropDown=False)
ws.add_data_validation(dv)
dv.add(f"N2:N{n + 1}")
green = PatternFill("solid", fgColor="D9F0E6")
ws.conditional_formatting.add(f"L2:L{n + 1}", FormulaRule(formula=['LEFT($L2,1)="★"'], fill=green, font=Font(name=FONT, bold=True, color="1F8A70")))
ws.conditional_formatting.add(f"F2:F{n + 1}", FormulaRule(formula=['$F2="2028+"'], font=Font(name=FONT, color="8A94A0")))


# ---------------- 분야별 요약 (자동 계산) ----------------
wsS = wb.create_sheet("분야별 요약", 1)
wsS.cell(row=1, column=1, value="분야별 요약 — ‘2027 실행계획’ 시트에서 자동으로 세어요 (진행 상태를 바꾸면 ‘완료’ 수도 바뀌어요)").font = f(True, DARK, 12)
sum_cols = ["분야", "아이템 수", "★ 바로 시작", "Q1 착수", "Q2 착수", "Q3 착수", "Q4 착수", "2028+", "완료"]
for i, v in enumerate(sum_cols, 1):
    c = wsS.cell(row=3, column=i, value=v)
    c.font = f(True, "FFFFFF")
    c.fill = PatternFill("solid", fgColor=DARK)
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    c.border = BORDER
P = f"'{PLAN}'!"
r = 4
for cat in ITEMS:
    wsS.cell(row=r, column=1, value=cat)
    wsS.cell(row=r, column=2, value=f'=COUNTIFS({P}$B$2:$B$301,$A{r})')
    wsS.cell(row=r, column=3, value=f'=COUNTIFS({P}$B$2:$B$301,$A{r},{P}$L$2:$L$301,"★*")')
    for j, q in enumerate(["Q1", "Q2", "Q3", "Q4", "2028+"]):
        wsS.cell(row=r, column=4 + j, value=f'=COUNTIFS({P}$B$2:$B$301,$A{r},{P}$F$2:$F$301,"{q}")')
    wsS.cell(row=r, column=9, value=f'=COUNTIFS({P}$B$2:$B$301,$A{r},{P}$N$2:$N$301,"완료")')
    for col in range(1, 10):
        body(wsS.cell(row=r, column=col), center=col > 1, bold=col == 1)
    r += 1
wsS.cell(row=r, column=1, value="합계")
for col in range(2, 10):
    L = wsS.cell(row=r, column=col).column_letter
    wsS.cell(row=r, column=col, value=f"=SUM({L}4:{L}{r - 1})")
for col in range(1, 10):
    c = wsS.cell(row=r, column=col)
    body(c, center=col > 1, bold=True)
    c.fill = PatternFill("solid", fgColor=LIGHT)
wsS.column_dimensions["A"].width = 26
for col in "BCDEFGHI":
    wsS.column_dimensions[col].width = 12
wsS.row_dimensions[3].height = 30
wsS.sheet_view.showGridLines = False

# ---------------- 센서·부품 목록 ----------------
ws2 = wb.create_sheet("센서·부품 목록")
header(ws2, 1, ["분야", "센서·부품", "하는 일 (쉽게 말하면)", "어디에 · 몇 개", "참고 가격 (2026년 말, 대략)"], [20, 26, 46, 30, 30])
r = 2
for c_ in CATS:
    for nm, what, where, price in c_["sensors"]:
        for i, v in enumerate([f"{c_['no']} {c_['name']}", nm, what, where, price.replace("\n", " ")], 1):
            body(ws2.cell(row=r, column=i, value=v), bold=i == 2, color=COPPER if i == 5 else "1E2329")
        r += 1
ws2.cell(row=r + 1, column=1, value="※ 가격은 2026년 말 기준 대략적인 참고값(부가세·설치비 별도)이며 사양·수량·업체에 따라 달라요.").font = f(color="5A6470")
fit_rows(ws2, 2, {"A": 20, "B": 26, "C": 46, "D": 30, "E": 30})
ws2.freeze_panes = "B2"
ws2.auto_filter.ref = f"A1:E{r - 1}"

# ---------------- 2027 로드맵 ----------------
ws3 = wb.create_sheet("2027 로드맵")
header(ws3, 1, ["분야", "1분기 (1~3월)", "2분기 (4~6월)", "3분기 (7~9월)", "4분기 (10~12월)"], [22, 32, 32, 32, 32])
for i, c_ in enumerate(CATS, 2):
    body(ws3.cell(row=i, column=1, value=f"{c_['no']} {c_['name']}"), bold=True)
    for q in range(4):
        ph = c_["phases"][q]
        cell = ws3.cell(row=i, column=q + 2, value=f"[{ph}] " + " / ".join(c_["roadmap"][q]))
        body(cell)
        cell.fill = PatternFill("solid", fgColor=PHASE_FILL[ph])
r = len(CATS) + 3
ws3.cell(row=r, column=1, value="색깔 뜻").font = f(True)
for j, (ph, desc) in enumerate([("준비", "조사·설계"), ("시범", "1개 라인에서 시험"), ("확대", "여러 라인으로"), ("정착", "표준·교육")], 2):
    c = ws3.cell(row=r, column=j, value=f"{ph}: {desc}")
    c.font = f()
    c.fill = PatternFill("solid", fgColor=PHASE_FILL[ph])
fit_rows(ws3, 2, {"A": 22, "B": 32, "C": 32, "D": 32, "E": 32})
ws3.freeze_panes = "B2"

# ---------------- 목표·예산 ----------------
ws4 = wb.create_sheet("목표·예산")
header(ws4, 1, ["분야", "목표 1 (예시)", "목표 2 (예시)", "목표 3 (예시)", "파일럿 예산 (대략)", "꼭 알아둘 팁"], [22, 24, 24, 24, 34, 56])
for i, c_ in enumerate(CATS, 2):
    vals = [f"{c_['no']} {c_['name']}"] + [f"{a} {b}" for a, b in c_["kpis"]] + [c_["budget"], c_["tip"]]
    for j, v in enumerate(vals, 1):
        body(ws4.cell(row=i, column=j, value=v), bold=j == 1)
fit_rows(ws4, 2, {"A": 22, "B": 24, "C": 24, "D": 24, "E": 34, "F": 56})
ws4.freeze_panes = "B2"

for sh in wb.worksheets:
    sh.sheet_properties.tabColor = COPPER if sh.title == PLAN else DARK
    # 인쇄: A4 가로, 폭 맞춤, 머리글 행 반복
    sh.page_setup.orientation = "landscape"
    sh.page_setup.paperSize = sh.PAPERSIZE_A4
    sh.page_setup.fitToWidth = 1
    sh.page_setup.fitToHeight = 0
    sh.sheet_properties.pageSetUpPr.fitToPage = True
    sh.page_margins.left = sh.page_margins.right = 0.4
    if sh.title not in (LEGEND, "분야별 요약"):
        sh.print_title_rows = "1:1"
wb.calculation.fullCalcOnLoad = True
wb.save(XLSX)

# ---------------- 마크다운 ----------------
md = ["# 전선공장 스마트팩토리 2027 실행계획 — 아이템 300개", "",
      "- 착수 시기: Q1~Q4 = 2027년 분기, 2028+ = 2027년에는 검토·설계만",
      "- 난이도: 하(우리 인력) · 중(외부 일부 도움) · 상(설비사·전문업체)",
      "- 투자 규모: " + " · ".join(f"{k} {v}" for k, v in COST.items()) + " (2026년 말 기준 대략적인 참고값)",
      "- ★ = 바로 시작(난이도 하 + 투자 S + 착수 Q1·Q2)", ""]
n = 0
for cat, rows in ITEMS.items():
    md += [f"## {cat}", "", "| No | 아이템 | 실행 방법 | 센서·부품·SW | 착수 | 난이도 | 투자 | KPI |", "|---|---|---|---|---|---|---|---|"]
    for item, how, parts, start, months, diff, cost, kpi in rows:
        n += 1
        star = " ★" if diff == "하" and cost == "S" and start in ("Q1", "Q2") else ""
        md.append(f"| {n} | {item}{star} | {how} | {parts} | {start} ({months}개월) | {diff} | {cost} | {kpi} |")
    md.append("")
with open(MD, "w", encoding="utf-8") as fh:
    fh.write("\n".join(md))
print("wrote", XLSX, MD)
