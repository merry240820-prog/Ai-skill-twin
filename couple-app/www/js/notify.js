/* 알림 (앱 전용)
 * @capacitor/local-notifications 로 아침 한 문장 · 저녁 과정 · 밤 체크 알림을 예약한다.
 * 잠금 화면에 보여도 괜찮은 평범한 문구만 쓴다.
 * 앱을 열 때마다 앞으로 14일치를 다시 예약한다 (정확한 알람 권한 없이도 동작).
 */
(function (g) {
  const cap = g.Capacitor;
  const isNative = !!(cap && cap.isNativePlatform && cap.isNativePlatform());
  let LN = null;
  if (isNative) {
    try { LN = cap.registerPlugin ? cap.registerPlugin('LocalNotifications') : cap.Plugins.LocalNotifications; } catch (e) { LN = cap.Plugins && cap.Plugins.LocalNotifications; }
  }
  const DAYS = 14;
  const BASE = { morning: 1000, evening: 2000, night: 3000 };

  async function permission(ask) {
    if (!LN) return 'none';
    try {
      let p = await LN.checkPermissions();
      if (p.display !== 'granted' && ask) p = await LN.requestPermissions();
      return p.display;
    } catch (e) { return 'denied'; }
  }

  async function clear() {
    if (!LN) return;
    try {
      const pend = await LN.getPending();
      const mine = (pend.notifications || []).filter(n => n.id >= 1000 && n.id < 4000);
      if (mine.length) await LN.cancel({ notifications: mine.map(n => ({ id: n.id })) });
    } catch (e) { /* noop */ }
  }

  /** cfg: { morning:{on,h,m}, evening:{...}, night:{...} }, ctx: { quoteFor(date), evening(), night } */
  async function apply(cfg, ctx, ask) {
    if (!LN) return { ok: false, reason: 'web' };
    await clear();
    const kinds = ['morning', 'evening', 'night'].filter(k => cfg[k] && cfg[k].on);
    if (!kinds.length) return { ok: true, count: 0 };
    const perm = await permission(ask);
    if (perm !== 'granted') return { ok: false, reason: 'perm' };
    const list = [], now = new Date();
    for (let i = 0; i < DAYS; i++) {
      kinds.forEach(k => {
        const c = cfg[k];
        const at = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i, c.h, c.m, 0, 0);
        if (at <= now) return;
        const body = k === 'morning' ? ctx.quoteFor(at) : k === 'evening' ? ctx.evening() : ctx.night;
        list.push({
          id: BASE[k] + i,
          title: k === 'morning' ? ctx.morningTitle : '해해',
          body,
          largeBody: body,
          schedule: { at, allowWhileIdle: true },
          isExactNotification: false,
          extra: { tab: k === 'evening' ? 'program' : 'home' }
        });
      });
    }
    try { await LN.schedule({ notifications: list }); return { ok: true, count: list.length }; }
    catch (e) { return { ok: false, reason: String((e && e.message) || e) }; }
  }

  function onTap(fn) {
    if (!LN) return;
    try { LN.addListener('localNotificationActionPerformed', ev => { try { fn((ev && ev.notification && ev.notification.extra) || {}); } catch (e) { /* noop */ } }); } catch (e) { /* noop */ }
  }

  g.Notify = { available: () => !!LN, apply, onTap, permission };
})(window);
