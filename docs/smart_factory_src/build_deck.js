// 전선공장 스마트팩토리 2027 실행 가이드 (PowerPoint) 생성 스크립트
// 실행: NODE_PATH=<pptxgenjs·react-icons·sharp 설치 폴더>/node_modules PPTX_SKILL=<pptx 스킬 폴더> node build_deck.js <출력.pptx>
const pptxgen = require('pptxgenjs');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const sharp = require('sharp');
const ICONS = { ...require('react-icons/fa'), ...require('react-icons/gi'), ...require('react-icons/tb') };
const JSZip = require(require.resolve('jszip', { paths: [require.resolve('pptxgenjs')] }));
const fs = require('fs');
const { applyTheme } = require(process.env.PPTX_SKILL + '/scripts/apply_theme.js');
const { categories } = require('./content.js');

const OUT = process.argv[2] || 'smart_factory_2027_guide.pptx';
const FONT = 'Malgun Gothic';
const THEME = {
  name: 'Copper Wire',
  headFontFace: FONT,
  bodyFontFace: FONT,
  colors: {
    dk1: '1E2329', lt1: 'FFFFFF', dk2: '22313F', lt2: 'F1F3F5',
    accent1: 'C8642B', accent2: '1F8A70', accent3: '2F6DB5', accent4: 'E0A030', accent5: '7A55B0', accent6: 'D04848',
    hlink: '2F6DB5', folHlink: '7A55B0',
  },
};
const HEX = THEME.colors;
const FOOTER = '전선공장 스마트팩토리 2027 실행 가이드';
const QUARTERS = ['1분기 (1~3월)', '2분기 (4~6월)', '3분기 (7~9월)', '4분기 (10~12월)'];
const QSHORT = ['1분기', '2분기', '3분기', '4분기'];

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE'; // 13.333 x 7.5 in
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
pres.title = FOOTER;
pres.author = 'DX 추진팀';
pres.subject = '15개 분야 실행방안·로드맵·센서/부품';
const C = pres.SchemeColor;
const PHASE = {
  준비: { color: C.accent3, t: 80, label: '준비 (조사·설계)' },
  시범: { color: C.accent4, t: 62, label: '시범 (1개 라인)' },
  확대: { color: C.accent1, t: 62, label: '확대 (여러 라인)' },
  정착: { color: C.accent2, t: 68, label: '정착 (표준·교육)' },
};

// ---------- 레이아웃 ----------
pres.defineSlideMaster({
  title: 'TITLE_DARK',
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.8, y: 1.35, w: 11.7, h: 1.5, fontSize: 40, bold: true, color: C.background1, valign: 'bottom', align: 'left', margin: 0 }, text: '' } },
    { placeholder: { options: { name: 'body', type: 'body', x: 0.8, y: 3.05, w: 11.7, h: 1.2, fontSize: 20, color: C.background2, valign: 'top', align: 'left', margin: 0 }, text: '' } },
  ],
});
pres.defineSlideMaster({
  title: 'CLOSING_DARK',
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: 'title', type: 'title', x: 0.6, y: 0.5, w: 12.13, h: 0.9, fontSize: 32, bold: true, color: C.background1, valign: 'middle', align: 'left', margin: 0 }, text: '' } },
  ],
});
for (const [name, x] of [['CONTENT', 0.6], ['CATEGORY', 1.55]]) {
  pres.defineSlideMaster({
    title: name,
    background: { color: C.background1 },
    margin: [0.4, 0.6, 0.5, 0.6],
    objects: [
      { placeholder: { options: { name: 'title', type: 'title', x, y: 0.38, w: 12.73 - x, h: 0.75, fontSize: 28, bold: true, color: C.text1, valign: 'middle', align: 'left', margin: 0 }, text: '' } },
      { text: { text: FOOTER, options: { x: 0.6, y: 7.1, w: 8, h: 0.26, fontSize: 10, color: C.text2, margin: 0 } } },
    ],
    slideNumber: { x: 12.13, y: 7.1, w: 0.6, h: 0.26, fontSize: 10, color: C.text2, align: 'right', margin: 0 },
  });
}

// ---------- 도우미 ----------
const iconCache = new Map();
async function icon(name, hex = 'FFFFFF') {
  const key = name + '|' + hex;
  if (!iconCache.has(key)) {
    const Comp = ICONS[name];
    if (!Comp) throw new Error('아이콘 없음: ' + name);
    const svg = renderToStaticMarkup(React.createElement(Comp, { size: 256, color: '#' + hex })).replace(/currentColor/g, '#' + hex);
    const buf = await sharp(Buffer.from(svg), { density: 288 }).resize(256, 256, { fit: 'contain', background: { r: 0, g: 0, b: 0, alpha: 0 } }).png().toBuffer();
    iconCache.set(key, 'image/png;base64,' + buf.toString('base64'));
  }
  return iconCache.get(key);
}
function text(slide, t, o) {
  slide.addText(t, { isTextBox: true, margin: 0, valign: 'top', align: 'left', fontSize: 14, color: C.text1, lang: 'ko-KR', ...o });
}
function box(slide, o) {
  const { x, y, w, h, color = C.background2, t = 0, r = 0.1, name } = o;
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: r, fill: { color, transparency: t }, line: { type: 'none' }, objectName: name });
}
async function iconCircle(slide, o) {
  const { x, y, d, fill = C.accent1, name, hex = 'FFFFFF', pad = 0.22, alt = '' } = o;
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: 'none' } });
  const s = d * (1 - 2 * pad);
  slide.addImage({ data: await icon(name, hex), x: x + d * pad, y: y + d * pad, w: s, h: s, altText: alt });
}
function numCircle(slide, n, o) {
  const { x, y, d, fill = C.accent1, color = C.background1, fontSize = 13 } = o;
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: 'none' } });
  text(slide, String(n), { x, y, w: d, h: d, align: 'center', valign: 'middle', bold: true, fontSize, color });
}
function badge(slide, no) { numCircle(slide, no, { x: 0.6, y: 0.4, d: 0.72, fontSize: 20 }); }
const title = (slide, t) => slide.addText(t, { placeholder: 'title', lang: 'ko-KR' });

// ---------- 1. 표지 ----------
async function slideCover() {
  const s = pres.addSlide({ masterName: 'TITLE_DARK', sectionTitle: '시작하기' });
  title(s, '전선공장 스마트팩토리 2027 실행 가이드');
  s.addText([
    { text: '15개 분야별 실행방안 · 로드맵 · 필요한 센서와 부품', options: { breakLine: true } },
    { text: '초등학생도 이해할 수 있게 쉽게 풀었어요' },
  ], { placeholder: 'body', lang: 'ko-KR' });
  const steps = [['GiWireCoil', '신선'], ['GiRopeCoil', '연선'], ['FaTshirt', '압출'], ['FaClipboardCheck', '검사'], ['FaTruckLoading', '포장·출하']];
  for (let i = 0; i < steps.length; i++) {
    const x = 0.8 + i * 1.75;
    await iconCircle(s, { x, y: 4.85, d: 0.9, name: steps[i][0], alt: steps[i][1] });
    text(s, steps[i][1], { x: x - 0.3, y: 5.85, w: 1.5, h: 0.3, align: 'center', fontSize: 13, color: C.background1 });
    if (i < steps.length - 1) s.addShape(pres.shapes.LINE, { x: x + 1.0, y: 5.3, w: 0.65, h: 0, line: { color: C.accent1, width: 2, endArrowType: 'triangle' } });
  }
  text(s, '2026년 12월 작성 · 2027년 실행용 · 함께 보는 엑셀: 실행 아이템 300개', { x: 0.8, y: 6.6, w: 11.7, h: 0.35, fontSize: 13, color: C.background2 });
  s.addNotes('이 자료는 15개 분야마다 2장씩(①실행방안·로드맵, ②센서·부품·목표)으로 구성되어 있습니다. 아이템 300개의 상세 실행 방법은 함께 드리는 엑셀 파일을 보세요.');
}

// ---------- 2. 스마트팩토리란 ----------
async function slideWhat() {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: '시작하기' });
  title(s, '스마트팩토리는 공장에 ‘몸’을 만들어 주는 일');
  const cards = [
    ['FaEye', '눈·귀·코', '= 센서', '온도·떨림·굵기를 느껴요'],
    ['FaNetworkWired', '신경', '= 네트워크', '느낀 것을 빠르게 전달해요'],
    ['FaDatabase', '기억', '= 데이터 서버', '모든 기록을 차곡차곡 저장해요'],
    ['FaBrain', '머리', '= MES·AI', '판단하고 할 일을 정해요'],
    ['FaRobot', '손과 발', '= 자동화·로봇', '무겁고 위험한 일을 대신해요'],
  ];
  const w = 2.25, gap = (12.13 - 5 * w) / 4;
  for (let i = 0; i < 5; i++) {
    const x = 0.6 + i * (w + gap), [ic, body, eq, desc] = cards[i];
    box(s, { x, y: 1.4, w, h: 3.5, name: 'body-card-' + (i + 1) });
    await iconCircle(s, { x: x + (w - 1.05) / 2, y: 1.7, d: 1.05, name: ic, alt: body });
    text(s, body, { x: x + 0.1, y: 2.95, w: w - 0.2, h: 0.5, align: 'center', fontSize: 22, bold: true });
    text(s, eq, { x: x + 0.1, y: 3.45, w: w - 0.2, h: 0.4, align: 'center', fontSize: 16, bold: true, color: C.accent1 });
    text(s, desc, { x: x + 0.2, y: 3.95, w: w - 0.4, h: 0.75, align: 'center', fontSize: 14 });
  }
  text(s, '그래서 좋아지는 4가지', { x: 0.6, y: 5.3, w: 2.6, h: 0.8, fontSize: 18, bold: true, valign: 'middle' });
  const good = [['FaBug', '불량 줄이기'], ['FaPauseCircle', '멈춤 줄이기'], ['FaExclamationTriangle', '위험 줄이기'], ['FaTrashAlt', '낭비 줄이기']];
  for (let i = 0; i < 4; i++) {
    const x = 3.3 + i * (2.2 + 0.18);
    box(s, { x, y: 5.3, w: 2.2, h: 0.8, color: C.accent2, t: 86, r: 0.4 });
    await iconCircle(s, { x: x + 0.15, y: 5.45, d: 0.5, fill: C.accent2, name: good[i][0], pad: 0.24 });
    text(s, good[i][1], { x: x + 0.75, y: 5.3, w: 1.4, h: 0.8, valign: 'middle', fontSize: 16, bold: true, color: C.accent2 });
  }
  text(s, '센서로 느끼고 → 네트워크로 전하고 → 서버에 기억하고 → MES·AI가 판단하면 → 자동화가 움직여요', { x: 0.6, y: 6.35, w: 12.13, h: 0.4, fontSize: 14, bold: true, color: C.accent1 });
}

// ---------- 3. 전선 만드는 과정 ----------
async function slideProcess() {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: '시작하기' });
  title(s, '전선은 이렇게 만들어져요 (그리고 15개 분야)');
  const steps = [
    ['GiWireCoil', '① 신선 · 01', '구리 막대를 국수처럼 가늘게 뽑기'],
    ['GiRopeCoil', '② 연선·집합 · 02', '가는 선을 꽈배기처럼 꼬기'],
    ['FaTshirt', '③ 압출·가교 · 03', '구리선에 플라스틱 옷 입히기'],
    ['FaClipboardCheck', '④ 검사 · 04', '만드는 동안 계속 건강검진'],
    ['FaTruckLoading', '⑤ 권취·포장 · 05', '드럼에 감아서 배달하기'],
  ];
  const col = 12.13 / 5;
  for (let i = 0; i < 5; i++) {
    const cx = 0.6 + i * col + col / 2;
    await iconCircle(s, { x: cx - 0.55, y: 1.35, d: 1.1, name: steps[i][0], alt: steps[i][1] });
    if (i < 4) s.addShape(pres.shapes.LINE, { x: cx + 0.7, y: 1.9, w: col - 1.4, h: 0, line: { color: C.accent1, width: 2.5, endArrowType: 'triangle' } });
    text(s, steps[i][1], { x: cx - col / 2 + 0.05, y: 2.55, w: col - 0.1, h: 0.38, align: 'center', fontSize: 16, bold: true });
    text(s, steps[i][2], { x: cx - col / 2 + 0.15, y: 2.95, w: col - 0.3, h: 0.6, align: 'center', fontSize: 14 });
  }
  text(s, '공장 전체를 돕는 10개 분야', { x: 0.6, y: 3.85, w: 8, h: 0.4, fontSize: 18, bold: true });
  const chips = [
    ['06', 'MES·생산계획', '출석부와 시간표'], ['07', '원가·메탈', '구리 값 계산'], ['08', '설비보전', '기계 건강검진'], ['09', '데이터 인프라', '신경과 기억 창고'], ['10', 'AI', '똑똑한 도우미'],
    ['11', '에너지·탄소', '전기 하마 찾기'], ['12', '안전', '안전 지킴이'], ['13', '초고압·해저', '바다 밑 고속도로'], ['14', '광·통신', '빛으로 인터넷'], ['15', '사람·보안', '움직이는 힘'],
  ];
  const w = 2.27, gap = (12.13 - 5 * w) / 4;
  chips.forEach((c, i) => {
    const x = 0.6 + (i % 5) * (w + gap), y = 4.35 + Math.floor(i / 5) * 1.15;
    box(s, { x, y, w, h: 1.0, name: 'chip-' + c[0] });
    numCircle(s, c[0], { x: x + 0.15, y: y + 0.24, d: 0.52, fontSize: 13 });
    text(s, c[1], { x: x + 0.8, y: y + 0.14, w: w - 0.9, h: 0.38, fontSize: 14, bold: true, valign: 'middle' });
    text(s, c[2], { x: x + 0.8, y: y + 0.52, w: w - 0.9, h: 0.34, fontSize: 13, color: C.accent1, valign: 'middle' });
  });
}

// ---------- 4. 센서 = 감각기관 ----------
async function slideSensors() {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: '시작하기' });
  title(s, '센서는 공장의 감각기관이에요');
  const list = [
    ['TbStethoscope', '청진기', '진동 센서', '기계 속 아픈 떨림을 들어요'],
    ['FaThermometerHalf', '체온계', '온도 센서·열화상', '뜨거워지면 바로 알려줘요'],
    ['FaRulerHorizontal', '자·돋보기', '레이저·X-ray 측정기', '굵기·두께를 1초에 수천 번 재요'],
    ['FaCamera', '눈', '카메라 (AI 비전)', '흠집·글씨를 보고 찾아내요'],
    ['FaBolt', '맥박', '전류 센서·전력계', '기계가 얼마나 힘쓰는지 알아요'],
    ['FaWeightHanging', '손의 힘 감각', '장력·압력·무게 센서', '당기고 누르는 힘, 무게를 재요'],
    ['FaQrcode', '이름표', 'RFID·QR 코드', '이 드럼이 누구인지 알려줘요'],
    ['FaLanguage', '통역사', 'IIoT 게이트웨이', '기계 말을 컴퓨터 말로 바꿔요'],
  ];
  const w = (12.13 - 3 * 0.25) / 4, h = 2.45;
  for (let i = 0; i < 8; i++) {
    const x = 0.6 + (i % 4) * (w + 0.25), y = 1.4 + Math.floor(i / 4) * (h + 0.22), [ic, like, nm, desc] = list[i];
    box(s, { x, y, w, h, name: 'sensor-card-' + (i + 1) });
    await iconCircle(s, { x: x + 0.22, y: y + 0.22, d: 0.8, name: ic, alt: nm });
    text(s, [{ text: '사람으로 치면', options: { fontSize: 11, color: C.text2, breakLine: true } }, { text: like, options: { fontSize: 18, bold: true, color: C.accent1 } }], { x: x + 1.15, y: y + 0.22, w: w - 1.3, h: 0.8, valign: 'middle' });
    text(s, nm, { x: x + 0.22, y: y + 1.17, w: w - 0.44, h: 0.4, fontSize: 15, bold: true });
    text(s, desc, { x: x + 0.22, y: y + 1.6, w: w - 0.44, h: 0.7, fontSize: 13 });
  }
}

// ---------- 5. 2027 로드맵 한눈에 ----------
function slideGantt() {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: '시작하기' });
  title(s, '2027년 로드맵 한눈에 보기');
  const x0 = 3.05, cw = 2.37, gap = 0.05, y0 = 1.3;
  QUARTERS.forEach((q, i) => {
    box(s, { x: x0 + i * (cw + gap), y: y0, w: cw, h: 0.36, color: C.text2, r: 0.06 });
    text(s, q, { x: x0 + i * (cw + gap), y: y0, w: cw, h: 0.36, align: 'center', valign: 'middle', fontSize: 13, bold: true, color: C.background1 });
  });
  categories.forEach((c, r) => {
    const y = 1.74 + r * 0.32;
    text(s, `${c.no}  ${c.name}`, { x: 0.6, y, w: 2.4, h: 0.29, valign: 'middle', fontSize: 12, bold: true });
    c.phases.forEach((p, i) => {
      const x = x0 + i * (cw + gap);
      box(s, { x, y, w: cw, h: 0.29, color: PHASE[p].color, t: PHASE[p].t, r: 0.05 });
      text(s, c.gantt[i], { x, y, w: cw, h: 0.29, align: 'center', valign: 'middle', fontSize: 11 });
    });
  });
  let lx = 3.05;
  for (const p of Object.keys(PHASE)) {
    box(s, { x: lx, y: 6.66, w: 0.32, h: 0.24, color: PHASE[p].color, t: PHASE[p].t, r: 0.04 });
    text(s, PHASE[p].label, { x: lx + 0.4, y: 6.62, w: 2.0, h: 0.32, valign: 'middle', fontSize: 12 });
    lx += 2.42;
  }
  text(s, '색깔 뜻', { x: 0.6, y: 6.62, w: 2.3, h: 0.32, valign: 'middle', fontSize: 12, bold: true });
  s.addNotes('분기별 칸 안의 글은 그 분기에 할 핵심 일입니다. 자세한 내용은 분야별 첫 번째 장의 로드맵을 보세요.');
}

// ---------- 6. 시작 순서 + Quick Win ----------
async function slideStart() {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: '시작하기' });
  title(s, '어디서부터 시작할까? 3계단 + 바로 할 10가지');
  const stairs = [
    ['3계단 · 똑똑하게 (7~12월)', '10 AI 예측 · 06 자동 생산계획(APS) · 13·14 고도화', C.accent5, 1.6, 1.35],
    ['2계단 · 센서 달기 (4~9월)', '01~05 공정 센서 · 08 보전 · 11 에너지 · 12 안전', C.accent1, 1.1, 3.0],
    ['1계단 · 기초 다지기 (1~3월)', '09 설비 조사·데이터 이름 규칙 · 15 전담 팀·보안 · 06 기준정보 정리', C.accent3, 0.6, 4.65],
  ];
  for (const [hd, body, color, x, y] of stairs) {
    box(s, { x, y, w: 5.2, h: 1.45, color, t: 85 });
    text(s, hd, { x: x + 0.25, y: y + 0.15, w: 4.7, h: 0.4, fontSize: 17, bold: true, color });
    text(s, body, { x: x + 0.25, y: y + 0.58, w: 4.7, h: 0.75, fontSize: 14 });
  }
  text(s, '아래 계단부터 차근차근 올라가요', { x: 0.6, y: 6.3, w: 5.2, h: 0.35, fontSize: 13, color: C.text2 });
  box(s, { x: 7.1, y: 1.35, w: 5.63, h: 5.3, color: C.accent2, t: 90 });
  text(s, '돈은 적게, 효과는 빨리! 바로 할 10가지', { x: 7.35, y: 1.5, w: 5.2, h: 0.4, fontSize: 16, bold: true, color: C.accent2 });
  s.addNotes('엑셀 ‘2027 실행계획’ 시트에서 ‘★ 바로 시작’(난이도 하 + 투자 5천만원 미만 + 1~2분기 착수)으로 표시된 79개 중 대표 10개입니다.');
  const quick = [
    ['압축공기 새는 곳 찾아 고치기', '11'], ['다이에 QR 이름표 붙이기', '01'], ['드럼에 QR·RFID 이름표 붙이기', '05'],
    ['아차사고 사진 신고 앱', '12'], ['열화상 카메라로 전기판넬 점검', '08'], ['기계가 멈춘 이유를 버튼으로 기록', '02'],
    ['성적서 자동 발행', '04'], ['새 설비 계약서에 ‘데이터 제공’ 넣기', '09'], ['피크 전력 알람으로 기본요금 줄이기', '11'], ['작업표준서 AI 번역 (외국인 동료용)', '10'],
  ];
  for (let i = 0; i < quick.length; i++) {
    const y = 2.0 + i * 0.45;
    await iconCircle(s, { x: 7.35, y: y + 0.04, d: 0.32, fill: C.accent2, name: 'FaCheck', pad: 0.25 });
    text(s, [{ text: quick[i][0] }, { text: `   ${quick[i][1]}번`, options: { fontSize: 12, color: C.text2 } }], { x: 7.8, y, w: 4.8, h: 0.4, valign: 'middle', fontSize: 14 });
  }
}

// ---------- 분야별 ① 실행방안·로드맵 ----------
async function slideCatA(c, idx) {
  const s = pres.addSlide({ masterName: 'CATEGORY', sectionTitle: '15개 분야 실행 가이드' });
  badge(s, c.no);
  title(s, `${c.name}: ${c.tagline}`);
  box(s, { x: 0.6, y: 1.32, w: 12.13, h: 1.2, color: C.accent1, t: 88, name: 'easy-banner' });
  await iconCircle(s, { x: 0.85, y: 1.52, d: 0.8, name: c.icon, alt: c.name });
  text(s, '쉽게 말하면', { x: 1.9, y: 1.42, w: 3, h: 0.3, fontSize: 13, bold: true, color: C.accent1 });
  text(s, c.easy, { x: 1.9, y: 1.72, w: 10.65, h: 0.74, fontSize: 15 });

  text(s, '이렇게 해요 · 실행방안 TOP 5', { x: 0.6, y: 2.7, w: 7.6, h: 0.36, fontSize: 16, bold: true });
  c.top5.forEach(([hd, how], i) => {
    const y = 3.12 + i * 0.5;
    numCircle(s, i + 1, { x: 0.6, y: y + 0.04, d: 0.36, fontSize: 13 });
    text(s, [{ text: hd, options: { bold: true, fontSize: 14 } }, { text: '   ' + how, options: { fontSize: 12, color: C.text2 } }], { x: 1.08, y, w: 7.15, h: 0.48 });
  });

  const side = [['지금 고민', c.problem, C.accent6, 'FaExclamationTriangle', 2.7], ['이렇게 바뀌어요', c.better, C.accent2, 'FaSmile', 4.22]];
  for (const [lb, body, color, ic, y] of side) {
    box(s, { x: 8.5, y, w: 4.23, h: 1.4, color, t: 88 });
    await iconCircle(s, { x: 8.7, y: y + 0.14, d: 0.46, fill: color, name: ic, pad: 0.24 });
    text(s, lb, { x: 9.28, y: y + 0.14, w: 3.3, h: 0.46, valign: 'middle', fontSize: 14, bold: true, color });
    text(s, body, { x: 8.7, y: y + 0.68, w: 3.85, h: 0.66, fontSize: 13 });
  }

  box(s, { x: 0.6, y: 5.82, w: 1.15, h: 1.08, color: C.text2 });
  text(s, '2027\n로드맵', { x: 0.6, y: 5.82, w: 1.15, h: 1.08, align: 'center', valign: 'middle', fontSize: 14, bold: true, color: C.background1 });
  c.roadmap.forEach((items, i) => {
    const x = 1.87 + i * (2.66 + 0.07), p = PHASE[c.phases[i]];
    box(s, { x, y: 5.82, w: 2.66, h: 1.08, color: p.color, t: p.t });
    text(s, `${QSHORT[i]} · ${c.phases[i]}`, { x: x + 0.14, y: 5.88, w: 2.4, h: 0.3, fontSize: 13, bold: true });
    text(s, items.map((t, k) => ({ text: t, options: { bullet: { indent: 10 }, breakLine: k < items.length - 1 } })), { x: x + 0.14, y: 6.2, w: 2.42, h: 0.66, fontSize: 12 });
  });
  const first = idx * 20 + 1;
  s.addNotes(`엑셀 ‘2027 실행계획’ 시트의 No.${first}~${first + 19}에 이 분야 아이템 20개의 실행 방법·센서·기간·비용이 있어요.`);
}

// ---------- 분야별 ② 센서·부품·목표 ----------
async function slideCatB(c) {
  const s = pres.addSlide({ masterName: 'CATEGORY', sectionTitle: '15개 분야 실행 가이드' });
  badge(s, c.no);
  title(s, `${c.name}: 필요한 센서·부품과 목표`);
  const hdr = ['센서·부품', '하는 일 (쉽게 말하면)', '어디에 · 몇 개', '참고 가격'].map((t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 12.5 } }));
  const rows = [hdr, ...c.sensors.map((r, i) => r.map((t, k) => ({ text: k === 2 ? t.replace(' · ', '\n') : t, options: { bold: k === 0, color: k === 3 ? C.accent1 : C.text1, fill: { color: i % 2 ? C.background1 : C.background2 } } })))];
  s.addTable(rows, {
    x: 0.6, y: 1.32, w: 8.3, colW: [1.95, 2.9, 1.6, 1.85], rowH: [0.42, ...c.sensors.map(() => 0.6)],
    fontSize: 12, valign: 'middle', lang: 'ko-KR', margin: [0.04, 0.08, 0.04, 0.08],
    border: { type: 'solid', pt: 0.75, color: 'D5DAE0' }, objectName: 'sensor-table',
  });
  text(s, '※ 가격은 2026년 말 기준 대략적인 참고값이에요 (부가세·설치비 별도). 실제 견적은 사양·수량·업체에 따라 달라요.', { x: 0.6, y: Math.min(6.4, 1.74 + c.sensors.length * 0.6 + 0.4), w: 8.3, h: 0.45, fontSize: 10, color: C.text2 });

  const X = 9.15, W = 3.58;
  await iconCircle(s, { x: X, y: 1.32, d: 0.38, name: 'FaBullseye', pad: 0.22 });
  text(s, '목표 (예시)', { x: X + 0.5, y: 1.32, w: 2.8, h: 0.38, valign: 'middle', fontSize: 16, bold: true });
  c.kpis.forEach(([num, label], i) => {
    const y = 1.8 + i * 0.88;
    box(s, { x: X, y, w: W, h: 0.8 });
    text(s, num, { x: X + 0.2, y: y + 0.05, w: W - 0.4, h: 0.42, fontSize: 24, bold: true, color: C.accent1, valign: 'middle' });
    text(s, label, { x: X + 0.2, y: y + 0.46, w: W - 0.4, h: 0.3, fontSize: 12, color: C.text2, valign: 'middle' });
  });
  const cards = [['파일럿 예산', c.budget, C.accent4, 'FaCoins', 4.46, 1.05], ['꼭 알아둘 팁', c.tip, C.accent3, 'FaLightbulb', 5.63, 1.27]];
  for (const [lb, body, color, ic, y, h] of cards) {
    box(s, { x: X, y, w: W, h, color, t: 85 });
    await iconCircle(s, { x: X + 0.15, y: y + 0.1, d: 0.34, fill: color, name: ic, pad: 0.22 });
    text(s, lb, { x: X + 0.58, y: y + 0.1, w: W - 0.75, h: 0.34, valign: 'middle', fontSize: 13, bold: true });
    text(s, body, { x: X + 0.15, y: y + 0.48, w: W - 0.3, h: h - 0.54, fontSize: 12 });
  }
}

// ---------- 37. 첫 100일 ----------
async function slide100() {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: '마무리' });
  title(s, '첫 100일 체크리스트 (2027년 1월 ~ 4월 초)');
  const ms = [
    ['1~2주', 'DX 전담 팀 만들기, 분야별 담당자 정하기'],
    ['3~6주', '설비·측정기 전수 조사, 위험 장소·전기 사용 TOP 조사'],
    ['7~10주', '시범 라인 정하기, 견적 받기, 바로 할 10가지 시작'],
    ['11~14주', '센서 주문·설치 시작, 데이터 이름 규칙 확정'],
    ['100일', '1차 성과 보고 (누설 수리·QR·신고 앱 결과)'],
  ];
  const col = 12.13 / 5;
  s.addShape(pres.shapes.LINE, { x: 0.6 + col / 2, y: 2.0, w: col * 4, h: 0, line: { color: C.accent1, width: 3 } });
  ms.forEach(([wk, body], i) => {
    const cx = 0.6 + i * col + col / 2;
    numCircle(s, i + 1, { x: cx - 0.28, y: 1.72, d: 0.56, fontSize: 16 });
    text(s, wk, { x: cx - col / 2, y: 1.28, w: col, h: 0.38, align: 'center', fontSize: 15, bold: true, color: C.accent1 });
    box(s, { x: cx - col / 2 + 0.08, y: 2.5, w: col - 0.16, h: 1.3 });
    text(s, body, { x: cx - col / 2 + 0.25, y: 2.62, w: col - 0.5, h: 1.08, fontSize: 14 });
  });
  text(s, '누가 무엇을 하나요?', { x: 0.6, y: 4.15, w: 8, h: 0.4, fontSize: 18, bold: true });
  const roles = [
    ['FaFlagCheckered', '경영진', '목표·예산을 정하고 매달 진행을 점검해요'],
    ['FaIndustry', '생산팀', '현장의 불편을 알려주고 시범 라인을 운영해요'],
    ['FaWrench', '설비팀', '센서를 설치하고 고장 기록·보전을 맡아요'],
    ['FaClipboardCheck', '품질팀', '측정 데이터·성적서·추적성을 맡아요'],
    ['FaServer', 'IT팀', '네트워크·서버·보안·데이터를 맡아요'],
  ];
  const w = 2.27, gap = (12.13 - 5 * w) / 4;
  for (let i = 0; i < 5; i++) {
    const x = 0.6 + i * (w + gap), [ic, role, duty] = roles[i];
    box(s, { x, y: 4.65, w, h: 2.15, color: C.accent1, t: 90 });
    await iconCircle(s, { x: x + 0.2, y: 4.85, d: 0.6, name: ic, alt: role });
    text(s, role, { x: x + 0.95, y: 4.85, w: w - 1.1, h: 0.6, valign: 'middle', fontSize: 17, bold: true });
    text(s, duty, { x: x + 0.2, y: 5.62, w: w - 0.4, h: 1.05, fontSize: 14 });
  }
}

// ---------- 38. 용어 사전 ----------
async function slideGlossary() {
  const s = pres.addSlide({ masterName: 'CONTENT', sectionTitle: '마무리' });
  title(s, '어려운 말 쉽게 풀기');
  const cols = [
    ['공장에서 쓰는 말', 'GiWireCoil', [['다이', '구리를 가늘게 뽑는 작은 구멍 틀'], ['보빈·드럼', '선을 감는 실패 (작으면 보빈, 크면 드럼)'], ['피치', '꼬임이 한 바퀴 도는 길이'], ['편심', '피복(옷)이 한쪽으로 쏠린 것'], ['가교(CV)', '플라스틱 옷을 ‘구워’ 열에 강하게 만들기'], ['어닐링', '딱딱해진 구리를 열로 말랑하게 만들기'], ['연신율', '선이 끊어지기 전까지 늘어나는 정도'], ['스크랩', '버려지는 재료나 불량품']]],
    ['컴퓨터·시스템 말', 'FaServer', [['MES', '공장의 출석부·시간표 프로그램'], ['ERP', '회사의 돈·재고·구매 관리 프로그램'], ['APS', '생산 시간표를 자동으로 짜는 프로그램'], ['PLC', '기계를 움직이는 작은 컴퓨터'], ['OPC UA', '기계들이 함께 쓰는 공통 언어'], ['게이트웨이', '기계 말을 컴퓨터 말로 바꾸는 통역기'], ['히스토리안', '데이터를 시간 순서로 보관하는 창고'], ['LIMS', '시험실 일을 관리하는 프로그램']]],
    ['관리·목표 말', 'FaBullseye', [['OEE', '기계가 얼마나 잘 일했는지 점수(%)'], ['KPI', '목표를 재는 숫자'], ['LOT', '같은 재료·같은 때 만든 묶음 번호'], ['RFID', '전파로 멀리서 읽는 이름표'], ['예지보전', '고장 나기 전에 미리 고치기'], ['폐루프 제어', '재고 → 고치고 → 다시 재는 자동 반복'], ['SPC', '숫자로 품질 변화를 지켜보는 방법'], ['PCF', '제품 하나를 만들 때 나온 탄소 성적표']]],
  ];
  const w = (12.13 - 2 * 0.3) / 3;
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * (w + 0.3), [hd, ic, terms] = cols[i];
    box(s, { x, y: 1.32, w, h: 5.55 });
    await iconCircle(s, { x: x + 0.2, y: 1.48, d: 0.5, name: ic, pad: 0.22 });
    text(s, hd, { x: x + 0.82, y: 1.48, w: w - 1, h: 0.5, valign: 'middle', fontSize: 16, bold: true });
    const runs = [];
    terms.forEach(([t, d], k) => {
      runs.push({ text: t + '  ', options: { bold: true, color: C.accent1 } });
      runs.push({ text: d, options: { breakLine: k < terms.length - 1 } });
    });
    text(s, runs, { x: x + 0.22, y: 2.2, w: w - 0.4, h: 4.55, fontSize: 14, paraSpaceAfter: 9 });
  }
}

// ---------- 39. 마무리 ----------
function slideClosing() {
  const s = pres.addSlide({ masterName: 'CLOSING_DARK', sectionTitle: '마무리' });
  title(s, '꼭 기억할 3가지');
  const pts = [
    ['1', '데이터부터 모아요', 'AI도 예측도 데이터가 쌓여야 해요. 센서 달고 연결하는 것이 먼저예요.'],
    ['2', '작게 시작해서 크게', '한 라인에서 시범 → 효과 확인 → 전체로 확대. 실패해도 작게 실패해요.'],
    ['3', '사람이 주인공', '현장의 불편에서 시작하고, 함께 배우고, 좋아진 결과를 함께 나눠요.'],
  ];
  const w = (12.13 - 2 * 0.35) / 3;
  pts.forEach(([n, hd, body], i) => {
    const x = 0.6 + i * (w + 0.35);
    box(s, { x, y: 1.75, w, h: 3.6, color: C.background1, t: 90 });
    numCircle(s, n, { x: x + 0.35, y: 2.05, d: 0.9, fontSize: 30 });
    text(s, hd, { x: x + 0.35, y: 3.15, w: w - 0.7, h: 0.55, fontSize: 22, bold: true, color: C.background1 });
    text(s, body, { x: x + 0.35, y: 3.8, w: w - 0.7, h: 1.3, fontSize: 15, color: C.background2 });
  });
  text(s, '가격·효과 숫자는 예시예요. 실제 투자 전에는 업체 견적과 시범 결과로 꼭 확인하세요.', { x: 0.6, y: 5.95, w: 12.13, h: 0.4, fontSize: 14, color: C.background2 });
  text(s, '함께 보는 자료: 엑셀 「2027 실행계획」 300개 아이템 · 센서·부품 목록 · 로드맵', { x: 0.6, y: 6.4, w: 12.13, h: 0.4, fontSize: 14, color: C.accent4 });
}

// ---------- 테마 글꼴(동아시아) 보정 ----------
async function fixThemeFonts(file) {
  const zip = await JSZip.loadAsync(fs.readFileSync(file));
  const part = 'ppt/theme/theme1.xml';
  let xml = await zip.file(part).async('string');
  xml = xml.replace(/<a:ea typeface="[^"]*"\s*\/>/g, '<a:ea typeface="맑은 고딕"/>');
  // 폴더 항목 없이 다시 묶기 (클라우드 열기 오류 예방)
  const out = new JSZip();
  for (const [p, f] of Object.entries(zip.files)) {
    if (!f.dir) out.file(p, p === part ? xml : await f.async('nodebuffer'), { createFolders: false });
  }
  fs.writeFileSync(file, await out.generateAsync({ type: 'nodebuffer', compression: 'DEFLATE' }));
}

(async () => {
  pres.addSection({ title: '시작하기' });
  await slideCover();
  await slideWhat();
  await slideProcess();
  await slideSensors();
  slideGantt();
  await slideStart();
  pres.addSection({ title: '15개 분야 실행 가이드' });
  for (let i = 0; i < categories.length; i++) {
    await slideCatA(categories[i], i);
    await slideCatB(categories[i]);
  }
  pres.addSection({ title: '마무리' });
  await slide100();
  await slideGlossary();
  slideClosing();
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  await fixThemeFonts(OUT);
  console.log('wrote', OUT);
})().catch((e) => { console.error(e); process.exit(1); });
