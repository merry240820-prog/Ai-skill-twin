"""조립도 TWV-ASM-001 생성: A3 가로 SVG (단위 mm).

python cad/assembly_drawing.py [출력.svg]
→ node cad/render.js 로 PDF/PNG 변환.
치수는 기존 영상·보고서 기준 설계값이며, 설치 전 현장 실측 후 확정한다.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

# ---- 설계값 (mm) ----
H = 1050            # 바닥 ~ 라인 중심
R0, RD = 260, 16    # Former 소선 출구 반경, 다이 입구 반경
LEN = 1025          # 다이 입구 ~ Former 면
DI = 300            # 다이 입구 ~ 검사 위치
WD = 250            # 렌즈 앞면 ~ 소선
N = 18              # 보빈 수 (18 케이지)
RI = RD + (R0 - RD) * DI / LEN
ALPHA = math.degrees(math.atan((R0 - RD) / LEN))
HOOD_W, HOOD_H = 200, 190
SKIRT = WD - 60 - 50          # 스커트 하단 ~ 소선 50mm

out: list[str] = []
E = out.append


def t(x, y, s, size=2.6, anchor="start", weight=400, fill="#000"):
    s = s.replace("&", "&amp;").replace("<", "&lt;")
    E(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" fill="{fill}">{s}</text>')


def line(x1, y1, x2, y2, w=0.25, c="#000", dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    E(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{c}" stroke-width="{w}"{d}/>')


def poly(pts, w=0.35, fill="none", c="#000", close=True):
    p = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
    tag = "polygon" if close else "polyline"
    E(f'<{tag} points="{p}" fill="{fill}" stroke="{c}" stroke-width="{w}"/>')


def rect(x, y, w, h, sw=0.35, fill="none", c="#000"):
    E(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{fill}" stroke="{c}" stroke-width="{sw}"/>')


def circle(x, y, r, sw=0.3, fill="none", c="#000"):
    E(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{fill}" stroke="{c}" stroke-width="{sw}"/>')


def dim(x1, y1, x2, y2, label, off=4, size=2.3):
    """평행 치수선: (x1,y1)-(x2,y2), off 만큼 법선 방향으로."""
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1
    nx, ny = -dy / L, dx / L
    a1, b1 = x1 + nx * off, y1 + ny * off
    a2, b2 = x2 + nx * off, y2 + ny * off
    line(x1, y1, a1 + nx * 1.2, b1 + ny * 1.2, 0.15)
    line(x2, y2, a2 + nx * 1.2, b2 + ny * 1.2, 0.15)
    line(a1, b1, a2, b2, 0.18)
    for (px, py, sx) in ((a1, b1, 1), (a2, b2, -1)):
        ux, uy = dx / L * sx, dy / L * sx
        poly([(px, py), (px + ux * 2 + nx * 0.6, py + uy * 2 + ny * 0.6), (px + ux * 2 - nx * 0.6, py + uy * 2 - ny * 0.6)], 0.1, "#000")
    ang = math.degrees(math.atan2(dy, dx))
    if ang > 90 or ang < -90:
        ang += 180
    mx, my = (a1 + a2) / 2 + nx * 1.2, (b1 + b2) / 2 + ny * 1.2
    E(f'<text x="{mx:.2f}" y="{my:.2f}" font-size="{size}" text-anchor="middle" transform="rotate({ang:.2f} {mx:.2f} {my:.2f})">{label}</text>')


def balloon(x, y, n, tx, ty):
    line(x, y, tx, ty, 0.18)
    circle(tx, ty, 2.6, 0.3, "#fff")
    t(tx, ty + 0.95, str(n), 2.6, "middle", 700)


def frame():
    rect(5, 5, 410, 287, 0.7)
    rect(10, 10, 400, 277, 0.35)


# ======================================================================
# 1) 측면도 1:10 — 원점: 다이 입구 중심, 바닥 기준
def side_view():
    s = 0.1
    ox, oy = 45, 190           # 다이 입구(x=0), 바닥(y=0) 의 도면 좌표
    X = lambda x: ox + x * s
    Y = lambda y: oy - y * s
    t(15, 18, "측면도 (S=1:10)", 3.4, weight=700)
    line(12, Y(0), 215, Y(0), 0.5)                                         # 바닥
    line(X(-250), Y(H), X(1150), Y(H), 0.2, dash="6 1.5 1 1.5")            # 라인 중심
    t(X(1120), Y(H) - 1.2, "CL", 2.2)
    # 다이 스탠드 (기존, 가는 선)
    poly([(X(-190), Y(0)), (X(70), Y(0)), (X(70), Y(60)), (X(-20), Y(60)), (X(-20), Y(H - 180)), (X(-60), Y(H - 180)),
          (X(-60), Y(H + 180)), (X(-100), Y(H + 180)), (X(-100), Y(H - 180)), (X(-120), Y(H - 180)), (X(-120), Y(60)),
          (X(-190), Y(60))], 0.25, "#eef3ee", "#555")
    rect(X(-40), Y(H + 70), 40 * s, 140 * s, 0.3, "#c9d6ff")                # 다이
    # 다이 하류 연선
    rect(X(-250), Y(H + RD), 210 * s, 2 * RD * s, 0.25, "#ddd")
    # 팬 소선 (윗선/아랫선, 중간 몇 가닥)
    for r in (R0, -R0, R0 * 0.5, -R0 * 0.5):
        rr = RD if r > 0 else -RD
        line(X(0), Y(H + rr), X(LEN), Y(H + r), 0.25, "#333")
    # 뒤집힌 소선 강조 (위쪽)
    line(X(0), Y(H + RD), X(LEN), Y(H + R0), 0.5, "#d23a2a")
    # Former
    rect(X(LEN), Y(H + 340), 70 * s, 680 * s, 0.35, "#f1e3d6")
    t(X(LEN + 35), Y(H - 360), "Former (회전)", 2.4, "middle")
    # 엔코더
    rect(X(LEN + 120), Y(H + 45), 70 * s, 90 * s, 0.3, "#ddd")
    # 검사점과 모듈
    px, py = DI, H + RI
    nx, ny = -math.sin(math.radians(ALPHA)), math.cos(math.radians(ALPHA))
    ux, uy = ny, -nx                       # 모듈 가로 방향 (소선과 평행)
    hx, hy = px + nx * WD, py + ny * WD    # 보호창 중심
    def P(a, b):                           # 모듈 로컬 (가로 a, 높이 b) → 도면
        return X(hx + ux * a + nx * b), Y(hy + uy * a + ny * b)
    poly([P(-55, 0), P(55, 0), P(55, 60), P(-55, 60)], 0.3, "#d5d9df")             # 동축 조명
    poly([P(-16, 60), P(16, 60), P(16, 105), P(-16, 105)], 0.3, "#555")            # 렌즈
    poly([P(-15, 105), P(15, 105), P(15, 147), P(-15, 147)], 0.3, "#3d5bd9")       # 카메라
    poly([P(-100, -SKIRT), P(-100, HOOD_H), P(100, HOOD_H), P(100, -SKIRT)], 0.45, "none", "#000", False)  # 후드+스커트 외곽
    poly([P(-100, 0), P(-100, -SKIRT), P(100, -SKIRT), P(100, 0)], 0.2, "#22222255")  # 스커트
    line(*P(-100, 0), *P(100, 0), 0.2, dash="1 1")
    line(*P(-100, HOOD_H), *P(100, HOOD_H), 0.8)                                   # 상판
    # 광축
    line(*P(0, 147), X(px), Y(py), 0.18, "#1240e0", "3 1 1 1")
    circle(X(px), Y(py), 0.9, 0.2, "#d23a2a")
    # 브래킷: 다이 스탠드 상부 → 수직 포스트 → 수평 암 → 틸트 플레이트
    top = hy + ny * (HOOD_H + 40) + 30
    rect(X(-100), Y(top + 20), 40 * s, (top + 20 - (H + 180)) * s, 0.35, "#e6e8ec")
    rect(X(-100), Y(top + 20), (hx - (-100) + 60) * s, 40 * s, 0.35, "#e6e8ec")
    tpx, tpy = P(0, HOOD_H)
    line(tpx, tpy, tpx, Y(top - 20), 0.6)
    rect(tpx - 6, Y(top - 20), 12, 1.2, 0.3, "#bbb")
    # 치수
    dim(X(0), Y(H - 400), X(DI), Y(H - 400), f"{DI} (다이 입구 ~ 검사점)", 0)
    line(X(DI), Y(py), X(DI), Y(H - 405), 0.12, dash="1 1")
    line(X(0), Y(H), X(0), Y(H - 405), 0.12, dash="1 1")
    dim(X(px), Y(py), X(hx), Y(hy), f"WD {WD}", -4)
    dim(X(LEN + 230), Y(0), X(LEN + 230), Y(H), f"{H}", 4)
    dim(X(-230), Y(0), X(-230), Y(top + 20), f"{top + 20:.0f}", -4)
    dim(X(0), Y(H - 470), X(LEN), Y(H - 470), f"{LEN} (팬 길이)", 0)
    t(X(px) + 2, Y(py) + 4.5, f"R{RI:.0f} @검사점", 2.2)
    t(*P(110, 60), f"틸트 {ALPHA:.1f}° (소선면 수직)", 2.2)
    t(*P(110, -SKIRT + 10), f"스커트 하단~소선 50 이상", 2.2)
    # 풍선
    balloon(*P(15, 125), 1, *P(-150, 250))
    balloon(*P(16, 85), 2, *P(-150, 210))
    balloon(*P(55, 30), 4, *P(150, -40))
    balloon(*P(-100, 150), 7, *P(-150, 160))
    balloon(*P(-100, -SKIRT / 2), 9, *P(-160, -SKIRT / 2))
    balloon(tpx, Y(top - 20) + 0.6, 10, tpx + 18, Y(top - 20) + 6)
    balloon(X(hx), Y(top + 10), 11, X(hx) + 14, Y(top + 10) - 8)
    balloon(X(-80), Y(top + 10), 12, X(-80) + 12, Y(top + 10) - 9)
    balloon(X(-80), Y(H + 300), 13, X(-80) - 14, Y(H + 300))
    balloon(X(LEN + 155), Y(H), 14, X(LEN + 155) + 6, Y(H) - 14)
    balloon(X(-60), Y(H + 100), 16, X(-60) - 16, Y(H + 100) + 6)
    return top + 20


# ======================================================================
# 2) 단면 A-A 1:5 — 검사점에서 다이 쪽으로 본 단면
def section_view(top_mm):
    s = 0.2
    cx, cy = 262, 136
    X = lambda z: cx + z * s
    Y = lambda y: cy - y * s
    t(222, 18, "단면 A-A (S=1:5)", 3.4, weight=700)
    line(X(-150), Y(0), X(150), Y(0), 0.15, dash="6 1.5 1 1.5")
    line(X(0), Y(-110), X(0), Y(RI + WD + HOOD_H + 12), 0.15, dash="6 1.5 1 1.5")
    circle(X(0), Y(0), RI * s, 0.15, c="#888")
    for k in range(N):
        a = 2 * math.pi * k / N + math.pi / 2
        z, y = RI * math.cos(a), RI * math.sin(a)
        col = "#d23a2a" if k == 0 else "#999"
        E(f'<rect x="{X(z) - 0.52:.2f}" y="{Y(y) - 0.3:.2f}" width="1.04" height="0.6" fill="{col}" '
          f'transform="rotate({-math.degrees(a) + 90:.1f} {X(z):.2f} {Y(y):.2f})"/>')
    # 모듈 (단면은 틸트 무시, 12시 위)
    b0 = RI + WD
    rect(X(-55), Y(b0 + 60), 110 * s, 60 * s, 0.3, "#d5d9df")
    rect(X(-16), Y(b0 + 105), 32 * s, 45 * s, 0.3, "#555")
    rect(X(-15), Y(b0 + 147), 30 * s, 42 * s, 0.3, "#3d5bd9")
    poly([(X(-100), Y(b0 - SKIRT)), (X(-100), Y(b0 + HOOD_H)), (X(100), Y(b0 + HOOD_H)), (X(100), Y(b0 - SKIRT))], 0.45, "none", "#000", False)
    rect(X(-100), Y(b0), 200 * s, SKIRT * s, 0.2, "#22222255")
    line(X(0), Y(b0), X(0), Y(RI), 0.18, "#1240e0", "3 1 1 1")
    # 시야각 (단면 방향 시야 37mm)
    line(X(-18.5), Y(RI), X(0), Y(b0), 0.12, "#1240e0")
    line(X(18.5), Y(RI), X(0), Y(b0), 0.12, "#1240e0")
    dim(X(-100), Y(b0 + HOOD_H), X(100), Y(b0 + HOOD_H), "200 (후드)", -4)
    dim(X(110), Y(RI), X(110), Y(b0), f"{WD}", 4)
    dim(X(-110), Y(0), X(-110), Y(RI), f"R{RI:.0f}", -4)
    t(X(0), Y(RI) + 6.5, "12시 트리거 위치", 2.2, "middle", fill="#d23a2a")
    t(X(-100), Y(-105), f"보빈 {N}개 — 1회전 {N}장 촬영, 프레임 번호 = 보빈 번호", 2.2)


# ======================================================================
# 3) 상세 B 1:4 — 광학 스택
def detail_view():
    s = 0.2
    cx, cy = 360, 66
    X = lambda a: cx + a * s
    Y = lambda b: cy - b * s
    t(332, 18, "상세 B 광학부 (S=1:5)", 3.4, weight=700)
    rect(X(-100), Y(HOOD_H), 200 * s, 3 * s, 0.4, "#222")
    rect(X(-100), Y(HOOD_H), 3 * s, (HOOD_H + SKIRT) * s, 0.3, "#222")
    rect(X(97), Y(HOOD_H), 3 * s, (HOOD_H + SKIRT) * s, 0.3, "#222")
    E(f'<rect x="{X(-97):.2f}" y="{Y(HOOD_H - 3):.2f}" width="{194 * s:.2f}" height="{(HOOD_H - 3) * s:.2f}" fill="url(#flock)" stroke="none"/>')
    rect(X(-15), Y(147 + 42), 30 * s, 42 * s, 0.35, "#3d5bd9")
    rect(X(-16), Y(147), 32 * s, 42 * s, 0.35, "#555")
    rect(X(-18), Y(105), 36 * s, 6 * s, 0.3, "#9aa7ff")                  # 필터
    rect(X(-55), Y(60), 110 * s, 60 * s, 0.35, "#d5d9df")                # 동축 조명
    line(X(-30), Y(5), X(30), Y(55), 0.4, "#1240e0")                     # 하프미러
    rect(X(-55) - 4, Y(45), 4, 30 * s, 0.3, "#ff6b5a")                   # 측면 LED
    rect(X(-50), Y(0) - 0.2, 100 * s, 0.9, 0.3, "#bfe3ff")               # 보호창
    line(X(70), Y(-8), X(55), Y(-2), 0.4)
    circle(X(72), Y(-8), 1.2, 0.3, "#fff")                                # 에어퍼지
    rect(X(-100), Y(0), 3 * s, SKIRT * s, 0.3, "#111")
    rect(X(97), Y(0), 3 * s, SKIRT * s, 0.3, "#111")
    # 소선
    E(f'<polygon points="{X(-2.6 * 4):.2f},{Y(-SKIRT - 50):.2f} {X(2.6 * 4):.2f},{Y(-SKIRT - 50):.2f} '
      f'{X(1.8 * 4):.2f},{Y(-SKIRT - 62):.2f} {X(-1.8 * 4):.2f},{Y(-SKIRT - 62):.2f}" fill="#c9ced6" stroke="#000" stroke-width="0.3"/>')
    t(X(0), Y(-SKIRT - 70), "TW 단면 (×4 확대)", 2.0, "middle")
    for n, a, b, lab in ((1, 15, 170, "카메라"), (2, 16, 125, "렌즈 25mm"), (3, 18, 108, "PL + BP625 필터"), (4, 55, 30, "동축 조명"),
                         (5, 50, 0, "AR 보호창"), (6, 72, -30, "에어퍼지"), (8, -97, 140, "흑색 플로킹"), (9, -100, -40, "흑막 스커트")):
        bx = X(118) if a >= 0 else X(-128)
        balloon(X(a), Y(b), n, bx, Y(b))
        t(bx + (3.4 if a >= 0 else -3.4), Y(b) + 0.9, lab, 2.1, "start" if a >= 0 else "end")


# ======================================================================
# 4) 평면도 1:10 — 브래킷
def top_view():
    s = 0.1
    ox, oy = 45, 222
    X = lambda x: ox + x * s
    Z = lambda z: oy + z * s
    t(15, 204, "평면도 브래킷 (S=1:10)", 3.4, weight=700)
    rect(X(-120), Z(-180), 40 * s * 1.5, 360 * s, 0.25, "#eef3ee", "#555")
    rect(X(-100), Z(-20), 40 * s, 40 * s, 0.35, "#e6e8ec")
    rect(X(-100), Z(-20), 420 * s, 40 * s, 0.35, "#e6e8ec")
    rect(X(180), Z(-60), 120 * s, 120 * s, 0.35, "#f3f4f6")
    for z in (-40, 40):
        E(f'<rect x="{X(190):.2f}" y="{Z(z) - 0.45:.2f}" width="{100 * s:.2f}" height="0.9" rx="0.45" fill="none" stroke="#000" stroke-width="0.2"/>')
    rect(X(140), Z(-100), 200 * s, 200 * s, 0.2, "none", "#555")
    line(X(0), Z(-150), X(0), Z(150), 0.12, dash="1 1")
    line(X(-250), Z(0), X(480), Z(0), 0.15, dash="6 1.5 1 1.5")
    t(X(450), Z(0) - 1, "CL", 2.2)
    dim(X(190), Z(70), X(290), Z(70), "X 슬라이드 ±50 (장공 100)", 0, 2.0)
    t(15, 247, "가는 선: 후드 외곽 200×200 · 틸트 0~20° · 높이 ±50 (포스트 장공)", 2.0)
    balloon(X(240), Z(0), 11, X(240) + 10, Z(0) - 11)
    balloon(X(50), Z(0), 12, X(50), Z(0) - 11)
    balloon(X(-80), Z(10), 13, X(-80) - 10, Z(10) + 8)


# ======================================================================
BOM = [
    (1, "카메라", "GigE PoE 1.6MP 1440×1080 글로벌셔터, HW 트리거", 1, "구매"),
    (2, "렌즈", "25mm C-마운트 F4~5.6, 잠금나사", 1, "구매"),
    (3, "필터", "PL 필터 + 625nm 대역통과", 1, "구매"),
    (4, "동축 조명", "발광면 100×100, 적색 625nm, 스트로브", 1, "구매"),
    (5, "보호창", "AR 코팅 유리 t3, 110×110", 1, "구매"),
    (6, "에어퍼지 노즐", "Φ6 원터치, 레귤레이터 포함", 1, "구매"),
    (7, "차광 후드", "AL t3 200×200×190, 흑색 무광 아노다이징", 1, "가공"),
    (8, "흑색 플로킹 시트", "후드 내면 전체, 반사율 약 1%", 1, "구매"),
    (9, "흑막 스커트", "흑색 불투명 용접 차광막(난연 PVC, 무광) 4면", 1, "구매"),
    (10, "틸트 플레이트", "AL t10, 0~20° 각도 눈금, M6 고정", 1, "가공"),
    (11, "X 슬라이드 플레이트", "AL t10 120×120, 장공 100", 1, "가공"),
    (12, "수평 암", "AL 프로파일 40×40 L≈420", 1, "구매"),
    (13, "수직 포스트", "AL 프로파일 40×40 L≈600, 장공 ±50", 1, "구매"),
    (14, "엔코더", "1024 P/R + Z, 커플링·브래킷", 1, "구매"),
    (15, "스트로브 컨트롤러·박스", "펄스 10~20µs, 트리거 분주", 1, "구매"),
    (16, "다이 스탠드", "기존 설비 (고정 볼트 M10 신규 탭)", 1, "기존"),
]


def bom_and_title():
    x0, y0 = 222, 166
    cols = [0, 9, 42, 135, 146, 188]
    t(x0, y0 - 2, "부품표 (1세트)", 3.0, weight=700)
    rect(x0, y0, 188, 5 + 4.3 * len(BOM), 0.35)
    heads = ["번호", "품명", "규격 / 재질", "수량", "비고"]
    for i, hname in enumerate(heads):
        t(x0 + cols[i] + 1.5, y0 + 3.6, hname, 2.4, weight=700)
    line(x0, y0 + 5, x0 + 188, y0 + 5, 0.3)
    for j, row in enumerate(BOM):
        yy = y0 + 5 + 4.3 * (j + 1)
        for i, v in enumerate(row):
            t(x0 + cols[i] + 1.5 + (4 if i in (0, 3) else 0), yy - 1.2, str(v), 2.15, "middle" if i in (0, 3) else "start")
        line(x0, yy, x0 + 188, yy, 0.1)
    for c in cols[1:-1]:
        line(x0 + c, y0, x0 + c, y0 + 5 + 4.3 * len(BOM), 0.15)
    # 표제란
    ty = 252
    rect(222, ty, 188, 35, 0.5)
    line(222, ty + 12, 410, ty + 12, 0.3)
    line(222, ty + 24, 410, ty + 24, 0.2)
    for x in (282, 322, 362):
        line(x, ty + 12, x, ty + 35, 0.2)
    t(226, ty + 5.5, "90B 연선기 TW 뒤집힘 비전검사 모듈 — 조립도", 3.6, weight=700)
    t(226, ty + 10, "설치 위치: 다이 입구 상류 300mm, 팬 12시 상부 (18·24·30 케이지 각 1세트)", 2.3)
    for x, k, v in ((222, "도번", "TWV-ASM-001"), (282, "개정", "A"), (322, "척도", "NTS (표기 척도)"), (362, "단위", "mm")):
        t(x + 2, ty + 16, k, 2.0, fill="#555")
        t(x + 2, ty + 21.5, v, 2.8, weight=700)
    for x, k, v in ((222, "작성일", "2026-12-07"), (282, "작성", ""), (322, "검토", ""), (362, "승인", "")):
        t(x + 2, ty + 28, k, 2.0, fill="#555")
        t(x + 2, ty + 33, v, 2.6)


def notes():
    t(118, 205, "주기", 3.0, weight=700)
    ns = ["1. 치수는 기존 보고서·현장 영상 기준 설계값. 설치 전 다이~Former 간격,",
          "   팬 외곽, 가드 위치 실측 후 확정할 것.",
          "2. 후드·스커트 하단은 회전 소선 외곽(최대 반경)에서 50mm 이상 이격.",
          "3. 브래킷은 고정부(다이 스탠드)에만 체결. 회전부·가드에 체결 금지.",
          "4. 흑막은 흑색 불투명·무광·난연 제품. 투명 착색·광택 제품 사용 금지.",
          "5. 조명은 엔코더 분주 트리거로 소선 12시 통과 시 10~20µs 발광.",
          "6. 렌즈 광축은 소선 윗면에 수직(틸트 13.4°, 케이지별 조정).",
          "7. 케이지 회전 중 모듈 조정 금지. 조정은 정지·잠금 후 실시."]
    for i, n in enumerate(ns):
        t(118, 211 + i * 4.6, n, 2.25)


def build() -> str:
    head = ('<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297" '
            'font-family="Noto Sans KR, WenQuanYi Zen Hei, sans-serif">'
            '<defs><pattern id="flock" width="1.2" height="1.2" patternUnits="userSpaceOnUse">'
            '<rect width="1.2" height="1.2" fill="#2a2a2a"/><circle cx=".6" cy=".6" r=".25" fill="#444"/></pattern></defs>'
            '<rect width="420" height="297" fill="#fff"/>')
    out.clear()
    frame()
    top = side_view()
    section_view(top)
    detail_view()
    top_view()
    notes()
    bom_and_title()
    line(218, 12, 218, 285, 0.2, "#999")
    line(12, 198, 218, 198, 0.2, "#999")
    return head + "\n".join(out) + "</svg>"


if __name__ == "__main__":
    dst = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("TWV-ASM-001_assembly.svg"))
    dst.write_text(build(), encoding="utf-8")
    print(dst, f"검사점 반경 R{RI:.1f}, 틸트 {ALPHA:.1f}°")
