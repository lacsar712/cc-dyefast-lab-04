/* 色牢度染厂台 · pads */
(function () {
  const KEYS = ['id', 'run_no', 'lot_no', 'recipe_no', 'speed_mpm', 'status', 'revertible', 'refusal_reason', 'note'];
  const renderStrips = (items) => {
    const host = document.getElementById('pad-strips');
    if (!host) return;
    const fallen = items.filter((r) => r.status === '已落布');
    if (!fallen.length) { host.innerHTML = '<p class="muted">当前无已落布轧车</p>'; return; }
    host.innerHTML = fallen.map((r) =>
      `<p class="pad-strip ${r.locked ? 'locked' : ''}">` +
      `<strong>${DF.esc(r.run_no)}</strong> · ${DF.esc(r.lot_no)} · ` +
      `<span class="${DF.statusTone(r.status)}">${DF.esc(r.status)}</span> · ` +
      `回退：${r.revertible ? '可回退' : '锁存禁止'} · ` +
      `拒因：${DF.esc(r.refusal_reason || '暂无回退申请')}</p>`
    ).join('');
  };
  DF.bindPage({
    active: 'pads',
    apiBase: '/api/pads',
    preferredKeys: KEYS,
    loadUrl: '/api/pads/list',
    afterRender: renderStrips,
    formMap: {
      speed_mpm: (v) => Number(v),
    },
  });
})();
