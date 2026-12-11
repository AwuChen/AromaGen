/**
 * Real-time 3-AFC accuracy by navigation tier and emission policy (smell A / B).
 */
(function (global) {
  const TIERS = ['intra', 'adjacent', 'distant'];
  const POLICIES = ['independent', 'kv_cache', 'kv_mask'];
  const TIER_LABEL = { intra: 'Intra', adjacent: 'Adjacent', distant: 'Distant' };
  const POLICY_LABEL = { independent: 'Indep', kv_cache: 'KV', kv_mask: 'Mask' };
  const COLORS = {
    independent: { A: '#4dabf7', B: '#fa5252' },
    kv_cache: { A: '#228be6', B: '#e03131' },
    kv_mask: { A: '#0ca678', B: '#f08c00' },
  };

  const SVG_W = 1080;
  const SVG_H = 280;
  const PAD = { l: 44, r: 16, t: 28, b: 72 };
  const BAR_W = 16;
  const INNER_GAP = 8;
  const POLICY_GAP = 22;
  const Y_MAX = 100;

  let events = [];

  function apiBase() {
    return global.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';
  }

  function normalizePolicy(policy) {
    if (policy === 'kv_cache' || policy === 'kv_mask') return policy;
    return 'independent';
  }

  function policyAccuracy(eventsList, tier, policy, smellKey) {
    const rows = eventsList.filter(function (r) {
      return (
        r.tier === tier &&
        normalizePolicy(r.policy) === policy &&
        r.smell_key === smellKey
      );
    });
    if (!rows.length) return { n: 0, pct: null };
    const correct = rows.filter(function (r) {
      return r.is_correct;
    }).length;
    return { n: rows.length, pct: (correct / rows.length) * 100 };
  }

  function formatPct(v) {
    if (v == null || !isFinite(v)) return '—';
    return Math.round(v) + '%';
  }

  function ns(tag) {
    return document.createElementNS('http://www.w3.org/2000/svg', tag);
  }

  function render() {
    const host = document.getElementById('tierAccuracyChart');
    if (!host) return;

    const plotW = SVG_W - PAD.l - PAD.r;
    const plotH = SVG_H - PAD.t - PAD.b;
    const groupW = plotW / TIERS.length;
    const pairSpan = BAR_W * 2 + INNER_GAP;

    host.innerHTML = '';
    const svg = ns('svg');
    svg.setAttribute('class', 'tier-chart-svg');
    svg.setAttribute('viewBox', '0 0 ' + SVG_W + ' ' + SVG_H);
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', '3-AFC accuracy by tier and emission policy');

    const plotBg = ns('rect');
    plotBg.setAttribute('x', String(PAD.l));
    plotBg.setAttribute('y', String(PAD.t));
    plotBg.setAttribute('width', String(plotW));
    plotBg.setAttribute('height', String(plotH));
    plotBg.setAttribute('fill', '#1a1d23');
    plotBg.setAttribute('rx', '4');
    svg.appendChild(plotBg);

    const yTicks = 4;
    for (let i = 0; i <= yTicks; i += 1) {
      const frac = i / yTicks;
      const yVal = Y_MAX * (1 - frac);
      const y = PAD.t + plotH * frac;
      const line = ns('line');
      line.setAttribute('x1', String(PAD.l));
      line.setAttribute('x2', String(PAD.l + plotW));
      line.setAttribute('y1', String(y));
      line.setAttribute('y2', String(y));
      line.setAttribute('stroke', '#3c4043');
      svg.appendChild(line);
      const label = ns('text');
      label.setAttribute('x', String(PAD.l - 6));
      label.setAttribute('y', String(y + 4));
      label.setAttribute('text-anchor', 'end');
      label.setAttribute('class', 'chart-axis');
      label.textContent = yVal.toFixed(0) + '%';
      svg.appendChild(label);
    }

    const yBase = PAD.t + plotH;

    function barHeight(pct) {
      if (pct == null || !isFinite(pct) || pct <= 0) return 0;
      return (pct / Y_MAX) * plotH;
    }

    function drawBar(cx, st, fill) {
      if (st.pct == null || !isFinite(st.pct)) return;
      const h = barHeight(st.pct);
      const x = cx - BAR_W / 2;
      const y = yBase - h;
      const rect = ns('rect');
      rect.setAttribute('x', String(x));
      rect.setAttribute('y', String(y));
      rect.setAttribute('width', String(BAR_W));
      rect.setAttribute('height', String(Math.max(h, 2)));
      rect.setAttribute('fill', fill);
      rect.setAttribute('rx', '3');
      svg.appendChild(rect);
      const txt = ns('text');
      txt.setAttribute('x', String(cx));
      txt.setAttribute('y', String(Math.max(PAD.t + 10, y - 6)));
      txt.setAttribute('text-anchor', 'middle');
      txt.setAttribute('class', 'chart-bar-num');
      txt.textContent = formatPct(st.pct);
      svg.appendChild(txt);
      if (st.n > 0) {
        const nTxt = ns('text');
        nTxt.setAttribute('x', String(cx));
        nTxt.setAttribute('y', String(y - 18));
        nTxt.setAttribute('text-anchor', 'middle');
        nTxt.setAttribute('class', 'chart-bar-tag');
        nTxt.textContent = 'n=' + st.n;
        svg.appendChild(nTxt);
      }
    }

    function policyCenters(groupCx) {
      const total = POLICIES.length * pairSpan + (POLICIES.length - 1) * POLICY_GAP;
      const first = groupCx - total / 2 + pairSpan / 2;
      return POLICIES.map(function (_, i) {
        return first + i * (pairSpan + POLICY_GAP);
      });
    }

    function drawPolicyPair(pairCx, policy, tier) {
      const xA = pairCx - (BAR_W + INNER_GAP) / 2;
      const xB = pairCx + (BAR_W + INNER_GAP) / 2;
      drawBar(xA, policyAccuracy(events, tier, policy, 'A'), COLORS[policy].A);
      drawBar(xB, policyAccuracy(events, tier, policy, 'B'), COLORS[policy].B);

      ['A', 'B'].forEach(function (key, i) {
        const cx = i === 0 ? xA : xB;
        const tag = ns('text');
        tag.setAttribute('x', String(cx));
        tag.setAttribute('y', String(yBase + 14));
        tag.setAttribute('text-anchor', 'middle');
        tag.setAttribute('class', 'chart-bar-tag');
        tag.textContent = key;
        svg.appendChild(tag);
      });

      const polLab = ns('text');
      polLab.setAttribute('x', String(pairCx));
      polLab.setAttribute('y', String(yBase + 28));
      polLab.setAttribute('text-anchor', 'middle');
      polLab.setAttribute('class', 'chart-policy-label');
      polLab.textContent = POLICY_LABEL[policy] || policy;
      svg.appendChild(polLab);
    }

    TIERS.forEach(function (tier, gi) {
      const groupCx = PAD.l + groupW * (gi + 0.5);
      const centers = policyCenters(groupCx);

      if (gi > 0) {
        const sepX = PAD.l + groupW * gi;
        const sep = ns('line');
        sep.setAttribute('x1', String(sepX));
        sep.setAttribute('x2', String(sepX));
        sep.setAttribute('y1', String(PAD.t));
        sep.setAttribute('y2', String(yBase));
        sep.setAttribute('stroke', '#3c4043');
        svg.appendChild(sep);
      }

      POLICIES.forEach(function (policy, pi) {
        drawPolicyPair(centers[pi], policy, tier);
      });

      const tierName = ns('text');
      tierName.setAttribute('x', String(groupCx));
      tierName.setAttribute('y', String(SVG_H - 22));
      tierName.setAttribute('text-anchor', 'middle');
      tierName.setAttribute('class', 'chart-tier-name');
      tierName.textContent = TIER_LABEL[tier];
      svg.appendChild(tierName);

      const totalAfc = events.filter(function (r) {
        return r.tier === tier;
      }).length;
      const tierMeta = ns('text');
      tierMeta.setAttribute('x', String(groupCx));
      tierMeta.setAttribute('y', String(SVG_H - 6));
      tierMeta.setAttribute('text-anchor', 'middle');
      tierMeta.setAttribute('class', 'chart-tier-meta');
      tierMeta.textContent = totalAfc ? 'afc n=' + totalAfc : 'no AFC yet';
      svg.appendChild(tierMeta);
    });

    host.appendChild(svg);
  }

  function refreshFromServer() {
    return fetch(apiBase() + '/pilot/afc_accuracy')
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(function (data) {
        events = data.events || [];
        render();
      })
      .catch(function () {
        render();
      });
  }

  function clearServer() {
    return fetch(apiBase() + '/pilot/afc_accuracy', { method: 'DELETE' }).catch(function () {});
  }

  function init() {
    refreshFromServer();
    setInterval(refreshFromServer, 2500);
  }

  global.PilotTierAccuracy = {
    refresh: refreshFromServer,
    render: render,
    clearServer: clearServer,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})(window);