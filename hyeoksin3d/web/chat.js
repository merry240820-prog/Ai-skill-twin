// 혁신3D 채팅 설계 — 말(채팅)로 설명하면 3D 부품을 만들고 조립까지 한다.
//  · 엔진: 내장 한국어 해석기(인터넷 없이) / Claude AI(API 키가 있을 때) / 자동
//  · 유형 모델: 자주 쓰는 부품을 이름+치수 변수로 등록해 두면 "외경 150 내 플랜지"처럼 불러 쓴다
//  · 결과에서 바로 2D 도면, 파일 일괄 저장(STEP·STL·PDF·DXF·조립품)
//  · 바이브 설계: Claude가 직접 그리고 → 화면 사진·측정값으로 스스로 검토·수정 → 사용자는 맞아요/아니에요/보완만

const EXAMPLES = [
  '100x60x10 판에 지름 10 구멍 4개, 지름 10 길이 30 핀 4개를 구멍에 조립',
  '외경 120 내경 40 두께 12 플랜지, PCD 90에 M8 볼트 구멍 6개',
  '가로 80 세로 50 높이 30 블록, 모서리 R5, 속 비우기 두께 2',
  '두께 5 L브래킷 가로 60 높이 40 폭 30',
  '지름 20 길이 80 축',
];

const VIBE_EXAMPLES = [
  '탁상용 스마트폰 거치대, 각도 60도, 충전 케이블 구멍',
  '모터 브래킷: NEMA17 모터 고정판 + 바닥 고정용 L자, M3 구멍',
  '지름 60 풀리, 폭 20, 축 구멍 8mm, 키홈, 측면 무게 줄임 구멍 4개',
  '작은 기어박스 케이스: 80x60x40, 뚜껑 분리, 모서리 볼트 4개, 축 구멍 2개',
];
const lsGet = (k, d) => { try { const v = localStorage.getItem('hyeoksin3d.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } };
const lsSet = (k, v) => { try { localStorage.setItem('hyeoksin3d.' + k, JSON.stringify(v)); } catch { /* 저장 불가 */ } };

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

export function createChat(ctx) {
  const { api, post, toast, icon } = ctx;
  let host = null, log = null, input = null;
  let engine = 'auto';
  let settings = { engine: 'auto', has_key: false, key_hint: '' };
  let lastBodies = [];
  let sending = false;
  let vibeOn = lsGet('vibe', false);
  let vibeActive = false;   // 지금 다듬고 있는 바이브 설계가 있다
  let pendingFb = null;     // 'no' | 'improve' — 다음 입력을 피드백으로 보낸다
  let reviews = lsGet('vibeReviews', 2);

  function build() {
    host = document.createElement('aside');
    host.id = 'chat';
    host.hidden = true;
    host.innerHTML = `
      <div class="chat-head">
        <span class="chat-title">${icon('chat', 18)}채팅 설계</span>
        <button class="ghost icon-btn small" id="c-tpl" title="유형 모델 관리">${icon('template', 16)}</button>
        <button class="ghost icon-btn small" id="c-set" title="설정 (엔진 · API 키)">${icon('gear', 16)}</button>
        <button class="ghost icon-btn small" id="c-close" title="닫기">${icon('close', 16)}</button>
      </div>
      <div class="vibe-bar"><label class="switch"><input type="checkbox" id="c-vibe"><i></i></label>
        <div><b>바이브 설계</b><small>Claude가 직접 그리고, 화면을 보며 스스로 검토합니다. 나는 맞다·아니다·보완만.</small></div></div>
      <div class="chat-engine"><div class="seg" id="c-engine"><button data-v="auto">자동</button><button data-v="local">내장 해석기</button><button data-v="claude">Claude AI</button></div>
        <span id="c-engine-note"></span></div>
      <div class="chat-log" id="c-log"></div>
      <div class="chat-input">
        <textarea id="c-text" rows="3" placeholder="만들 부품을 설명하세요. 예) 100x60x10 판에 지름 10 구멍 4개 (Enter 보내기 · Shift+Enter 줄바꿈)"></textarea>
        <div class="chat-send">
          <label title="이전 채팅 결과를 지우고 새로 만듭니다"><input type="checkbox" id="c-new"> 새로 만들기</label>
          <button class="primary" id="c-send">${icon('send', 16)}보내기</button>
        </div>
      </div>`;
    document.querySelector('main').appendChild(host);
    log = host.querySelector('#c-log');
    input = host.querySelector('#c-text');
    host.querySelector('#c-close').onclick = close;
    host.querySelector('#c-set').onclick = openSettings;
    host.querySelector('#c-tpl').onclick = openTemplates;
    host.querySelector('#c-send').onclick = send;
    host.querySelectorAll('#c-engine button').forEach((b) => (b.onclick = () => setEngine(b.dataset.v, true)));
    host.querySelector('#c-vibe').checked = vibeOn;
    host.querySelector('#c-vibe').onchange = (e) => setVibe(e.target.checked);
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
      if (e.key === 'Escape') close();
    });
    welcome();
  }

  function setVibe(on) {
    vibeOn = on;
    lsSet('vibe', on);
    host.classList.toggle('vibe', on);
    host.querySelector('.chat-engine').hidden = on;
    pendingFb = null;
    placeholder();
    if (on && !settings.has_key && !log.querySelector('.vibe-nokey')) {
      addMsg('bot err vibe-nokey', '<div class="reply">바이브 설계는 Claude API가 필요합니다. 위 ⚙ 설정에서 API 키를 넣어 주세요(또는 명령 프롬프트에서 <code>ant auth login</code>).</div>');
    } else if (on && !log.querySelector('.vibe-intro')) {
      const el = addMsg('bot vibe-intro', `<p><b>바이브 설계</b> — 만들고 싶은 것을 말만 하세요. 제가 그린 뒤 화면을 직접 보고 ${reviews}번까지 스스로 검토·수정해서 보여 드립니다.
        결과를 보고 <b>맞아요 / 아니에요 / 보완할게요</b>만 눌러 주세요.</p>
        <div class="chips">${VIBE_EXAMPLES.map((x) => `<button class="chip-ex">${esc(x)}</button>`).join('')}</div>`);
      el.querySelectorAll('.chip-ex').forEach((b) => (b.onclick = () => { input.value = b.textContent; input.focus(); }));
    }
  }
  function placeholder() {
    input.placeholder = pendingFb === 'no' ? '무엇이 다른가요? (비워 두고 보내면 처음부터 다르게 다시 그립니다)'
      : pendingFb === 'improve' ? '무엇을 보완할까요? 예) 구멍을 M10으로, 벽 두께 2mm 더, 모서리 둥글게'
      : vibeOn ? (vibeActive ? '이어서 고칠 점을 말하거나, "새로 만들기"를 체크하고 새 설계를 말하세요' : '그릴 것을 설명하세요. 예) NEMA17 모터 브래킷, M3 구멍')
      : '만들 부품을 설명하세요. 예) 100x60x10 판에 지름 10 구멍 4개 (Enter 보내기 · Shift+Enter 줄바꿈)';
    host.querySelector('#c-send').lastChild.textContent = pendingFb ? '피드백 보내기' : '보내기';
  }

  function welcome() {
    log.innerHTML = `<div class="msg bot intro">
      <p><b>말로 설명하면 3D 부품을 만들어 드립니다.</b> 치수(mm), 구멍, 모서리 R·C, 속 비우기, 여러 부품의 조립까지 한 번에 쓸 수 있어요.</p>
      <p class="sub">만든 뒤에는 <b>2D 도면</b>, <b>파일 일괄 저장</b>(STEP·STL·PDF·DXF·조립품)을 바로 누를 수 있습니다. 자주 쓰는 부품은 <b>유형으로 저장</b>해 두면 이름만으로 다시 만듭니다.</p>
      <div class="chips">${EXAMPLES.map((x) => `<button class="chip-ex">${esc(x)}</button>`).join('')}</div></div>`;
    log.querySelectorAll('.chip-ex').forEach((b) => (b.onclick = () => { input.value = b.textContent; input.focus(); }));
  }

  function setEngine(v, persist) {
    engine = v;
    host.querySelectorAll('#c-engine button').forEach((b) => b.classList.toggle('on', b.dataset.v === v));
    const note = host.querySelector('#c-engine-note');
    if (v === 'local') note.textContent = '인터넷 없이 동작';
    else if (settings.has_key) note.textContent = v === 'auto' ? 'Claude 사용 (키 있음)' : `키 ${settings.key_hint}`;
    else note.innerHTML = v === 'claude' ? '<span class="warn">API 키 필요 — ⚙ 설정</span>' : '키 없음 → 내장 해석기';
    if (persist) post('/api/settings', { engine: v }).then((s) => { settings = s; }).catch(() => {});
  }

  function addMsg(cls, html) {
    const el = document.createElement('div');
    el.className = `msg ${cls}`;
    el.innerHTML = html;
    log.querySelector('.intro')?.classList.add('small');
    log.appendChild(el);
    log.scrollTop = log.scrollHeight;
    return el;
  }

  async function send() {
    const text = input.value.trim();
    if (sending) return;
    if (vibeOn) { vibeSend(text); return; }
    if (!text) return;
    sending = true;
    input.value = '';
    addMsg('me', esc(text).replace(/\n/g, '<br>'));
    const wait = addMsg('bot pending', `<i class="dots"><b></b><b></b><b></b></i> ${engine === 'local' || (!settings.has_key && engine === 'auto') ? '해석하고 만드는 중' : 'Claude가 설계하는 중'}`);
    const fresh = host.querySelector('#c-new').checked;
    try {
      const r = await post('/api/chat', { text, engine, new: fresh });
      host.querySelector('#c-new').checked = false;
      wait.remove();
      lastBodies = r.bodies;
      await ctx.applyState(r.state, { fit: true });
      const names = r.state.bodies.filter((b) => r.bodies.includes(b.id)).map((b) => b.name);
      const el = addMsg('bot', `
        <div class="who">${r.engine === 'claude' ? 'Claude AI' : '내장 해석기'}</div>
        <div class="reply"></div>
        ${r.notes?.length ? `<ul class="notes">${r.notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}
        <div class="made">${icon('body', 14)}${names.length ? esc(names.join(', ')) : '만든 부품 없음'}</div>
        <div class="acts">
          <button data-a="drawing">${icon('drawing', 15)}2D 도면</button>
          <button data-a="bundle">${icon('bundle', 15)}파일 일괄 저장</button>
          <button data-a="tpl">${icon('template', 15)}유형으로 저장</button>
        </div>`);
      el.querySelector('.reply').textContent = r.reply;
      const ids = r.bodies.slice();
      const script = r.script;
      el.querySelector('[data-a=drawing]').onclick = () => ctx.openDrawing(ids[0]);
      el.querySelector('[data-a=bundle]').onclick = () => bundle(ids);
      el.querySelector('[data-a=tpl]').onclick = () => saveAsTemplate(script);
    } catch (e) {
      wait.remove();
      const el = addMsg('bot err', '<div class="reply"></div>');
      el.querySelector('.reply').textContent = e.message;
    } finally {
      sending = false;
      input.focus();
    }
  }

  // ------------------------------------------------------------ 바이브 설계
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  async function shots(ids) { await sleep(120); return ctx.snapshots(ids); }

  async function vibeSend(text) {
    const fresh = host.querySelector('#c-new').checked || !vibeActive;
    const fb = pendingFb || (fresh ? null : 'improve');
    if (!text && fb !== 'no') return;
    sending = true;
    input.value = '';
    if (fb) addMsg('me', `<span class="fbtag ${fb}">${fb === 'no' ? '아니에요' : '보완'}</span> ${esc(text || '처음부터 다시')}`);
    else addMsg('me', esc(text).replace(/\n/g, '<br>'));
    pendingFb = null;
    placeholder();
    const wait = addMsg('bot pending', '');
    const say = (t) => { wait.innerHTML = `<i class="dots"><b></b><b></b><b></b></i> ${esc(t)}`; log.scrollTop = log.scrollHeight; };
    const trail = [];
    try {
      let r;
      if (fb) {
        say('지금 화면을 찍어 Claude에게 보여 주는 중');
        const images = await shots(lastBodies);
        say('Claude가 피드백을 반영해 다시 그리는 중');
        r = await post('/api/vibe/feedback', { kind: fb, text, images });
      } else {
        say('Claude가 설계하고 그리는 중 (30초~2분)');
        r = await post('/api/vibe/start', { text });
        host.querySelector('#c-new').checked = false;
      }
      r.issues?.forEach((x) => trail.push(['fix', x]));
      await show(r);
      // 스스로 검토: 화면 사진 + 측정값을 보고 요청과 다르면 고친다
      for (let k = 1; k <= reviews; k++) {
        say(`자체 검토 ${k}/${reviews} — 결과 화면을 보고 확인하는 중`);
        const images = await shots(lastBodies);
        const v = await post('/api/vibe/review', { images });
        if (!v.changed) { trail.push(['ok', `검토 ${k}: ${v.reply || '요청대로입니다'}`]); break; }
        v.issues.forEach((x) => trail.push(['fix', `검토 ${k}: ${x}`]));
        r = { ...r, ...v, reply: v.reply || r.reply };
        await show(v);
      }
      wait.remove();
      vibeActive = true;
      card(r, trail, await shots(lastBodies));
    } catch (e) {
      wait.remove();
      const el = addMsg('bot err', '<div class="reply"></div>');
      el.querySelector('.reply').textContent = e.message;
    } finally {
      sending = false;
      placeholder();
      input.focus();
    }
  }
  async function show(r) {
    lastBodies = r.bodies;
    await ctx.applyState(r.state, { fit: true });
  }

  function card(r, trail, images) {
    const ids = r.bodies.slice();
    const script = r.script;
    const el = addMsg('bot vibe-card', `
      <div class="who">바이브 설계 · 시안 ${r.round}</div>
      <div class="reply"></div>
      ${trail.length ? `<ul class="trail">${trail.map(([k, t]) => `<li class="${k}">${esc(t)}</li>`).join('')}</ul>` : ''}
      ${r.notes?.length ? `<ul class="notes">${r.notes.map((n) => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}
      <div class="thumbs">${images.map((im) => `<img alt="${esc(im.view)}" title="${esc(im.view)}" src="data:${im.media_type};base64,${im.data}">`).join('')}</div>
      <div class="verdict">
        <button data-v="yes">${icon('check', 15)}맞아요</button>
        <button data-v="no">${icon('close', 15)}아니에요</button>
        <button data-v="improve">${icon('sketch', 15)}보완할게요</button>
      </div>
      <div class="acts">
        <button data-a="drawing">${icon('drawing', 15)}2D 도면</button>
        <button data-a="bundle">${icon('bundle', 15)}파일 일괄 저장</button>
        <button data-a="tpl">${icon('template', 15)}유형으로 저장</button>
      </div>`);
    el.querySelector('.reply').textContent = r.reply;
    el.querySelectorAll('.thumbs img').forEach((im) => (im.onclick = () => im.classList.toggle('big')));
    el.querySelector('[data-a=drawing]').onclick = () => ctx.openDrawing(ids[0]);
    el.querySelector('[data-a=bundle]').onclick = () => bundle(ids);
    el.querySelector('[data-a=tpl]').onclick = () => saveAsTemplate(script);
    const vbtn = el.querySelectorAll('.verdict button');
    vbtn.forEach((b) => (b.onclick = async () => {
      vbtn.forEach((x) => x.classList.toggle('on', x === b));
      if (b.dataset.v === 'yes') {
        try {
          await post('/api/vibe/accept', {});
          pendingFb = null;
          addMsg('bot', '<div class="reply">확정했습니다. <b>2D 도면</b>이나 <b>파일 일괄 저장</b>으로 바로 내보낼 수 있어요. 다음 것을 그리려면 새로 말해 주세요.</div>');
          vibeActive = false;
        } catch (e) { toast(e.message, true); }
      } else {
        pendingFb = b.dataset.v;
        vibeActive = true;
      }
      placeholder();
      input.focus();
    }));
  }

  // ------------------------------------------------------------ 파일 일괄 저장
  async function bundle(ids) {
    const st = ctx.getState();
    let bodies = st.bodies.filter((b) => ids.includes(b.id));
    if (!bodies.length) bodies = st.bodies.filter((b) => b.visible);
    if (!bodies.length) { toast('저장할 부품이 없습니다', true); return; }
    // 같은 형상 복제본(핀 1, 핀 2…)은 도면을 한 번만 만든다
    const parts = [];
    const drawn = new Set();
    for (const b of bodies) {
      const base = b.name.replace(/\s+\d+$/, '');
      let sheet = null, prims = null;
      if (!drawn.has(base)) {
        drawn.add(base);
        try { ({ sheet, prims } = await ctx.drawingHeadless(b.id, base)); } catch (e) { toast(`${b.name} 도면 생략: ${e.message}`, true); }
      }
      parts.push({ body: b.id, sheet, prims });
    }
    const blob = await api('/api/export/bundle', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ parts, assembly: bodies.length > 1 }) });
    await ctx.saveBlob(blob, `${ctx.getDocName()}_파일묶음.zip`);
  }

  // ------------------------------------------------------------ 유형 모델
  async function saveAsTemplate(script) {
    const parts = script?.parts || [];
    if (!parts.length) return;
    let part = 0;
    if (parts.length > 1) {
      const pick = prompt(`어느 부품을 유형으로 저장할까요?\n${parts.map((p, i) => `${i + 1}. ${p.name}`).join('\n')}`, '1');
      if (!pick) return;
      part = Math.max(0, Math.min(parts.length - 1, (parseInt(pick, 10) || 1) - 1));
    }
    const name = prompt('유형 이름 (채팅에서 이 이름을 쓰면 다시 만들어집니다)', parts[part].name.replace(/\s+\d+$/, ''));
    if (!name) return;
    try {
      await post('/api/templates/from_chat', { name: name.trim(), part });
      toast(`유형 모델 "${name.trim()}" 저장 — 예) "${name.trim()}" 또는 치수를 바꿔 "외경 150 ${name.trim()}"`);
    } catch (e) { toast(e.message, true); }
  }

  function modal(title, inner) {
    const m = document.createElement('div');
    m.className = 'modal';
    m.innerHTML = `<div class="modal-box"><div class="pane-head">${title}<button class="ghost icon-btn small m-x" title="닫기">${icon('close', 16)}</button></div><div class="modal-body">${inner}</div></div>`;
    document.body.appendChild(m);
    const shut = () => m.remove();
    m.querySelector('.m-x').onclick = shut;
    m.addEventListener('click', (e) => { if (e.target === m) shut(); });
    m.addEventListener('keydown', (e) => { if (e.key === 'Escape') shut(); });
    return { el: m, close: shut };
  }

  async function openTemplates() {
    const m = modal(`${icon('template', 18)}<span>유형 모델</span>`, `
      <p class="hint">자주 만드는 부품의 '틀'입니다. 채팅에 이름(또는 별칭)과 바꿀 치수만 쓰면 됩니다. 예) <code>외경 150 플랜지</code>, <code>길이 120 핀 3개</code>.
      채팅 결과의 <b>유형으로 저장</b>을 누르면 내 유형이 생기고, 치수는 변수가 되어 다음에 바꿔 쓸 수 있습니다.</p>
      <div id="t-list" class="tpl-list"></div>
      <details class="tpl-adv"><summary>고급: JSON으로 유형 직접 정의</summary>
        <p class="hint">params의 각 변수는 <code>{"default": 값, "keys": ["채팅에서 쓸 말"]}</code>. part 안의 숫자 자리에 <code>"=식"</code>(예: <code>"=od/2"</code>)을 쓸 수 있습니다.</p>
        <textarea id="t-json" rows="9" spellcheck="false"></textarea>
        <div class="btns"><button class="ok" id="t-add">${icon('check', 16)}유형 추가</button></div>
        <div class="err" id="t-err"></div>
      </details>`);
    m.el.querySelector('#t-json').value = JSON.stringify({
      name: '스페이서', aliases: ['간격링'],
      params: { od: { default: 20, keys: ['외경', '바깥지름'] }, id: { default: 8.4, keys: ['내경', '안지름'] }, h: { default: 5, keys: ['두께', '높이', '길이'] } },
      part: { base: { type: 'tube', od: '=od', id: '=id', h: '=h' }, features: [{ type: 'chamfer', edges: 'all', c: 0.3 }] },
    }, null, 2);
    const render = (list) => {
      m.el.querySelector('#t-list').innerHTML = list.map((t) => `<div class="tpl ${t.builtin ? 'builtin' : ''}">
        <div class="tpl-top"><b>${esc(t.name)}</b>${t.aliases?.length ? `<span class="al">${esc(t.aliases.slice(0, 5).join(' · '))}</span>` : ''}
          ${t.builtin ? '<span class="tag">기본</span>' : `<button class="ghost icon-btn small t-del" data-n="${esc(t.name)}" title="삭제">${icon('trash', 14)}</button>`}</div>
        <div class="tpl-params">${Object.entries(t.params).map(([k, v]) => {
          const keys = t.template?.params?.[k]?.keys || [];
          return `<span>${esc(keys[0] || k)} <code>${esc(v)}</code></span>`;
        }).join('')}</div></div>`).join('');
      m.el.querySelectorAll('.t-del').forEach((b) => (b.onclick = async () => {
        if (!confirm(`유형 "${b.dataset.n}"을(를) 삭제할까요?`)) return;
        try { render(await api(`/api/templates/${encodeURIComponent(b.dataset.n)}`, { method: 'DELETE' })); } catch (e) { toast(e.message, true); }
      }));
    };
    m.el.querySelector('#t-add').onclick = async () => {
      const err = m.el.querySelector('#t-err');
      err.textContent = '';
      try {
        const t = JSON.parse(m.el.querySelector('#t-json').value);
        render(await post('/api/templates', { template: t }));
        toast(`유형 "${t.name}" 추가`);
      } catch (e) { err.textContent = e instanceof SyntaxError ? 'JSON 형식이 올바르지 않습니다' : e.message; }
    };
    try { render(await api('/api/templates')); } catch (e) { toast(e.message, true); }
  }

  async function openSettings() {
    const m = modal(`${icon('gear', 18)}<span>채팅 설정</span>`, `
      <div class="sect">해석 엔진</div>
      <p class="hint"><b>내장 해석기</b>는 인터넷 없이 이 PC에서만 동작합니다(판·블록·핀·파이프·플랜지·L브래킷·단축 + 내 유형 모델).
      <b>Claude AI</b>는 인터넷과 API 키가 있으면 더 복잡한 설명도 이해합니다. <b>자동</b>은 키가 있으면 Claude, 없으면 내장 해석기를 씁니다.</p>
      <div class="sect">바이브 설계</div>
      <div class="row"><label for="s-rev">자체 검토</label><select id="s-rev">${[0, 1, 2, 3].map((n) => `<option value="${n}" ${n === reviews ? 'selected' : ''}>${n === 0 ? '안 함' : `최대 ${n}번`}</option>`).join('')}</select></div>
      <p class="hint">그린 뒤 Claude가 결과 화면(등각·정면·윗면·우측면)과 측정값을 보고 스스로 고치는 횟수입니다. 많을수록 정확하지만 시간과 토큰을 더 씁니다.</p>
      <div id="s-pc">
      <div class="sect">Claude API 키</div>
      <p class="hint" id="s-status"></p>
      <div class="row"><label for="s-key">새 키</label><input id="s-key" type="password" autocomplete="off" placeholder="sk-ant-…"></div>
      <p class="hint">키는 이 PC의 사용자 폴더(%LOCALAPPDATA%\\Hyeoksin3D\\settings.json)에만 저장되고 Anthropic API로만 전송됩니다.
      키 대신 명령 프롬프트에서 <code>ant auth login</code>으로 로그인하거나 환경 변수 <code>ANTHROPIC_API_KEY</code>를 설정해도 됩니다.</p>
      <div class="btns"><button class="ok" id="s-save">${icon('check', 16)}저장</button><button id="s-del">키 지우기</button></div>
      <div class="sect">폰 연결 (안드로이드 앱)</div>
      <div class="phone-row"><label class="switch"><input type="checkbox" id="p-on"><i></i></label><span>같은 Wi-Fi의 폰에서 이 PC의 혁신3D를 쓸 수 있게 합니다</span></div>
      <div id="p-info" class="phone-info" hidden></div>
      <p class="hint">계산은 이 PC가 하고 폰은 화면만 씁니다. 처음 켤 때 Windows 방화벽 창이 뜨면 <b>개인 네트워크 허용</b>을 누르세요.
      PIN을 아는 기기만 접속할 수 있고, <b>새 PIN</b>을 만들면 연결된 폰이 모두 끊깁니다. API 키·폰 연결 설정은 폰에서 바꿀 수 없습니다.</p>
      </div>
      <p class="hint" id="s-remote" hidden>폰에서 접속 중입니다. API 키와 폰 연결 설정은 PC 화면에서만 바꿀 수 있습니다.</p>`);
    m.el.querySelector('#s-rev').onchange = (e) => { reviews = Number(e.target.value); lsSet('vibeReviews', reviews); };
    const status = () => { m.el.querySelector('#s-status').textContent = settings.has_key ? `저장된 키: ${settings.key_hint}` : '저장된 키가 없습니다.'; };
    status();
    m.el.querySelector('#s-save').onclick = async () => {
      const k = m.el.querySelector('#s-key').value.trim();
      if (!k) { m.close(); return; }
      try { settings = await post('/api/settings', { anthropic_api_key: k }); setEngine(engine); toast('API 키를 저장했습니다'); m.close(); } catch (e) { toast(e.message, true); }
    };
    m.el.querySelector('#s-del').onclick = async () => {
      try { settings = await post('/api/settings', { anthropic_api_key: '' }); setEngine(engine); status(); toast('API 키를 지웠습니다'); } catch (e) { toast(e.message, true); }
    };
    if (settings.remote) {
      m.el.querySelector('#s-pc').hidden = true;
      m.el.querySelector('#s-remote').hidden = false;
      return;
    }
    const pinfo = (d) => {
      m.el.querySelector('#p-on').checked = d.enabled;
      const box = m.el.querySelector('#p-info');
      box.hidden = !d.enabled;
      box.innerHTML = d.enabled ? `
        <div class="kvp"><span>PIN</span><b class="pin">${esc(d.pin)}</b><button class="ghost" id="p-new">새 PIN</button></div>
        <div class="kvp"><span>앱에 넣을 주소</span><div>${d.urls.length ? d.urls.map((u) => `<code>${esc(u.replace('http://', ''))}</code>`).join(' ') : '<span class="warn">Wi-Fi 주소를 찾지 못했습니다</span>'}</div></div>
        <div class="kvp"><span>상태</span><span class="${d.running ? 'okc' : 'warn'}">${d.running ? '연결 대기 중 · 앱의 「PC 찾기」로 자동 연결됩니다' : esc(d.error || '시작하지 못했습니다')}</span></div>` : '';
      box.querySelector('#p-new')?.addEventListener('click', async () => {
        if (!confirm('새 PIN을 만들면 연결된 폰이 모두 끊깁니다. 계속할까요?')) return;
        try { pinfo(await post('/api/phone', { new_pin: true })); } catch (e) { toast(e.message, true); }
      });
    };
    m.el.querySelector('#p-on').onchange = async (e) => {
      try { pinfo(await post('/api/phone', { enabled: e.target.checked })); } catch (er) { toast(er.message, true); e.target.checked = !e.target.checked; }
    };
    api('/api/phone').then(pinfo).catch(() => {});
    m.el.querySelector('#s-key').focus();
  }

  async function open() {
    if (!host) build();
    host.hidden = false;
    document.body.classList.add('chat-open');
    try { settings = await api('/api/settings'); } catch { /* 기본값 */ }
    setEngine(settings.engine || 'auto');
    setVibe(vibeOn);
    ctx.onToggle?.();
    input.focus();
  }
  function close() {
    if (!host) return;
    host.hidden = true;
    document.body.classList.remove('chat-open');
    ctx.onToggle?.();
  }
  function toggle() { if (host && !host.hidden) close(); else open(); }
  return { open, close, toggle, isOpen: () => host && !host.hidden, send: (t) => { open().then(() => { input.value = t; send(); }); }, get lastBodies() { return lastBodies; } };
}
