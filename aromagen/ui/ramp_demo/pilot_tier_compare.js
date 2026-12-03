/**
 * Grouped bar chart: 3 tiers × (A blue, B red) mean recognition times; live overlay while a trial runs.
 */
(function (global) {
  const STORAGE_KEY = 'aromagen_kv_pilot_tier_times_v1';
  const TIERS = ['intra', 'adjacent', 'distant'];
  const TIER_LABEL = { intra: 'Intra', adjacent: 'Adjacent', distant: 'Distant' };
  const COLOR_A = '#4dabf7';
  const COLOR_B = '#fa5252';
  const COLOR_A_LIVE = 'rgba(77, 171, 247, 0.45)';
  const COLOR_B_LIVE = 'rgba(250, 82, 82, 0.45)';

  const SVG_W = 560;
  const SVG_H = 220;
  const PAD = { l: 40, r: 16, t: 28, b: 44 };

  let currentPartial = null;

  function emptyStore() {
    const out = {};
    TIERS.forEach(function (t) {
      out[t] = [];
    });
    return out;
  }

  function loadStore() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return emptyStore();
      const parsed = JSON.parse(raw);
      const out = emptyStore();
      TIERS.forEach(function (t) {
        if (Array.isArray(parsed[t])) out[t] = parsed[t];
      });
      return out;
    } catch (e) {
      return emptyStore();
    }
  }

  function saveStore(store) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
    } catch (e) {}
  }

  function mean(values) {
    if (!values.length) return null;
    return (
      values.reduce(function (a, x) {
        return a + x;
      }, 0) / values.length
    );
  }

  function tierStats(store, tier) {
    const rows = store[tier] || [];
    return {
      n: rows.length,
      meanA: mean(
        rows.map(function (r) {
          return r.tA_s;
        })
      ),
      meanB: mean(
        rows.map(function (r) {
          return r.tB_s;
        })
      ),
    };
  }

  function recordTrial(tier, presetKey, tA_s, tB_s) {
    if (!TIERS.includes(tier)) return;
    if (tA_s == null || tB_s == null || !isFinite(tA_s) || !isFinite(tB_s)) return;
    const store = loadStore();
    store[tier].push({
      preset: presetKey || '',
      tA_s: Math.round(tA_s * 10) / 10,
      tB_s: Math.round(tB_s * 10) / 10,
      ts: Date.now(),
    });
    saveStore(store);
    currentPartial = null;
    render();
  }

  function setCurrentPartial(tier, tA_s, tB_s) {
    currentPartial = { tier: tier, tA_s: tA_s, tB_s: tB_s };
    render();
  }

  function clearAll() {
    saveStore(emptyStore());
    currentPartial = null;
    render();
  }

  function formatSec(v) {
    if (v == null || !isFinite(v)) return '—';
    return v.toFixed(1);
  }

  function scaleMax(store) {
    let m = 10;
    TIERS.forEach(function (t) {
      (store[t] || []).forEach(function (r) {
        m = Math.max(m, r.tA_s, r.tB_s);
      });
      const st = tierStats(store, t);
      if (st.meanA != null) m = Math.max(m, st.meanA);
      if (st.meanB != null) m = Math.max(m, st.meanB);
    });
    if (currentPartial) {
      if (currentPartial.tA_s != null) m = Math.max(m, currentPartial.tA_s);
      if (currentPartial.tB_s != null) m = Math.max(m, currentPartial.tB_s);
    }
    return Math.ceil(m * 1.15);
  }

  function ns(tag) {
    return document.createElementNS('http://www.w3.org/2000/svg', tag);
  }

  function render() {
    const host = document.getElementById('tierChart');
    if (!host) return;

    const store = loadStore();
    const yMax = scaleMax(store);
    const plotW = SVG_W - PAD.l - PAD.r;
    const plotH = SVG_H - PAD.t - PAD.b;
    const groupW = plotW / TIERS.length;
    const barW = 26;
    const pairGap = 8;

    host.innerHTML = '';
    const svg = ns('svg');
    svg.setAttribute('class', 'tier-chart-svg');
    svg.setAttribute('viewBox', '0 0 ' + SVG_W + ' ' + SVG_H);
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Mean recognition time: blue A, red B, per tier');

    const defs = ns('defs');
    const grid = ns('pattern');
    grid.setAttribute('id', 'chartGrid');
    grid.setAttribute('width', '8');
    grid.setAttribute('height', '8');
    grid.setAttribute('patternUnits', 'userSpaceOnUse');
    const gridPath = ns('path');
    gridPath.setAttribute('d', 'M 8 0 L 0 0 0 8');
    gridPath.setAttribute('fill', 'none');
    gridPath.setAttribute('stroke', '#2b2f36');
    gridPath.setAttribute('stroke-width', '0.5');
    grid.appendChild(gridPath);
    defs.appendChild(grid);
    svg.appendChild(defs);

    const plotBg = ns('rect');
    plotBg.setAttribute('x', String(PAD.l));
    plotBg.setAttribute('y', String(PAD.t));
    plotBg.setAttribute('width', String(plotW));
    plotBg.setAttribute('height', String(plotH));
    plotBg.setAttribute('fill', 'url(#chartGrid)');
    plotBg.setAttribute('rx', '4');
    svg.appendChild(plotBg);

    const yTicks = 4;
    for (let i = 0; i <= yTicks; i += 1) {
      const frac = i / yTicks;
      const yVal = yMax * (1 - frac);
      const y = PAD.t + plotH * frac;
      const line = ns('line');
      line.setAttribute('x1', String(PAD.l));
      line.setAttribute('x2', String(PAD.l + plotW));
      line.setAttribute('y1', String(y));
      line.setAttribute('y2', String(y));
      line.setAttribute('stroke', '#3c4043');
      line.setAttribute('stroke-width', '1');
      svg.appendChild(line);
      const label = ns('text');
      label.setAttribute('x', String(PAD.l - 6));
      label.setAttribute('y', String(y + 4));
      label.setAttribute('text-anchor', 'end');
      label.setAttribute('class', 'chart-axis');
      label.textContent = yVal.toFixed(0) + 's';
      svg.appendChild(label);
    }

    function barHeight(seconds) {
      if (seconds == null || !isFinite(seconds) || seconds <= 0) return 0;
      return (seconds / yMax) * plotH;
    }

    function drawBarRect(cx, value, color, width) {
      const w = width || barW;
      const h = barHeight(value);
      const x = cx - w / 2;
      const y = yBase - h;
      const rect = ns('rect');
      rect.setAttribute('x', String(x));
      rect.setAttribute('y', String(y));
      rect.setAttribute('width', String(w));
      rect.setAttribute('height', String(Math.max(h, 2)));
      rect.setAttribute('fill', color);
      rect.setAttribute('rx', '3');
      svg.appendChild(rect);
      return { cx: cx, y: y, h: h };
    }

    function drawBar(cx, value, color, label) {
      const placed = drawBarRect(cx, value, color, barW);
      const txt = ns('text');
      txt.setAttribute('x', String(cx));
      txt.setAttribute('y', String(placed.y - 6));
      txt.setAttribute('text-anchor', 'middle');
      txt.setAttribute('class', 'chart-bar-num');
      txt.textContent = formatSec(value);
      svg.appendChild(txt);

      const tag = ns('text');
      tag.setAttribute('x', String(cx));
      tag.setAttribute('y', String(yBase + 14));
      tag.setAttribute('text-anchor', 'middle');
      tag.setAttribute('class', 'chart-bar-tag');
      tag.textContent = label;
      svg.appendChild(tag);
    }

    const yBase = PAD.t + plotH;

    TIERS.forEach(function (tier, gi) {
      const st = tierStats(store, tier);
      const groupCx = PAD.l + groupW * (gi + 0.5);
      const xA = groupCx - barW / 2 - pairGap / 2;
      const xB = groupCx + barW / 2 + pairGap / 2;

      const live = currentPartial && currentPartial.tier === tier ? currentPartial : null;

      if (st.n > 0) {
        drawBar(xA, st.meanA, COLOR_A, 'A');
        drawBar(xB, st.meanB, COLOR_B, 'B');
        if (live) {
          if (live.tA_s != null) drawBarRect(xA, live.tA_s, COLOR_A_LIVE, barW - 6);
          if (live.tB_s != null) drawBarRect(xB, live.tB_s, COLOR_B_LIVE, barW - 6);
        }
      } else if (live) {
        if (live.tA_s != null) drawBar(xA, live.tA_s, COLOR_A, 'A');
        else drawBar(xA, null, COLOR_A, 'A');
        if (live.tB_s != null) drawBar(xB, live.tB_s, COLOR_B, 'B');
        else drawBar(xB, null, COLOR_B, 'B');
      } else {
        drawBar(xA, null, COLOR_A, 'A');
        drawBar(xB, null, COLOR_B, 'B');
      }

      const tierLabel = ns('text');
      tierLabel.setAttribute('x', String(groupCx));
      tierLabel.setAttribute('y', String(SVG_H - 8));
      tierLabel.setAttribute('text-anchor', 'middle');
      tierLabel.setAttribute('class', 'chart-tier-label');
      tierLabel.textContent = TIER_LABEL[tier] + ' (n=' + st.n + ')';
      svg.appendChild(tierLabel);
    });

    host.appendChild(svg);
  }

  function init() {
    const resetBtn = document.getElementById('tierCompareReset');
    if (resetBtn) {
      resetBtn.addEventListener('click', function () {
        if (window.confirm('Clear all tier comparison times saved in this browser?')) clearAll();
      });
    }
    render();
  }

  global.PilotTierCompare = {
    recordTrial: recordTrial,
    setCurrentPartial: setCurrentPartial,
    render: render,
    init: init,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})(window);