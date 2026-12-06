/* 쿠팡 위탁판매 퀴즈 1000 — 오프라인 앱 */
(function () {
  'use strict';
  var D = window.QUIZ, Q = D.questions, CH = D.chapters;
  var byId = {}; Q.forEach(function (q) { byId[q.i] = q; });
  var $app = document.getElementById('app'), $title = document.getElementById('title');
  var $back = document.getElementById('back'), $foot = document.getElementById('foot'), $footIn = document.getElementById('footIn');

  // ---------- 저장 ----------
  var KEY = 'coupangQuiz1000.v1';
  var S = load();
  function load() {
    var d = { res: {}, wrong: {}, road: {}, rate: 1.0, auto: false, last: null };
    try { var s = JSON.parse(localStorage.getItem(KEY)); if (s) for (var k in s) d[k] = s[k]; } catch (e) {}
    return d;
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }

  // ---------- 음성 ----------
  var TTS = (function () {
    var bridge = window.AndroidTTS, seq = 0, curBtn = null, queue = [], voice = null;
    var synth = window.speechSynthesis;
    function pickVoice() {
      if (!synth) return;
      var vs = synth.getVoices().filter(function (v) { return /^ko/i.test(v.lang); });
      var pref = ['SunHi', 'Yuna', 'Heami', 'Female', '여성', 'Google 한국'];
      voice = null;
      for (var i = 0; i < pref.length && !voice; i++) voice = vs.filter(function (v) { return v.name.indexOf(pref[i]) >= 0; })[0] || null;
      voice = voice || vs[0] || null;
    }
    if (synth) { pickVoice(); synth.onvoiceschanged = pickVoice; }
    function chunks(text) {
      var raw = text.replace(/\s+/g, ' ').split(/([.!?。…])\s+/), parts = [], out = [];
      for (var k = 0; k < raw.length; k += 2) parts.push(raw[k] + (raw[k + 1] || ''));
      parts.forEach(function (p) {
        p = p.trim(); if (!p) return;
        if (out.length && out[out.length - 1].length < 8) out[out.length - 1] += ' ' + p; else out.push(p);
      });
      return out;
    }
    function clean(t) {
      return t.replace(/×/g, ' 곱하기 ').replace(/÷/g, ' 나누기 ').replace(/ − /g, ' 빼기 ').replace(/→/g, ', ')
        .replace(/≈/g, ' 약 ').replace(/~/g, '에서 ').replace(/\^/g, ' ');
    }
    function mark(on) { if (curBtn) curBtn.classList.toggle('on', on); if (!on) curBtn = null; }
    function stop() {
      seq++; queue = [];
      if (bridge) { try { bridge.stop(); } catch (e) {} }
      if (synth) synth.cancel();
      mark(false);
    }
    window.__ttsEvent = function (kind, id) {
      if (String(id) !== 'last-' + seq) return;
      mark(false);
    };
    function speak(text, btn) {
      var wasSame = btn && curBtn === btn;
      stop();
      if (wasSame) return;
      curBtn = btn || null; mark(true);
      var my = seq, list = chunks(clean(text));
      if (bridge) {
        list.forEach(function (c, i) { bridge.speak(c, S.rate, i === list.length - 1 ? 'last-' + my : 'p-' + my + '-' + i); });
        return;
      }
      if (!synth) { mark(false); return; }
      var i = 0;
      (function next() {
        if (my !== seq) return;
        if (i >= list.length) { mark(false); return; }
        var u = new SpeechSynthesisUtterance(list[i++]);
        u.lang = 'ko-KR'; if (voice) u.voice = voice; u.rate = S.rate; u.pitch = 1.05;
        u.onend = next; u.onerror = function () { if (my === seq) mark(false); };
        synth.speak(u);
      })();
    }
    return { speak: speak, stop: stop };
  })();
  document.getElementById('stopAll').onclick = TTS.stop;

  function spkBtn(text, label) {
    var b = el('button', 'spk', '🔊 ' + (label || '듣기'));
    b.onclick = function (ev) { ev.stopPropagation(); TTS.speak(text, b); };
    return b;
  }

  // ---------- 화면 스택 ----------
  var stack = [];
  function go(fn, arg, replace) { TTS.stop(); if (replace) stack.pop(); stack.push([fn, arg]); render(); }
  function render() { var top = stack[stack.length - 1]; $foot.style.display = 'none'; $footIn.innerHTML = ''; $app.innerHTML = ''; top[0](top[1]); $back.style.visibility = stack.length > 1 ? 'visible' : 'hidden'; window.scrollTo(0, 0); }
  window.appBack = function () { TTS.stop(); if (stack.length > 1) { stack.pop(); render(); return true; } return false; };
  $back.onclick = function () { window.appBack(); };
  window.addEventListener('popstate', function () { if (window.appBack()) history.pushState(null, ''); });
  history.pushState(null, '');

  // ---------- 도우미 ----------
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function card(parent, html) { var c = el('div', 'card', html || ''); parent.appendChild(c); return c; }
  function btn(parent, text, fn, cls) { var b = el('button', 'btn ' + (cls || ''), text); b.onclick = fn; parent.appendChild(b); return b; }
  function chapStats(id) {
    var qs = Q.filter(function (q) { return id == null || q.c === id; }), done = 0, ok = 0;
    qs.forEach(function (q) { var r = S.res[q.i]; if (r != null) { done++; if (r) ok++; } });
    return { n: qs.length, done: done, ok: ok };
  }
  function bar(p) { return '<div class="bar"><i style="width:' + Math.round(p * 100) + '%"></i></div>'; }
  function shuffle(a) { a = a.slice(); for (var i = a.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = a[i]; a[i] = a[j]; a[j] = t; } return a; }
  function chName(id) { var c = CH.filter(function (x) { return x.id === id; })[0]; return c ? c.title : ''; }

  // ---------- 홈 ----------
  function Home() {
    $title.textContent = '쿠팡 위탁판매 퀴즈 1000';
    var st = chapStats(null), wrongN = Object.keys(S.wrong).length;
    card($app, '<h2>나의 진행</h2><div class="row"><span class="big">' + st.done + '</span><span class="muted">/ ' + st.n + '문제 풀이 · 정답률 ' +
      (st.done ? Math.round(st.ok / st.done * 100) : 0) + '%</span></div>' + bar(st.done / st.n));
    var c = card($app);
    if (S.last) btn(c, '▶ 이어 풀기 · ' + esc(chName(S.last.c)), function () { startChapter(S.last.c, true); });
    var g = el('div', 'grid'); c.appendChild(g);
    btn(g, '📚 챕터별 학습', function () { go(Chapters); }, 'ghost');
    btn(g, '🎲 랜덤 모의고사 20', function () { startSet('랜덤 모의고사', shuffle(Q).slice(0, 20).map(function (q) { return q.i; })); }, 'ghost');
    btn(g, '❌ 오답노트 (' + wrongN + ')', function () { go(Wrong); }, 'ghost');
    btn(g, '🧭 다음 단계', function () { go(Road); }, 'ghost');
    btn(c, '⚙️ 설정 · 음성 속도', function () { go(Settings); }, 'ghost');
    card($app, '<h2>이렇게 쓰세요</h2><div class="muted">① 챕터마다 <b>이론 요점</b>을 먼저 듣고 → ② 문제를 풀고 → ③ 해설을 듣습니다. 틀린 문제는 자동으로 오답노트에 모입니다. 챕터 1~10은 개념, 11~16은 계산·실전 상황 문제입니다. 정책·수치는 2026년 12월 기준 자료이므로 실제 적용 전 쿠팡 윙 공지와 세무서·건강보험공단에서 다시 확인하세요.</div>');
  }

  // ---------- 챕터 목록 ----------
  function Chapters() {
    $title.textContent = '챕터별 학습';
    var c = card($app);
    CH.forEach(function (ch) {
      var st = chapStats(ch.id);
      var row = el('div', 'chap', '<div class="num">' + ch.id + '</div><div class="t"><b>' + esc(ch.title) + '</b><span class="muted">' +
        st.done + '/' + st.n + ' · 정답률 ' + (st.done ? Math.round(st.ok / st.done * 100) : 0) + '%</span>' + bar(st.done / st.n) + '</div>');
      row.onclick = function () { go(Chapter, ch.id); };
      c.appendChild(row);
    });
  }
  function Chapter(id) {
    var ch = CH.filter(function (x) { return x.id === id; })[0];
    $title.textContent = id + '. ' + ch.title;
    var c = card($app, '<h2>이론 요점</h2>');
    var all = ch.theory.join(' ');
    var top = el('div', 'row'); top.appendChild(spkBtn(all, '요점 전체 듣기')); c.appendChild(top);
    var ul = el('ul', 'theory'); c.appendChild(ul);
    ch.theory.forEach(function (t) { var li = el('li', '', '<span>' + esc(t) + '</span>'); li.appendChild(spkBtn(t, '')); ul.appendChild(li); });
    var st = chapStats(id), c2 = card($app, '<h2>문제 풀기</h2><div class="muted">' + st.n + '문제 · 푼 문제 ' + st.done + '개</div>');
    btn(c2, '▶ 순서대로 (이어서)', function () { startChapter(id, true); });
    btn(c2, '🔀 이 챕터 랜덤 10문제', function () {
      startSet(ch.title + ' 랜덤', shuffle(Q.filter(function (q) { return q.c === id; })).slice(0, 10).map(function (q) { return q.i; }));
    }, 'ghost');
    btn(c2, '↺ 처음부터 다시', function () { startChapter(id, false); }, 'ghost');
  }
  function startChapter(id, resume) {
    var ids = Q.filter(function (q) { return q.c === id; }).map(function (q) { return q.i; });
    var pos = 0;
    if (resume && S.last && S.last.c === id) pos = Math.min(S.last.pos, ids.length - 1);
    else if (resume) { for (pos = 0; pos < ids.length && S.res[ids[pos]] != null; pos++); if (pos >= ids.length) pos = 0; }
    go(Quiz, { name: id + '. ' + chName(id), ids: ids, pos: pos, chap: id, score: 0, answered: 0 });
  }
  function startSet(name, ids) { go(Quiz, { name: name, ids: ids, pos: 0, score: 0, answered: 0 }); }

  // ---------- 문제 풀기 ----------
  function Quiz(s) {
    var q = byId[s.ids[s.pos]];
    $title.textContent = s.name;
    if (s.chap) { S.last = { c: s.chap, pos: s.pos }; save(); }
    var c = card($app);
    c.appendChild(el('div', 'row', '<span class="tag">' + (s.pos + 1) + ' / ' + s.ids.length + '</span><span class="tag">' + q.c + '장 · ' + (q.t === 'ox' ? 'OX' : '4지선다') + '</span><span class="tag">#' + q.i + '</span>'));
    c.insertAdjacentHTML('beforeend', bar((s.pos) / s.ids.length));
    c.appendChild(el('div', 'q', esc(q.q)));
    var readQ = q.q + (q.t === 'mc' ? ' ' + q.o.map(function (o, i) { return (i + 1) + '번, ' + o + '.'; }).join(' ') : ' 오엑스로 답하세요.');
    var tools = el('div', 'row'); tools.appendChild(spkBtn(readQ, '문제 듣기')); c.appendChild(tools);
    var box = el('div', q.t === 'ox' ? 'ox' : ''); c.appendChild(box);
    var buttons = q.o.map(function (o, i) {
      var b = el('button', 'opt', q.t === 'ox' ? (o === 'O' ? '⭕' : '❌') : '<b>' + (i + 1) + '.</b> ' + esc(o));
      b.onclick = function () { answer(i); }; box.appendChild(b); return b;
    });
    var done = false;
    if (S.auto) setTimeout(function () { tools.firstChild.click(); }, 300);
    function answer(i) {
      if (done) return; done = true; TTS.stop();
      var ok = i === q.a;
      buttons.forEach(function (b, j) { b.disabled = true; if (j === q.a) b.classList.add('ok'); else if (j === i) b.classList.add('bad'); });
      S.res[q.i] = ok ? 1 : 0;
      if (ok) delete S.wrong[q.i]; else S.wrong[q.i] = 1;
      s.answered++; if (ok) s.score++;
      save();
      var ans = q.t === 'ox' ? q.o[q.a] : (q.a + 1) + '번, ' + q.o[q.a];
      var ex = el('div', 'expl', '<div class="verdict ' + (ok ? 'ok">정답입니다' : 'bad">오답입니다 · 정답 ' + esc(ans)) + '</div><div>' + esc(q.e) + '</div>');
      var r = el('div', 'row'); r.style.marginTop = '8px';
      var eb = spkBtn((ok ? '정답입니다. ' : '오답입니다. 정답은 ' + ans + '. ') + q.e, '해설 듣기'); r.appendChild(eb); ex.appendChild(r);
      c.appendChild(ex);
      if (S.auto) setTimeout(function () { eb.click(); }, 200);
      showNext();
      ex.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
    function showNext() {
      $foot.style.display = 'block'; $footIn.innerHTML = '';
      var last = s.pos >= s.ids.length - 1;
      var nb = el('button', 'btn', last ? '결과 보기' : '다음 문제 ›');
      nb.onclick = function () { if (last) go(Result, s, true); else { s.pos++; go(Quiz, s, true); } };
      $footIn.appendChild(nb);
    }
    if (s.pos > 0) {
      $foot.style.display = 'block';
      var pb = el('button', 'btn ghost', '‹ 이전'); pb.style.flex = '0 0 30%';
      pb.onclick = function () { s.pos--; go(Quiz, s, true); }; $footIn.appendChild(pb);
      var sk = el('button', 'btn ghost', '건너뛰기 ›');
      sk.onclick = function () { if (s.pos >= s.ids.length - 1) go(Result, s, true); else { s.pos++; go(Quiz, s, true); } }; $footIn.appendChild(sk);
      var orig = showNext; showNext = function () { $footIn.innerHTML = ''; orig(); };
    }
  }
  function Result(s) {
    $title.textContent = '결과';
    if (s.chap) { S.last = null; save(); }
    var p = s.answered ? Math.round(s.score / s.answered * 100) : 0;
    var c = card($app, '<h2>' + esc(s.name) + '</h2><div class="row"><span class="big">' + p + '점</span><span class="muted">' + s.score + ' / ' + s.answered + ' 정답</span></div>' + bar(p / 100) +
      '<p class="muted">' + (p >= 80 ? '좋습니다. 다음 챕터로 넘어가세요.' : '80% 이상이 목표입니다. 오답노트로 한 번 더 복습하세요.') + '</p>');
    btn(c, '❌ 오답노트 보기', function () { go(Wrong); }, 'ghost');
    btn(c, '🏠 처음으로', function () { stack = [stack[0]]; render(); });
  }

  // ---------- 오답노트 ----------
  function Wrong() {
    $title.textContent = '오답노트';
    var ids = Object.keys(S.wrong).map(Number).filter(function (i) { return byId[i]; }).sort(function (a, b) { return a - b; });
    var c = card($app, '<h2>틀린 문제 ' + ids.length + '개</h2><div class="muted">다시 풀어서 맞히면 목록에서 빠집니다.</div>');
    if (!ids.length) { c.insertAdjacentHTML('beforeend', '<p>아직 틀린 문제가 없습니다.</p>'); return; }
    btn(c, '▶ 오답만 다시 풀기', function () { startSet('오답 다시 풀기', ids); });
    btn(c, '🔀 오답 랜덤 순서로', function () { startSet('오답 랜덤', shuffle(ids)); }, 'ghost');
    var list = card($app);
    ids.slice(0, 200).forEach(function (i) {
      var q = byId[i], ans = q.t === 'ox' ? q.o[q.a] : q.o[q.a];
      var d = el('div', 'chap', '<div class="t"><span class="tag">' + q.c + '장 #' + q.i + '</span><div>' + esc(q.q) + '</div><div class="muted">정답: ' + esc(ans) + '</div></div>');
      list.appendChild(d);
    });
  }

  // ---------- 다음 단계 ----------
  var ROAD = [
    ['1단계 · 이론과 퀴즈 (1~2주)', [
      '챕터 1~10 개념 문제를 챕터별 정답률 80% 이상까지',
      '챕터 11~16 계산 문제로 내 숫자(자금·마진·세금)를 직접 계산해 보기',
      '오답노트가 0개가 될 때까지 반복',
    ]],
    ['2단계 · 시작 전 점검 (돈과 신분)', [
      '건강보험 피부양자 영향 확인 (공단 1577-1000) — 사업자등록 시 상실 가능',
      '회사원이라면 취업규칙의 겸업 금지 조항 확인',
      '투입 가능 자금 정하기 → 하루 매출 상한 = 자금 ÷ (원가율 × 정산 일수)',
      '정산 방식 선택: 빠른정산(셀러월렛) / 주정산 / 월정산 비용 비교',
    ]],
    ['3단계 · 사업자 세팅', [
      '홈택스 사업자등록 (간이/일반 선택, 업종 전자상거래 소매)',
      '통신판매업 신고 (구매안전서비스 이용확인증 필요) — 면제 대상이어도 쿠팡 요구 여부 확인',
      '쿠팡 윙 판매자 가입, 정산 계좌 등록',
      '사업용 통장·카드 분리, 셀러월렛 조건 확인',
      '공급사(도매처) 계약 조건: 배송비, 출고 마감 시간, 반품 처리, 세금계산서 발행',
    ]],
    ['4단계 · 자동화 확인 (개발자와)', [
      '등록 프로그램이 GTIN(바코드) 입력과 카탈로그 매칭 정책을 지키는지',
      '주간 등록 한도(옵션 단위)와 품절 상품 정리 기능이 있는지',
      '오노출(수량 불일치) 감지와 발주 전 확인 화면이 있는지',
      'API 키·계정 비밀번호 보관 방식, 미니PC 백업과 원격 접속 보안',
      '프로그램 비용(구독·AI 사용료)을 월 고정비로 계산',
    ]],
    ['5단계 · 소량 시범 운영 (2주)', [
      '마진이 확인된 상품만 소량 등록 (먼저 카탈로그 검색, 중복 등록 금지)',
      '매일: 발주 전 오노출 확인 → 공급사 발주 → 송장 입력',
      '고객 문의 24시간 내 답변, 판매자 점수 4항목 확인',
      '원산지·소비기한·반품 불가 사유 표시 점검',
    ]],
    ['6단계 · 한 달 리뷰와 확장 결정', [
      '실제 마진(수수료·반품·서버이용료 포함)과 묶인 돈 계산',
      '판매자 점수와 클레임 기록 확인 후 등록 수 늘릴지 결정',
      '부가세 신고 일정 확인, 필요하면 세무 상담',
      '확장 시 자금 한도를 먼저 다시 계산',
    ]],
  ];
  function Road() {
    $title.textContent = '다음 단계 로드맵';
    var total = 0, done = 0;
    ROAD.forEach(function (st, si) { st[1].forEach(function (_, j) { total++; if (S.road[si + '-' + j]) done++; }); });
    card($app, '<h2>진행 ' + done + ' / ' + total + '</h2>' + bar(done / total) + '<div class="muted">체크하면 저장됩니다. 순서대로 진행하세요.</div>');
    ROAD.forEach(function (st, si) {
      var c = card($app), d = el('div', 'step', '<h3>' + esc(st[0]) + '</h3>'); c.appendChild(d);
      var r = el('div', 'row'); r.appendChild(spkBtn(st[0] + '. ' + st[1].join('. ') + '.', '듣기')); d.appendChild(r);
      st[1].forEach(function (t, j) {
        var k = si + '-' + j, lab = el('label', 'chk' + (S.road[k] ? ' done' : ''), '<input type="checkbox"' + (S.road[k] ? ' checked' : '') + '><span>' + esc(t) + '</span>');
        lab.querySelector('input').onchange = function (e) { if (e.target.checked) S.road[k] = 1; else delete S.road[k]; save(); lab.classList.toggle('done', e.target.checked); };
        d.appendChild(lab);
      });
    });
    card($app, '<div class="warn">이 앱은 학습용입니다. 세금·건강보험·법률 판단은 세무서(126), 국민건강보험공단(1577-1000), 전문가에게 최종 확인하세요.</div>');
  }

  // ---------- 설정 ----------
  function Settings() {
    $title.textContent = '설정';
    var c = card($app, '<h2>음성</h2>');
    var l1 = el('label', 'set', '<span>읽기 속도 <b id="rv">' + S.rate.toFixed(1) + '</b></span><input type="range" min="0.6" max="1.6" step="0.1" value="' + S.rate + '">');
    l1.querySelector('input').oninput = function (e) { S.rate = Number(e.target.value); l1.querySelector('#rv').textContent = S.rate.toFixed(1); save(); };
    c.appendChild(l1);
    var l2 = el('label', 'set', '<span>문제·해설 자동 읽기</span><input type="checkbox"' + (S.auto ? ' checked' : '') + ' style="width:24px;height:24px;accent-color:#e8590c">');
    l2.querySelector('input').onchange = function (e) { S.auto = e.target.checked; save(); };
    c.appendChild(l2);
    var t = el('div', 'row'); t.style.marginTop = '10px'; t.appendChild(spkBtn('안녕하세요. 쿠팡 위탁판매 퀴즈 천 문제입니다. 이 목소리로 문제와 해설을 읽어 드립니다.', '목소리 테스트')); c.appendChild(t);
    c.insertAdjacentHTML('beforeend', '<p class="muted">목소리는 휴대폰의 음성 엔진을 씁니다. 소리가 안 나면 휴대폰 설정 → 접근성(또는 일반) → 텍스트 음성 변환(TTS)에서 Google 음성 엔진과 한국어 음성 데이터를 설치하세요.</p>');
    var c2 = card($app, '<h2>기록</h2>');
    btn(c2, '풀이 기록 초기화', function () {
      if (confirm('풀이 기록과 오답노트를 모두 지울까요?')) { S.res = {}; S.wrong = {}; S.last = null; save(); alert('초기화했습니다.'); }
    }, 'ghost');
    card($app, '<div class="muted">문제 ' + D.total + '개 · 자료 기준일 ' + esc(D.version) + '</div>');
  }

  go(Home);
})();
