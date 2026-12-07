// 요약 슬라이드 생성: node docs/build_deck.js <이미지폴더> <출력.pptx>
// 이미지: p_side.png(3D 측면), v_opt.png(반사 원리), asm.png(조립도)
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const IMG = process.argv[2], OUT = process.argv[3];
const THEME = {
  name: "TW Vision", headFontFace: "Malgun Gothic", bodyFontFace: "Malgun Gothic",
  colors: { dk1: "141A2B", lt1: "FFFFFF", dk2: "0E1733", lt2: "EEF2FF", accent1: "1240E0", accent2: "D23A2A",
            accent3: "118A4E", accent4: "F2C200", accent5: "6F86B8", accent6: "4A5068", hlink: "1240E0", folHlink: "6F86B8" },
};
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";            // 13.33 x 7.5
pres.title = "90B TW 뒤집힘 비전검사 — 다이·Former 사이 설치안";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
const C = pres.SchemeColor;

pres.defineSlideMaster({ title: "TITLE", background: { color: C.text2 },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.7, y: 2.3, w: 11.9, h: 1.6, fontSize: 40, bold: true, color: C.background1, valign: "bottom" }, text: "" } },
            { placeholder: { options: { name: "body", type: "body", x: 0.7, y: 4.1, w: 11.9, h: 1.4, fontSize: 18, color: "CADCFC", valign: "top" }, text: "" } }] });
pres.defineSlideMaster({ title: "CONTENT", background: { color: C.background1 }, slideNumber: { x: 12.4, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent6 },
  objects: [{ placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.85, fontSize: 30, bold: true, color: C.text1, valign: "middle" }, text: "" } },
            { text: { text: "90B TW 뒤집힘 비전검사 · 검토안", options: { x: 0.6, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent6 } } }] });

const T = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, fontSize: 14, color: C.text1, valign: "top", margin: 0 }, o));
const card = (s, x, y, w, h, fill, name) => s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
const dot = (s, x, y, n, fill) => { s.addShape(pres.shapes.OVAL, { x, y, w: 0.5, h: 0.5, fill: { color: fill }, line: { color: fill } });
  T(s, String(n), { x, y, w: 0.5, h: 0.5, align: "center", valign: "middle", fontSize: 16, bold: true, color: C.background1 }); };

// 1. 표지
pres.addSection({ title: "개요" });
let s = pres.addSlide({ masterName: "TITLE", sectionTitle: "개요" });
s.addText("90B 연선기 TW 선재 뒤집힘 비전검사", { placeholder: "title" });
s.addText("다이–Former 사이 설치안 · 장비 사양 · 난반사 대책 · 조립도\n2026.12.07 검토안", { placeholder: "body" });
s.addNotes("검출 위치를 다이 출구에서 다이–Former 사이(연선 전)로 옮긴 수정안입니다.");

// 2. 요약
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "개요" });
s.addText("연선 전에 소선마다 검사해 폐기 없이 즉시 조치", { placeholder: "title" });
const stats = [["300mm", "다이 입구 상류 검사 위치\n(연선 전, 팬 12시 상부)"], ["보빈 번호", "1회전 18~30장 촬영\n뒤집힌 보빈을 지목"], ["~4천만원", "3세트 개략 추정\n(키엔스안 3억원)"]];
stats.forEach(([big, small], i) => {
  const x = 0.6 + i * 4.1;
  card(s, x, 1.5, 3.8, 2.4, "EEF2FF", "stat" + i);
  T(s, big, { x: x + 0.3, y: 1.75, w: 3.2, h: 1.0, fontSize: 40, bold: true, color: C.accent1 });
  T(s, small, { x: x + 0.3, y: 2.8, w: 3.2, h: 0.9, fontSize: 14, color: C.accent6 });
});
T(s, [
  { text: "다이 출구 검사는 이미 연선된 뒤라 불량을 찾아도 폐기 — 검사 위치를 다이 앞으로 이동", options: { bullet: true, breakLine: true } },
  { text: "카메라는 고정, 케이지 엔코더로 소선이 12시에 올 때마다 촬영 (회전 카메라 불필요)", options: { bullet: true, breakLine: true } },
  { text: "알루미늄 난반사는 동축 조명 + 흑색 무광 후드·흑막 스커트로 차단", options: { bullet: true, breakLine: true } },
  { text: "합성 영상 검증 완료, 실제 트리거 영상으로 현장 검증이 다음 단계", options: { bullet: true } },
], { x: 0.6, y: 4.3, w: 12.1, h: 2.4, fontSize: 16, paraSpaceAfter: 8 });

// 3. 위치 변경
pres.addSection({ title: "설치안" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "설치안" });
s.addText("검출 위치를 다이 출구에서 다이–Former 사이로 변경", { placeholder: "title" });
s.addImage({ path: path.join(IMG, "p_side.png"), x: 0.6, y: 1.4, w: 5.9, h: 5.24, altText: "다이와 Former 사이 팬 상부에 설치한 검사 모듈 3D 측면도" });
card(s, 6.9, 1.4, 5.8, 2.4, "F4F4F6", "before");
T(s, "기존안 · 다이 출구", { x: 7.2, y: 1.6, w: 5.2, h: 0.4, fontSize: 18, bold: true, color: C.accent6 });
T(s, "연선이 끝난 도체를 검사 → 불량을 찾아도 해당 구간 탈피·재연선 또는 스크랩. 확인 자체가 손실 최소화로 이어지지 않음.", { x: 7.2, y: 2.1, w: 5.2, h: 1.5, fontSize: 14 });
card(s, 6.9, 4.1, 5.8, 2.55, "EEF2FF", "after");
T(s, "변경안 · 다이 입구 상류 300mm", { x: 7.2, y: 4.3, w: 5.2, h: 0.4, fontSize: 18, bold: true, color: C.accent1 });
T(s, "연선 전 소선을 1가닥씩 검사 → 뒤집힘 즉시 설비 정지, 해당 보빈만 조치. 보고서의 '불량 즉시 정지 시 빠르게 수리 대처 가능' 조건을 충족.", { x: 7.2, y: 4.8, w: 5.2, h: 1.7, fontSize: 14 });

// 4. 원리 + 난반사
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "설치안" });
s.addText("동축 조명과 흑막으로 경사면만 검게 만든다", { placeholder: "title" });
s.addImage({ path: path.join(IMG, "v_opt.png"), x: 0.6, y: 1.4, w: 6.6, h: 3.55, altText: "정상과 뒤집힌 TW 소선의 동축 조명 반사 비교" });
T(s, [
  { text: "정상: 넓은 바깥 면(a=5.2)이 카메라를 정면으로 봐서 통째로 밝다", options: { bullet: true, breakLine: true } },
  { text: "뒤집힘: 좁은 면(b=3.6)만 밝고 경사면은 주변(흑막)을 비춰 검다 → 밝은 폭 비율 0.93 → 0.71", options: { bullet: true, breakLine: true } },
  { text: "90° 꼬임: 옆면이 보여 폭 자체가 5.2 → 3.0mm", options: { bullet: true, breakLine: true } },
  { text: "알루미늄은 거울처럼 주변을 비추므로, 주변을 흑색 무광으로 감싸는 것이 핵심", options: { bullet: true } },
], { x: 7.5, y: 1.5, w: 5.2, h: 3.5, fontSize: 15, paraSpaceAfter: 8 });
[["동축 조명", "카메라 축과 같은 방향 조명. 정면 평면만 반사가 되돌아옴"], ["흑색 차광 후드·흑막", "주변 반사·공장 조명 차단. 경사면을 검게"], ["625nm 필터 + PL", "주변 백색광 차단, 잔여 반사 미세 조정"]].forEach(([h, b], i) => {
  const x = 0.6 + i * 4.1; card(s, x, 5.25, 3.8, 1.45, "EEF2FF", "m" + i); dot(s, x + 0.2, 5.45, i + 1, C.accent1);
  T(s, h, { x: x + 0.85, y: 5.47, w: 2.8, h: 0.4, fontSize: 15, bold: true });
  T(s, b, { x: x + 0.85, y: 5.9, w: 2.8, h: 0.75, fontSize: 12, color: C.accent6 });
});

// 5. 차광 재질
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "설치안" });
s.addText("차광 재질 제안 — 흑색·무광·불투명", { placeholder: "title" });
const hd = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: "0E1733" } } });
s.addTable([
  [hd("위치"), hd("재질"), hd("이유")],
  ["후드 내부 · 렌즈 주변", "흑색 플로킹(벨벳) 시트, 반사율 약 1%", "렌즈 바로 앞 반사광 제거, 접착식·교체 쉬움"],
  ["후드 · 브래킷 본체", "AL 흑색 무광 아노다이징 (또는 흑색 무광 분체도장)", "금속 광택 제거, 유분 세척 가능"],
  ["후드 하부 스커트", "흑색 불투명 용접 차광막 (난연 PVC, 엠보 무광)", "공장 조명·주변 반사 차단, 유연해서 소선 접촉 시 손상 없음"],
  ["렌즈 앞", "AR 코팅 보호창 + 625nm 대역통과 + PL 필터, 에어퍼지", "분진·유분 보호, 주변광 차단, 잔여 반사 조정"],
], { x: 0.6, y: 1.5, w: 12.1, colW: [2.6, 4.9, 4.6], fontSize: 14, fontFace: "Malgun Gothic", color: "141A2B", border: { type: "solid", pt: 0.5, color: "D5DCF5" }, rowH: 0.75, valign: "middle", margin: 0.08 });
card(s, 0.6, 5.6, 12.1, 1.0, "FDECEA", "warn");
T(s, "주의: 용접 차광막은 투명 적색·녹색 제품이 많음 → 반드시 흑색 불투명·무광으로 지정. 광택 PVC는 그 자체가 반사원. 스커트 하단은 회전 소선 외곽에서 50mm 이상 이격.", { x: 0.9, y: 5.75, w: 11.5, h: 0.75, fontSize: 14, color: C.accent2 });

// 6. 장비 사양
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "설치안" });
s.addText("장비 사양 제안 (케이지 1개당 1세트)", { placeholder: "title" });
s.addTable([
  [hd("구성"), hd("권장 사양"), hd("비고")],
  ["카메라", "GigE PoE 1.6MP 1440×1080 글로벌셔터, 200fps↑, HW 트리거", "2.3MP급 가능"],
  ["렌즈", "25mm C-마운트 F4~5.6 · WD 250mm → 시야 50×37mm, 35µm/px", "뒤집힘 폭 차이 약 46px"],
  ["조명", "대형 동축 조명(100×100) 적색 625nm, 스트로브 10~20µs", "준동축 바 조명 2개 대안"],
  ["엔코더", "케이지 축 1024~2048 P/R + Z, 보빈 수만큼 분주 트리거", "간이: 레이저 센서 + 원점 센서"],
  ["차광", "흑색 아노다이징 후드 + 플로킹 + 흑막 스커트", "조립도 7~9번"],
  ["브래킷", "다이 스탠드 고정, X ±50 · 높이 ±50 · 틸트 0~20°", "회전부·가드 체결 금지"],
  ["검사 PC · PLC", "산업용 PC 1대(3세트 공용), Modbus TCP 정지 + 보빈 번호", "프로그램 tw-vision"],
], { x: 0.6, y: 1.45, w: 12.1, colW: [1.9, 6.9, 3.3], fontSize: 13, fontFace: "Malgun Gothic", color: "141A2B", border: { type: "solid", pt: 0.5, color: "D5DCF5" }, rowH: 0.6, valign: "middle", margin: 0.08 });
T(s, "18 케이지 75RPM 기준: 검사 위치 반경 87mm, 소선 통과 0.69m/s, 트리거 22.5장/초, 노출 25µs 이하", { x: 0.6, y: 6.45, w: 12.1, h: 0.4, fontSize: 12, color: C.accent6 });

// 7. 조립도
pres.addSection({ title: "도면" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "도면" });
s.addText("조립도 TWV-ASM-001 (A3, 첨부 PDF)", { placeholder: "title" });
s.addImage({ path: path.join(IMG, "asm.png"), x: 2.76, y: 1.3, w: 7.81, h: 5.53, altText: "검사 모듈 조립도: 측면도, 단면 A-A, 광학부 상세, 브래킷 평면도, 부품표" });

// 8. 프로그램
pres.addSection({ title: "프로그램·다음 단계" });
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "프로그램·다음 단계" });
s.addText("셋업 마법사로 보빈별 기준값을 학습해 판정", { placeholder: "title" });
[["설치·자체 시험", "setup.sh 실행 → 합성 영상으로 동작 확인"], ["트리거 영상 수집", "양품 생산 중 5회전 이상 촬영"], ["자동 보정·학습", "px/mm·ROI 자동, 보빈별 폭·평면 비율 학습"], ["검사·정지", "같은 보빈 3회전 중 2회 NG → 보빈 번호와 함께 PLC 정지"]].forEach(([h, b], i) => {
  const x = 0.6 + i * 3.08; card(s, x, 1.5, 2.85, 2.2, "EEF2FF", "step" + i); dot(s, x + 0.2, 1.7, i + 1, C.accent1);
  T(s, h, { x: x + 0.2, y: 2.35, w: 2.5, h: 0.45, fontSize: 16, bold: true });
  T(s, b, { x: x + 0.2, y: 2.85, w: 2.5, h: 0.8, fontSize: 12, color: C.accent6 });
});
T(s, "합성 영상 검증 결과", { x: 0.6, y: 4.1, w: 6, h: 0.45, fontSize: 18, bold: true });
[["0건", "양품 144장 오알람"], ["2회전", "7번 보빈 뒤집힘 알람"], ["2회전", "12번 보빈 꼬임 알람"]].forEach(([big, small], i) => {
  const x = 0.6 + i * 4.1;
  T(s, big, { x, y: 4.6, w: 3.8, h: 0.9, fontSize: 36, bold: true, color: i ? C.accent2 : C.accent3 });
  T(s, small, { x, y: 5.5, w: 3.8, h: 0.4, fontSize: 14, color: C.accent6 });
});
T(s, "실제 불량 영상 검증 전. 알람까지 약 1.6초(75RPM), 그동안 연선 진행 약 0.45m — 설비 제동거리는 별도 확인 필요.", { x: 0.6, y: 6.2, w: 12.1, h: 0.5, fontSize: 12, color: C.accent6 });

// 9. 비용 + 다음 단계
s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "프로그램·다음 단계" });
s.addText("범용 장비로 업체안 대비 비용 절감, 현장 검증부터", { placeholder: "title" });
s.addChart(pres.charts.BAR, [{ name: "3대 비용(백만원)", labels: ["키엔스 VS-L", "프로센 RF627", "코그넥스 IS2802M", "본 제안(상한)"], values: [300, 144, 40.8, 40] }], {
  x: 0.6, y: 1.4, w: 6.4, h: 4.6, barDir: "bar", showTitle: true, title: "3세트 비용 (백만원)", titleFontSize: 14, titleFontFace: "+mn-lt", titleColor: "141A2B",
  chartColors: ["6F86B8", "6F86B8", "6F86B8", "1240E0"], showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt", dataLabelColor: "141A2B",
  catAxisLabelFontFace: "+mn-lt", catAxisLabelFontSize: 12, catAxisLabelColor: "4A5068", valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" }, showLegend: false });
T(s, "업체안 금액은 기존 테스트 보고서 기준, 코그넥스는 인라인 검출 실패. 본 제안은 부품 시장가 개략 추정(견적 전).", { x: 0.6, y: 6.1, w: 6.4, h: 0.6, fontSize: 11, color: C.accent6 });
T(s, "다음 단계", { x: 7.4, y: 1.4, w: 5.3, h: 0.45, fontSize: 18, bold: true });
T(s, [
  { text: "다이~Former 간격, 팬 외곽, 가드 위치 실측 → 조립도 치수 확정", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "카메라 1대 + 동축 조명 + 흑막으로 18 케이지 시험 장착", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "엔코더 트리거 영상 5회전 수집 → 셋업·양품 오알람 확인", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "일부러 뒤집은 소선 1가닥으로 검출 확인", options: { bullet: { type: "number" }, breakLine: true } },
  { text: "PLC 정지 연동 후 24·30 케이지 확대", options: { bullet: { type: "number" } } },
], { x: 7.4, y: 1.95, w: 5.3, h: 4.6, fontSize: 15, paraSpaceAfter: 10 });

(async () => { await pres.writeFile({ fileName: OUT }); await applyTheme(OUT, THEME); console.log("written", OUT); })();
