#!/usr/bin/env node
// 쿠팡 위탁판매 퀴즈 1000문제 빌더
// - data/*.txt 의 직접 쓴 개념 문제(챕터 1~10)를 읽고
// - 계산·상황 문제(챕터 11~16)를 공식으로 생성해
// - 정확히 1000문제가 되도록 web/questions.js 로 저장한다.
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const TOTAL = 1000;

// ---------- 난수(재현 가능) ----------
function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const rand = mulberry32(20261206);
const pick = arr => arr[Math.floor(rand() * arr.length)];
const randInt = (lo, hi) => lo + Math.floor(rand() * (hi - lo + 1));
const step = (lo, hi, s) => lo + s * randInt(0, Math.floor((hi - lo) / s));

// ---------- 숫자 표기 ----------
const comma = n => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
const won = n => comma(n) + '원';
const round = (n, unit) => Math.round(n / unit) * unit;
function krw(n) { // 만 원 단위 반올림 표기
  const neg = n < 0; n = Math.abs(n);
  if (n < 10000) return (neg ? '-' : '') + won(round(n, 10));
  let man = Math.round(n / 10000);
  const eok = Math.floor(man / 10000); man = man % 10000;
  let s = '';
  if (eok) s += eok + '억' + (man ? ' ' : '');
  if (man) s += comma(man) + '만';
  return (neg ? '-' : '') + s + ' 원';
}
const pct = (x, d = 0) => (x * 100).toFixed(d).replace(/\.0+$/, '') + '%';

// ---------- 문제 저장소 ----------
const chapters = [];
const questions = [];
const seen = new Set();
function addChapter(id, title, theory) { chapters.push({ id, title, theory: theory || [] }); }
function addQ(c, type, q, opts, expl) {
  // opts[0] 이 정답. 보기 중복 검사
  if (seen.has(q)) return false;
  if (type === 'mc') {
    const uniq = new Set(opts);
    if (uniq.size !== opts.length || opts.length !== 4) return false;
  }
  seen.add(q);
  questions.push({ c, type, q, opts, e: expl });
  return true;
}
// 정답과 겹치지 않는 오답 3개를 만든다
function distinct(correct, cands, fmt, minGap = 0.03) {
  const out = [fmt(correct)];
  const used = [correct];
  for (const v of cands) {
    if (out.length === 4) break;
    if (!isFinite(v)) continue;
    const s = fmt(v);
    if (out.includes(s)) continue;
    if (used.some(u => Math.abs(u - v) <= Math.abs(u) * minGap)) continue;
    out.push(s); used.push(v);
  }
  let k = 1;
  while (out.length < 4 && k < 50) {
    const v = correct * (1 + (k % 2 ? 1 : -1) * (0.15 + 0.1 * Math.ceil(k / 2)));
    const s = fmt(v);
    if (!out.includes(s)) { out.push(s); used.push(v); }
    k++;
  }
  return out;
}
// 같은 문제를 여러 번 만들지 않도록 시도 횟수 제한 반복
function generate(n, fn) {
  let made = 0, tries = 0;
  while (made < n && tries < n * 50) { tries++; if (fn()) made++; }
  if (made < n) throw new Error('생성 부족: ' + made + '/' + n);
}

// ---------- 1) 직접 쓴 문제 읽기 ----------
function loadHandwritten() {
  const files = fs.readdirSync(path.join(ROOT, 'data')).filter(f => f.endsWith('.txt')).sort();
  let cur = null;
  for (const f of files) {
    const lines = fs.readFileSync(path.join(ROOT, 'data', f), 'utf8').split('\n');
    lines.forEach((raw, i) => {
      const line = raw.trim();
      if (!line || line.startsWith('#')) return;
      const where = `${f}:${i + 1}`;
      const parts = line.split('|');
      if (line.startsWith('@')) {
        cur = Number(parts[0].slice(1));
        addChapter(cur, parts[1]);
        return;
      }
      const ch = chapters.find(c => c.id === cur);
      if (parts[0] === 'T') { ch.theory.push(parts.slice(1).join('|')); return; }
      if (parts.length !== 4) throw new Error(`필드 수 오류 ${where}: ${parts.length}`);
      const [kind, q, ans, e] = parts;
      if (kind === 'MC') {
        const opts = ans.split('^').map(s => s.trim());
        if (opts.length !== 4) throw new Error(`보기 4개가 아님 ${where}`);
        if (!addQ(cur, 'mc', q, opts, e)) throw new Error(`중복 또는 보기 중복 ${where}`);
      } else if (kind === 'OX') {
        if (ans !== 'O' && ans !== 'X') throw new Error(`OX 정답 오류 ${where}`);
        if (!addQ(cur, 'ox', q, [ans], e)) throw new Error(`중복 ${where}`);
      } else throw new Error(`알 수 없는 형식 ${where}`);
    });
  }
}
loadHandwritten();
const handCount = questions.length;

// ---------- 2) 계산·상황 문제 생성 ----------
const MODES = [
  { name: '빠른정산(셀러월렛)', d: 12 },
  { name: '주정산', d: 45 },
  { name: '월정산', d: 60 },
  { name: '녹음 기준', d: 90 },
];
const SALES = [50000, 80000, 100000, 120000, 150000, 200000, 250000, 300000, 400000, 500000, 700000, 1000000, 1500000, 2000000];
const COSTR = [75, 78, 80, 82, 85];

// ===== 챕터 11: 자금·정산 계산 =====
addChapter(11, '계산 연습: 자금·정산', [
  '묶이는 돈 = 하루 매출 × 원가율 × 돈이 돌아오기까지 걸리는 일수.',
  '감당 가능한 하루 매출 상한 = 투입 자금 ÷ (원가율 × 일수).',
  '정산 방식별 대략의 일수(주문부터, 추정): 빠른정산 12일, 주정산 45일, 월정산 60일, 녹음 기준 90일.',
  '주정산은 구매확정 매출의 70%를 먼저, 30%는 월 1회 최종 정산. 빠른정산은 전날 구매확정 매출의 약 90%를 다음 날(공제 전 기준).',
  '셀러월렛 현금 인출 수수료는 하루 약 0.012%로 보도됐습니다. 연으로 환산하면 약 4.4%입니다.',
  '자금 대비 연 수익률 ≈ 순마진 × 365 ÷ (원가율 × 일수). 계산상 수익률이 높아도 원금 보장은 아닙니다.',
]);
generate(45, () => {
  const S = pick(SALES), r = pick(COSTR), m = pick(MODES);
  const daily = S * r / 100, ans = daily * m.d;
  const q = `하루 매출이 ${won(S)}이고 원가율(공급사 입금 비율)이 ${r}%다. ${m.name} 기준으로 주문부터 돈이 돌아오기까지 약 ${m.d}일이 걸린다면, 묶이는 돈은 약 얼마인가?`;
  const opts = distinct(ans, [S * m.d, daily * 30, S * (1 - r / 100) * m.d, daily * m.d / 2, daily * m.d * 2], krw, 0.04);
  return addQ(11, 'mc', q, opts, `묶이는 돈은 하루 공급사 입금액 × 일수입니다. 하루 입금액은 ${won(S)} × ${r}% = ${won(daily)}이고, ${m.d}일을 곱하면 약 ${krw(ans)}입니다. 매출 전체가 아니라 먼저 나가는 원가로 계산하는 것이 핵심입니다.`);
});
const CAPS = [3000000, 5000000, 8000000, 10000000, 15000000, 20000000, 30000000, 50000000];
generate(40, () => {
  const K = pick(CAPS), r = pick(COSTR), m = pick(MODES);
  const ans = round(K / (r / 100 * m.d), 1000);
  const q = `투입할 수 있는 자금이 ${krw(K)}, 원가율 ${r}%, ${m.name}(약 ${m.d}일)이라면 감당할 수 있는 하루 매출 상한은 대략?`;
  const f = v => '약 ' + won(round(v, 1000));
  const opts = distinct(ans, [K / m.d, K / (r / 100 * 30), K * (r / 100) / m.d, ans * 2], f, 0.04);
  return addQ(11, 'mc', q, opts, `하루 매출 × 원가율 × 일수가 자금과 같아지는 지점이 상한입니다. ${krw(K)} ÷ (${r}% × ${m.d}일) ≈ ${won(ans)}입니다. 이보다 많이 팔리면 공급사에 입금할 돈이 모자라 배송 지연과 계정 제재로 이어질 수 있습니다.`);
});
generate(20, () => {
  const X = step(1000000, 20000000, 100000);
  const first = rand() < 0.5;
  const ans = X * (first ? 0.7 : 0.3);
  const q = `주정산을 쓰는 판매자의 이번 주 구매확정 매출이 ${krw(X)}이다. 수수료 공제 전 기준으로 ${first ? '매주 먼저 지급되는' : '월 1회 최종 정산으로 나중에 지급되는'} 금액은 약 얼마인가?`;
  const opts = distinct(ans, [X * (first ? 0.3 : 0.7), X, X * 0.5, X * 0.9], krw, 0.02);
  return addQ(11, 'mc', q, opts, `주정산은 구매확정 매출의 70%를 매주 먼저 주고, 나머지 30%는 월 1회 최종 정산으로 줍니다. ${krw(X)} × ${first ? '70%' : '30%'} ≈ ${krw(ans)}입니다. 실제 입금액은 여기서 수수료 등이 빠집니다.`);
});
generate(15, () => {
  const X = step(300000, 10000000, 10000);
  const ans = X * 0.9;
  const q = `빠른정산(셀러월렛)을 쓰는 판매자의 어제 구매확정 매출이 ${won(X)}이다. 보도된 구조대로라면 오늘 받는 금액은 공제 전 기준 약 얼마인가?`;
  const opts = distinct(ans, [X * 0.7, X, X * 0.3, X * 0.5], v => '약 ' + won(round(v, 100)), 0.02);
  return addQ(11, 'mc', q, opts, `빠른정산은 전날 구매확정 매출의 약 90%를 다음 날 지급한다고 보도됐습니다. ${won(X)} × 90% = ${won(ans)}이며, 광고비와 수수료 등은 여기서 공제됩니다.`);
});
generate(20, () => {
  const A = step(1000000, 30000000, 500000), d = pick([3, 5, 7, 10, 14, 15, 20, 30]);
  const ans = A * 0.00012 * d;
  const q = `셀러월렛에서 ${krw(A)}을 원래 지급일보다 ${d}일 앞당겨 현금으로 인출한다. 보도된 하루 0.012% 수수료가 일수만큼 붙는다고 가정하면 수수료는 약 얼마인가?`;
  const opts = distinct(ans, [A * 0.0012 * d, A * 0.00012, A * 0.00012 * 365, ans * 2], v => '약 ' + won(round(v, 10)), 0.04);
  return addQ(11, 'mc', q, opts, `${krw(A)} × 0.012% × ${d}일 ≈ ${won(round(ans, 10))}입니다. 하루 0.012%는 연으로 약 4.4% 수준입니다. 전용 카드로 쓰면 수수료가 없다고 보도됐으니 조건을 비교하세요.`);
});
generate(35, () => {
  const mg = pick([5, 6, 7, 8, 9, 10]), r = pick(COSTR), m = pick(MODES);
  const ans = (mg / 100) * 365 / ((r / 100) * m.d);
  const q = `순마진 ${mg}%, 원가율 ${r}%, ${m.name}(약 ${m.d}일)일 때 묶이는 돈 대비 연 수익률은 대략?`;
  const f = v => '약 ' + Math.round(v * 100) + '%';
  const opts = distinct(ans, [(mg / 100) * 365 / m.d, (mg / 100) * 12, ans / 2, ans * 2, (mg / 100) * 365 / ((r / 100) * 30)], f, 0.06);
  return addQ(11, 'mc', q, opts, `연 수익률 ≈ 순마진 × 365 ÷ (원가율 × 일수) = ${mg}% × 365 ÷ (${r}% × ${m.d}) ≈ ${Math.round(ans * 100)}%입니다. 같은 돈이 1년에 약 ${(365 / m.d).toFixed(1)}번 회전하기 때문입니다. 단, 계정 정지나 반품 위험이 있는 사업 수익이지 예금 이자가 아닙니다.`);
});

// ===== 챕터 12: 가격·마진 계산 =====
addChapter(12, '계산 연습: 가격·마진', [
  '판매가 = 공급사 입금액 ÷ (1 − 수수료율 − 목표 마진율).',
  '남는 돈(세전) = 판매가 − 공급사 입금액 − 판매가 × 수수료율.',
  '수수료는 부가세 별도인 경우 요율에 1.1을 곱해야 실제 공제율이 됩니다(10.6% → 11.66%).',
  '서버이용료: 월 매출 100만 원 이상이면 월 5만 5천 원(부가세 포함).',
  '월 세전 이익 = 월 매출 × (1 − 원가율 − 수수료율) − 서버이용료 − 기타 고정비.',
]);
const FEES = [
  { label: '식품 10.6%에 부가세를 더한 11.66%', f: 0.1166 },
  { label: '7.8%에 부가세를 더한 8.58%', f: 0.0858 },
  { label: '10.8%에 부가세를 더한 11.88%', f: 0.1188 },
];
generate(45, () => {
  const C = step(3000, 60000, 100), fe = pick(FEES), mg = pick([5, 6, 7, 8, 10]);
  const ans = round(C / (1 - fe.f - mg / 100), 10);
  const q = `공급사 입금액(배송비 포함)이 ${won(C)}인 상품을 수수료 ${fe.label}, 목표 마진 ${mg}%로 팔려면 판매가는 약 얼마로 정해야 하나?`;
  const f = v => '약 ' + won(round(v, 10));
  const opts = distinct(ans, [C * (1 + fe.f + mg / 100), C / (1 - mg / 100), C / (1 - fe.f), C * (1 + mg / 100)], f, 0.015);
  return addQ(12, 'mc', q, opts, `판매가 = ${won(C)} ÷ (1 − ${(fe.f * 100).toFixed(2)}% − ${mg}%) = ${won(C)} ÷ ${(1 - fe.f - mg / 100).toFixed(4)} ≈ ${won(ans)}입니다. 곱하기(× (1 + 수수료 + 마진))로 계산하면 판매가 기준 비율이 모자라 목표 마진이 남지 않습니다.`);
});
generate(40, () => {
  const P = step(9900, 79900, 1000), r = randInt(74, 86);
  const C = round(P * r / 100, 10), fee = P * 0.1166, left = P - C - fee;
  const q = `판매가 ${won(P)}, 공급사 입금액 ${won(C)}, 수수료 11.66%(식품 10.6% + 부가세)일 때 남는 돈(세전)은 약 얼마인가?`;
  const f = v => '약 ' + won(round(v, 10));
  const opts = distinct(left, [P - C, P - C - P * 0.106, fee, left + fee / 2], f, 0.03);
  return addQ(12, 'mc', q, opts, `수수료 = ${won(P)} × 11.66% ≈ ${won(fee)}이고, 남는 돈 = ${won(P)} − ${won(C)} − ${won(fee)} ≈ ${won(left)}로 판매가의 약 ${pct(left / P, 1)}입니다. 부가세를 빼먹고 10.6%만 빼면 이익을 과대 계산하게 됩니다.`);
});
generate(25, () => {
  const S = step(500000, 5000000, 100000), r = pick([80, 82, 85, 88, 90, 92]);
  const left = S * (1 - r / 100 - 0.1166);
  const f = v => v < 0 ? `약 ${krw(-v).replace(' 원', '원')} 적자` : `약 ${krw(v).replace(' 원', '원')} 흑자`;
  const q = `${krw(S)}어치를 팔고 공급사에 ${krw(S * r / 100)}(원가율 ${r}%)을 입금했다. 수수료 11.66%를 떼면 결과는?`;
  const opts = distinct(left, [S * (1 - r / 100), S * (1 - r / 100 - 0.106), -left, left - S * 0.05], f, 0.05);
  return addQ(12, 'mc', q, opts, `${krw(S)} − ${krw(S * r / 100)} − 수수료 ${krw(S * 0.1166)} = ${left < 0 ? '적자' : '흑자'} ${krw(Math.abs(left))}입니다. 수수료를 떼고 7~8%가 남으려면 원가율이 80% 안팎이어야 합니다.`);
});
generate(20, () => {
  const M = pick([300000, 500000, 800000, 950000, 990000, 999000, 1000000, 1010000, 1200000, 1500000, 2000000, 3000000, 5000000, 8000000, 10000000, 15000000, 20000000, 30000000]);
  const applies = M >= 1000000;
  const extra = pick(['', ' 상품은 식품이다.', ' 주문은 40건이었다.', ' 처음 판매를 시작한 달이다.']);
  const q = `이번 달 쿠팡 매출이 ${won(M)}이다.${extra} 서버이용료는?`;
  const opts = applies
    ? ['5만 5천 원', '부과되지 않는다', `매출의 1%인 ${won(M * 0.01)}`, '11만 원']
    : ['부과되지 않는다', '5만 5천 원', `매출의 1%인 ${won(M * 0.01)}`, '11만 원'];
  return addQ(12, 'mc', q, opts, `서버이용료는 월 매출이 100만 원 이상일 때 월 5만 5천 원(부가세 포함)이 부과됩니다. ${won(M)}은 100만 원 ${applies ? '이상이므로 부과됩니다' : '미만이므로 부과되지 않습니다'}. 매출이 작을 때는 이 고정비가 이익의 큰 부분이 됩니다.`);
});
generate(35, () => {
  const S = pick(SALES), r = pick([76, 78, 80, 82]), fixed = pick([30000, 50000, 100000]);
  const month = S * 30, gross = month * (1 - r / 100 - 0.117), server = month >= 1000000 ? 55000 : 0;
  const profit = gross - server - fixed;
  const q = `하루 매출 ${won(S)}(한 달 30일), 원가율 ${r}%, 수수료 11.7%, AI 구독료 등 고정비 월 ${won(fixed)}일 때 월 세전 이익은 약?`;
  const f = v => '약 ' + won(round(v, 1000));
  const opts = distinct(profit, [gross, month * (1 - r / 100) - fixed - server, gross - fixed, profit - month * 0.05], f, 0.03);
  return addQ(12, 'mc', q, opts, `월 매출 ${krw(month)} × (1 − ${r}% − 11.7%) = ${won(round(gross, 1000))}에서 서버이용료 ${won(server)}과 고정비 ${won(fixed)}을 빼면 약 ${won(round(profit, 1000))}입니다. 반품 손실과 부가세·소득세는 아직 빠지지 않았습니다.`);
});
generate(20, () => {
  const b = pick([4.0, 5.0, 5.5, 5.8, 6.0, 6.5, 7.0, 7.5, 7.8, 8.0, 9.0, 9.6, 10.0, 10.5, 10.6, 10.8]);
  const P = step(10000, 90000, 1000);
  const amountQ = rand() < 0.5;
  if (amountQ) {
    const ans = P * b * 1.1 / 100;
    const q = `수수료가 ${b}%(부가세 별도)인 카테고리에서 ${won(P)}짜리 상품이 팔렸다. 부가세를 포함해 실제로 빠지는 수수료는 약 얼마인가?`;
    const opts = distinct(ans, [P * b / 100, P * (b + 10) / 100, P * b * 2 / 100], v => '약 ' + won(round(v, 10)), 0.03);
    return addQ(12, 'mc', q, opts, `${won(P)} × ${b}% × 1.1 = ${won(round(ans, 10))}입니다. 부가세 별도인 요율은 1.1을 곱해야 실제 공제액이 됩니다.`);
  }
  const ans = b * 1.1;
  const q = `카테고리 수수료가 ${b}%(부가세 별도)라면, 부가세를 포함해 판매가에서 실제로 빠지는 비율은?`;
  const f = v => v.toFixed(2).replace(/\.?0+$/, '') + '%';
  const opts = distinct(ans, [b, b + 10, b * 2, b + 1], f, 0.01);
  return addQ(12, 'mc', q, opts, `${b}% × 1.1 = ${f(ans)}입니다. 수수료 부가세를 빼먹으면 마진을 과대 계산합니다.`);
});

// ===== 챕터 13: 세금 계산 =====
addChapter(13, '계산 연습: 세금', [
  '간이과세 판단은 직전 연도 판매액(공급대가) 기준: 4,800만 원 미만이면 납부 면제(신고는 필요), 4,800만 원 이상~1억 400만 원 미만이면 세금계산서 발급 의무, 1억 400만 원 이상이면 다음 해 7월 1일부터 일반과세.',
  '경계값에 주의: 4,800만 원 정확히는 "이상" 구간, 1억 400만 원 정확히는 "미만"이 아니므로 일반과세 전환.',
  '사업 첫해는 판매액을 12개월로 환산해 판단: 환산액 = 판매액 × 12 ÷ 영업 개월 수.',
  '간이(소매업) 부가세 ≈ 판매액 × 1.5% − 증빙 있는 매입액 × 0.5%.',
  '일반과세 부가세 ≈ (판매액 − 증빙 있는 매입 − 수수료) ÷ 11 (부가세 포함 금액 기준).',
]);
const ST_OPTS = [
  '간이과세 유지, 부가세 납부 면제(신고는 해야 함)',
  '간이과세 유지, 세금계산서 발급 의무',
  '다음 해 7월 1일부터 일반과세자로 전환',
  '그날부터 즉시 법인으로 전환해야 함',
];
function status(A) { return A < 48000000 ? 0 : A < 104000000 ? 1 : 2; }
function statusExpl(A) {
  const s = status(A);
  return s === 0 ? `${krw(A)}은 4,800만 원 미만이라 간이과세가 유지되고 부가세 납부가 면제됩니다. 신고는 해야 합니다.`
    : s === 1 ? `${krw(A)}은 4,800만 원 이상, 1억 400만 원 미만이라 간이과세는 유지되지만 세금계산서 발급 의무가 생깁니다.`
    : `${krw(A)}은 1억 400만 원 이상이라 다음 해 7월 1일부터 일반과세자로 바뀝니다.`;
}
function statusOpts(A) { const s = status(A); return [ST_OPTS[s], ...ST_OPTS.filter((_, i) => i !== s)]; }
const ANNUAL = [24000000, 30000000, 36000000, 42000000, 45000000, 47900000, 48000000, 48100000, 50000000, 60000000, 72000000, 80000000, 90000000, 96000000, 100000000, 103900000, 104000000, 104100000, 110000000, 120000000, 150000000, 200000000];
generate(22, () => {
  const A = pick(ANNUAL);
  const who = pick(['간이과세자', '계속 사업 중인 간이과세자', '쿠팡 위탁판매를 하는 간이과세자']);
  const q = `직전 연도 판매액(공급대가)이 ${krw(A)}인 ${who}에 대한 설명으로 맞는 것은?`;
  return addQ(13, 'mc', q, statusOpts(A), statusExpl(A) + ' 기준은 이익이 아니라 판매액 전체입니다.');
});
generate(23, () => {
  const M = step(1500000, 15000000, 100000), A = M * 12;
  const q = `간이과세자가 1년 내내 월평균 ${krw(M)}어치를 팔았다(연 ${krw(A)}). 다음 해에 대한 설명으로 맞는 것은?`;
  return addQ(13, 'mc', q, statusOpts(A), `${krw(M)} × 12 = ${krw(A)}입니다. ` + statusExpl(A) + ' 월 약 870만 원이 1억 400만 원 경계입니다.');
});
generate(30, () => {
  const k = randInt(2, 11), months = 13 - k, X = step(10000000, 90000000, 1000000);
  const ann = X * 12 / months;
  const q = `${k}월 1일에 개업해 12월 31일까지 ${months}개월 동안 판매액이 ${krw(X)}이었다. 간이과세 판단을 위한 연 환산 판매액은?`;
  const opts = distinct(ann, [X, X * months / 12, X * 12, X * 2], krw, 0.03);
  return addQ(13, 'mc', q, opts, `첫해는 판매액을 12개월로 환산합니다. ${krw(X)} × 12 ÷ ${months} ≈ ${krw(ann)}이고, ` + statusExpl(ann));
});
generate(25, () => {
  const A = step(50000000, 100000000, 1000000), r = randInt(80, 90), Q = A * r / 100;
  const ans = A * 0.015 - Q * 0.005;
  const q = `연 판매액 ${krw(A)}인 간이과세자(소매업)가 공급사 매입과 수수료 합계 ${krw(Q)}에 대해 증빙을 받았다. 연 부가세는 대략?`;
  const opts = distinct(ans, [A * 0.1, A * 0.015, (A - Q) / 11, A * 0.005], krw, 0.04);
  return addQ(13, 'mc', q, opts, `간이(소매업) 부가세 ≈ 판매액 × 1.5% − 매입 × 0.5% = ${krw(A * 0.015)} − ${krw(Q * 0.005)} ≈ ${krw(ans)}입니다. 소매업 부가가치율 15%에 세율 10%를 곱한 값이 1.5%입니다.`);
});
generate(25, () => {
  const A = step(60000000, 300000000, 1000000), r = randInt(76, 84);
  const C = A * r / 100, F = A * 0.1166;
  const ans = (A - C - F) / 11;
  const q = `일반과세자의 연 판매액이 ${krw(A)}, 증빙 있는 공급사 매입이 ${krw(C)}, 쿠팡 수수료가 ${krw(F)}이다(모두 부가세 포함). 연 부가세는 대략?`;
  const opts = distinct(ans, [A / 11, A * 0.015, (A - C) / 11, ans * 3], krw, 0.05);
  return addQ(13, 'mc', q, opts, `(판매액 − 매입 − 수수료) ÷ 11 = (${krw(A)} − ${krw(C)} − ${krw(F)}) ÷ 11 ≈ ${krw(ans)}입니다. 결국 마진 부분의 11분의 1을 내는 셈이라, 마진이 얇으면 간이과세의 1.5% 방식과 차이가 크지 않을 수 있습니다.`);
});

// ===== 챕터 14: 날짜·기한 =====
addChapter(14, '계산 연습: 날짜·기한', [
  '자동 구매확정은 배송완료 7일 뒤입니다. 고객이 직접 누르면 즉시 확정됩니다.',
  '빠른정산은 구매확정 다음 날 지급되므로, 자동 확정이라면 배송완료 8일 뒤에 돈이 들어옵니다.',
  '청약철회 7일은 상품을 받은 날을 빼고 다음 날부터 셉니다(초일 불산입). 1일에 받았다면 8일까지입니다.',
  '광고·계약과 다르게 온 상품은 받은 날부터 3개월, 그 사실을 안 날부터 30일 안에 철회할 수 있습니다.',
]);
const fmtD = (d, base) => `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일` + (base && d.getUTCFullYear() !== base.getUTCFullYear() ? '(다음 해)' : '');
const addDays = (d, n) => new Date(d.getTime() + n * 86400000);
const randDate = () => new Date(Date.UTC(2027, 0, 1) + randInt(0, 364) * 86400000);
generate(20, () => {
  const d = randDate();
  const q = `고객이 구매확정 버튼을 누르지 않았다. 배송완료일이 ${fmtD(d)}이면 자동 구매확정일은?`;
  const opts = [7, 3, 14, 1].map(n => fmtD(addDays(d, n), d));
  return addQ(14, 'mc', q, opts, `자동 구매확정은 배송완료 7일 뒤입니다. ${fmtD(d)} + 7일 = ${fmtD(addDays(d, 7), d)}. 정산은 구매확정이 기준이라 배송이 늦으면 돈도 늦게 들어옵니다.`);
});
generate(10, () => {
  const d = randDate();
  const q = `빠른정산(셀러월렛)을 쓰는 판매자의 주문이 ${fmtD(d)}에 배송완료됐고, 고객은 구매확정을 누르지 않았다. 이 주문 대금(약 90%)이 들어오는 날은?`;
  const opts = [8, 7, 15, 1].map(n => fmtD(addDays(d, n), d));
  return addQ(14, 'mc', q, opts, `배송완료 7일 뒤(${fmtD(addDays(d, 7), d)}) 자동 구매확정되고, 빠른정산은 구매확정 다음 날 지급되므로 ${fmtD(addDays(d, 8), d)}입니다.`);
});
generate(25, () => {
  const d = randDate();
  const q = `고객이 ${fmtD(d)}에 상품을 받았다. 단순변심 청약철회(7일)는 언제까지 가능한가?`;
  const opts = [7, 6, 14, 3].map(n => fmtD(addDays(d, n), d));
  return addQ(14, 'mc', q, opts, `기간을 셀 때 첫날(받은 날)은 빼고 다음 날부터 7일을 셉니다. 그래서 ${fmtD(d)}에 받았다면 ${fmtD(addDays(d, 7), d)}까지입니다. 신선식품처럼 반품을 제한하려면 미리 명확히 표시해야 합니다.`);
});
generate(15, () => {
  const y = 2027, mo = randInt(0, 11), day = randInt(1, 28);
  const d = new Date(Date.UTC(y, mo, day));
  const d3 = new Date(Date.UTC(y, mo + 3, day));
  const q = `광고와 다른 상품(예: 5개 묶음으로 표시됐는데 1개 도착)을 ${fmtD(d)}에 받은 고객이 아직 그 사실을 몰랐다. 받은 날 기준으로 청약철회할 수 있는 최대 기한은?`;
  const opts = [fmtD(d3, d), fmtD(addDays(d, 30), d), fmtD(addDays(d, 7), d), `${fmtD(d)}(다음 해)`];
  return addQ(14, 'mc', q, opts, `표시·광고와 다르게 이행된 경우 받은 날부터 3개월, 그 사실을 안 날부터 30일 안에 철회할 수 있습니다. 받은 날 기준 3개월이면 ${fmtD(d3, d)}까지입니다. 오노출로 수량이 다르게 간 주문이 여기에 해당할 수 있습니다.`);
});

// ===== 챕터 15: 등록 한도·매출 추정 =====
addChapter(15, '계산 연습: 등록 한도·매출 추정', [
  '보도된 12월 14일 정책: 신규 등록 주간 기본 1,000개, 옵션 단위로 계산합니다(실적이 좋으면 누적 한도 증가).',
  '필요 주 수 = 올릴 옵션 총수(상품 수 × 평균 옵션 수) ÷ 1,000, 올림.',
  '녹음 속 비율: 상품 1만 개 → 월 매출 약 1천만 원, 즉 상품 1개당 월 약 1,000원 꼴의 거친 추정입니다.',
  '추정 매출로 필요 자금도 미리 계산해 보세요: 하루 매출 × 원가율 × 정산 일수.',
]);
generate(30, () => {
  const N = pick([500, 800, 1000, 1500, 2000, 3000, 5000, 8000, 10000]), k = pick([1, 2, 3, 4, 5, 8, 10, 20]);
  const weeks = Math.ceil(N * k / 1000);
  const q = `보도된 12월 14일 정책처럼 신규 등록이 주간 1,000개(옵션 단위)로 묶이고 실적에 따른 증가가 없다고 가정하자. 평균 옵션 ${k}개인 상품 ${comma(N)}개를 모두 올리는 데 걸리는 기간은?`;
  const f = v => `약 ${v}주`;
  const cands = [Math.ceil(N / 1000), Math.ceil(N * k / 5000), weeks * 2, weeks + 3, Math.ceil(N * k / 7000)];
  const out = [f(weeks)];
  for (const c of cands) { if (out.length < 4 && c > 0 && !out.includes(f(c))) out.push(f(c)); }
  let extra = weeks + 1; while (out.length < 4) { if (!out.includes(f(extra))) out.push(f(extra)); extra++; }
  return addQ(15, 'mc', q, out, `옵션 총수는 ${comma(N)} × ${k} = ${comma(N * k)}개이고, 주당 1,000개씩이면 ${comma(N * k)} ÷ 1,000을 올림해 약 ${weeks}주입니다. 한도가 옵션 단위라서 옵션이 많을수록 오래 걸립니다.`);
});
generate(15, () => {
  const k = pick([2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 16, 20, 25, 30, 40, 50]);
  const ans = Math.floor(1000 / k);
  const q = `주간 신규 등록 한도가 1,000개(옵션 단위)라면, 옵션이 ${k}개씩인 상품은 일주일에 최대 몇 개까지 올릴 수 있나?`;
  const opts = distinct(ans, [1000, ans * 2, Math.floor(5000 / k), Math.floor(7000 / k), Math.max(1, Math.floor(ans / 2))], v => `${comma(v)}개`, 0);
  return addQ(15, 'mc', q, opts, `1,000 ÷ ${k} = ${comma(ans)}개입니다. 옵션이 많은 상품일수록 한도를 빨리 씁니다.`);
});
generate(20, () => {
  const N = pick([300, 500, 700, 1000, 1200, 1500, 2000, 2500, 3000, 3500, 4000, 5000, 6000, 7000, 8000, 9000, 12000, 15000, 18000, 20000, 25000, 30000]);
  const ans = N * 1000;
  const q = `녹음 속 비율(상품 1만 개 → 월 매출 약 1천만 원)을 그대로 적용하면, 상품 ${comma(N)}개를 등록했을 때 월 매출 추정치는?`;
  const opts = distinct(ans, [N * 100, N * 10000, N * 3000, N * 500], krw, 0.05);
  return addQ(15, 'mc', q, opts, `1천만 원 ÷ 1만 개 = 상품 1개당 월 약 1,000원 꼴이므로 ${comma(N)}개면 약 ${krw(ans)}입니다. 다만 개인 경험의 평균이고, 2026년 정책 변화와 상품 선별에 따라 크게 달라지는 거친 추정입니다.`);
});
generate(15, () => {
  const N = pick([1000, 1500, 2000, 2500, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000, 12000, 15000, 18000, 20000, 25000, 30000]);
  const daily = N * 1000 / 30, ans = daily * 0.8 * 45;
  const q = `녹음 속 비율로 상품 ${comma(N)}개 → 월 매출 ${krw(N * 1000)}을 예상한다(한 달 30일). 원가율 80%, 주정산 약 45일이면 묶이는 돈은 대략?`;
  const opts = distinct(ans, [daily * 45, N * 1000 * 0.8 * 45, daily * 0.8 * 90, daily * 0.8 * 12], krw, 0.05);
  return addQ(15, 'mc', q, opts, `하루 매출은 ${krw(N * 1000)} ÷ 30 ≈ ${won(round(daily, 100))}, 하루 입금액은 그 80%, 여기에 45일을 곱하면 약 ${krw(ans)}입니다. 등록 수를 정하기 전에 자금부터 맞춰 보는 연습입니다.`);
});

// ===== 챕터 16: 실전 상황 — 오노출 =====
addChapter(16, '실전 상황: 오노출 판단', [
  '쿠팡 주문의 상품명·옵션 수량이 공급사 상품과 다르면 매칭 오류(오노출)를 의심합니다.',
  '표시 수량이 내 상품보다 많으면(1개 → 5개 묶음) 내가 너무 싸 보여 주문이 몰리고, 고객은 많은 수량을 기대합니다. 가장 위험합니다.',
  '표시 수량이 적으면(5개 → 1개) 비싸 보여 안 팔리거나 수량 혼란·문의가 생깁니다.',
  '대응: 공급사 발주 전에 확인 → 고객 안내와 취소 검토 → 쿠팡 윙에서 매칭 분리 요청. 지우고 다시 올리기를 반복하지 않습니다.',
  '고객 기대대로 보낼 때 손실 = 공급사 입금액 × 배수 − (판매가 − 수수료).',
]);
const PRODUCTS = [
  ['무염 버터 450g', 9800], ['카놀라유 1.8L', 7200], ['백설탕 3kg', 6900], ['중력 밀가루 2.5kg', 4300],
  ['살코기 참치캔 150g', 2300], ['조미김 도시락 20봉', 7400], ['라면 5개입', 4100], ['생수 2L 6병', 3600],
  ['고추장 3kg', 15800], ['된장 3kg', 12900], ['체다 슬라이스 치즈 1.8kg', 17500], ['굴소스 2.2kg', 11400],
  ['토마토케첩 3.3kg', 8600], ['마요네즈 3.2kg', 9900], ['냉동 물만두 1kg', 6800], ['베이킹파우더 1kg', 7900],
  ['진간장 1.8L', 6100], ['올리고당 1.2kg', 3900], ['참기름 1.8L', 21500], ['쌀국수면 1kg', 5200],
  ['물엿 2.45kg', 5900], ['통깨 1kg', 13800], ['식초 1.8L', 3300], ['슬라이스 햄 1kg', 12300],
];
const REMAIN = TOTAL - questions.length;
const half = Math.ceil(REMAIN / 2);
generate(half, () => {
  const [name, C] = pick(PRODUCTS), k = pick([2, 3, 4, 5, 6, 10]);
  const P = round(C / (1 - 0.1166 - 0.08), 10);
  const more = rand() < 0.6;
  const shown = more ? `${name} × ${k}개 묶음` : `${name} 1개`;
  const mine = more ? `${name} 1개` : `${name} × ${k}개 묶음`;
  const price = more ? P : round(P * k, 10);
  const q = `내 상품은 '${mine}'(판매가 ${won(price)})인데, 쿠팡 주문 상세에 '${shown}'${more ? '으로' : '로'} 표시된 주문이 들어왔다. 가장 알맞은 판단은?`;
  const opts = more
    ? ['고객은 ' + k + '개를 기대하니, 발주 전에 매칭 오류를 확인하고 고객 안내·취소나 매칭 분리를 검토한다', '평소처럼 1개를 바로 발주한다', '상품을 지우고 같은 상품을 새로 등록하기를 반복한다', '모든 상품 가격을 즉시 일괄 인상한다']
    : ['내 묶음 가격이 1개 상품처럼 보여 비싸 보이므로, 수량 혼란을 막게 매칭 분리를 요청하고 주문 수량을 확인한다', '아무 문제 없으니 그대로 둔다', '상품을 지우고 같은 상품을 새로 등록하기를 반복한다', '모든 상품 가격을 즉시 일괄 인하한다'];
  const e = more
    ? `내 1개 가격(${won(price)})이 ${k}개 묶음 페이지에 붙어 내가 가장 싸 보이는 상황입니다. 고객은 ${k}개를 기대하므로 1개를 보내면 오배송 클레임, ${k}개를 보내면 큰 손실입니다. 돈이 나가기 전인 발주 전에 확인하고, 매칭 분리를 요청하세요. 지우고 다시 올리기는 2026년 매칭 정책과 충돌할 수 있습니다.`
    : `내 ${k}개 묶음이 1개 상품 페이지에 붙어 ${k}배 비싸 보이는 상황입니다. 판매 기회를 잃고 받은 수량 때문에 문의가 생길 수 있으니 매칭 분리를 요청하고, 들어온 주문은 고객이 기대한 수량을 확인한 뒤 발주합니다.`;
  return addQ(16, 'mc', q, opts, e);
});
generate(TOTAL - questions.length, () => {
  const [name, C] = pick(PRODUCTS), k = pick([2, 3, 4, 5, 6, 10]);
  const P = round(C / (1 - 0.1166 - 0.08), 10);
  const recv = P * (1 - 0.1166), cost = C * k, loss = cost - recv;
  const q = `'${name} 1개'(공급사 입금액 ${won(C)}, 판매가 ${won(P)})가 '${k}개 묶음' 페이지에 잘못 묶여 팔렸다. 고객 기대대로 ${k}개를 보내면 이 주문의 손실은 약 얼마인가? (수수료 11.66%)`;
  const f = v => `약 ${won(round(v, 10))} 손실`;
  const opts = distinct(loss, [cost - P, C * (k - 1), P * k - C, loss / 2], f, 0.04);
  return addQ(16, 'mc', q, opts, `공급사에 ${won(C)} × ${k} = ${won(cost)}을 내야 하는데, 받는 돈은 판매가 ${won(P)}에서 수수료를 뺀 약 ${won(round(recv, 10))}입니다. 손실은 약 ${won(round(loss, 10))}입니다. 이런 주문 몇 건이면 한 달 마진이 사라지므로 발주 전 확인이 필수입니다.`);
});

// ---------- 3) 마무리: 보기 섞기, 검증, 저장 ----------
if (questions.length !== TOTAL) throw new Error('문제 수 오류: ' + questions.length);
const shuffleRand = mulberry32(777);
const out = questions.map((x, i) => {
  const id = i + 1;
  if (x.type === 'ox') return { i: id, c: x.c, t: 'ox', q: x.q, o: ['O', 'X'], a: x.opts[0] === 'O' ? 0 : 1, e: x.e };
  const idx = [0, 1, 2, 3];
  for (let j = 3; j > 0; j--) { const r = Math.floor(shuffleRand() * (j + 1)); [idx[j], idx[r]] = [idx[r], idx[j]]; }
  return { i: id, c: x.c, t: 'mc', q: x.q, o: idx.map(n => x.opts[n]), a: idx.indexOf(0), e: x.e };
});
chapters.sort((a, b) => a.id - b.id);
for (const ch of chapters) ch.count = out.filter(q => q.c === ch.id).length;
const ansDist = [0, 0, 0, 0]; out.filter(q => q.t === 'mc').forEach(q => ansDist[q.a]++);
const oxDist = { O: 0, X: 0 }; out.filter(q => q.t === 'ox').forEach(q => oxDist[q.a === 0 ? 'O' : 'X']++);
const data = { version: '2026-12-06', total: out.length, chapters, questions: out };
fs.writeFileSync(path.join(ROOT, 'web', 'questions.js'), 'window.QUIZ=' + JSON.stringify(data) + ';\n');
console.log(`직접 쓴 문제 ${handCount}개 + 생성 문제 ${out.length - handCount}개 = ${out.length}개`);
console.log('챕터별:', chapters.map(c => `${c.id}:${c.count}`).join(' '));
console.log('객관식 정답 위치 분포:', ansDist.join('/'), ' OX 분포:', JSON.stringify(oxDist));
