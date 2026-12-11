/**
 * Recognition times by tier and emission policy (independent vs KV-cache).
 */
(function (global) {
  const STORAGE_KEY = 'aromagen_kv_pilot_tier_times_v2';
  const LEGACY_KEY = 'aromagen_kv_pilot_tier_times_v1';
  const TIERS = ['intra', 'adjacent', 'distant'];
  const POLICIES = ['independent', 'kv_cache', 'kv_mask'];
  const TIER_LABEL = { intra: 'Intra', adjacent: 'Adjacent', distant: 'Distant' };
  const POLICY_LABEL = { independent: 'Indep', kv_cache: 'KV', kv_mask: 'Mask' };
  const COLORS = {
    independent: { A: '#4dabf7', B: '#fa5252' },
    kv_cache: { A: '#228be6', B: '#e03131' },
    kv_mask: { A: '#0ca678', B: '#f08c00' },
  };
  const SANDBOX_PARTICIPANTS = new Set(['test', 'test02', 'test4', 'test5', 'int01']);

  function normalizeParticipantId(pid) {
    return String(pid || '')
      .trim()
      .toLowerCase()
      .replace(/_/g, '');
  }

  function isSandboxRow(row) {
    return SANDBOX_PARTICIPANTS.has(normalizeParticipantId(row.participant_id));
  }

  function stripSandboxFromStore(store) {
    TIERS.forEach(function (tier) {
      POLICIES.forEach(function (pol) {
        const bucket = store[tier] && store[tier][pol];
        if (!bucket) return;
        store[tier][pol] = bucket.filter(function (r) {
          return !isSandboxRow(r);
        });
      });
    });
    return store;
  }

  const SVG_W = 1080;
  const SVG_H = 280;
  const PAD = { l: 44, r: 16, t: 28, b: 72 };
  const BAR_W = 16;
  const INNER_GAP = 8;
  const POLICY_GAP = 22;

  let currentPartial = null;

  function emptyPolicyBuckets() {
    return { independent: [], kv_cache: [], kv_mask: [] };
  }

  function emptyStore() {
    const out = {};
    TIERS.forEach(function (t) {
      out[t] = emptyPolicyBuckets();
    });
    return out;
  }

  function migrateLegacy() {
    try {
      const raw = localStorage.getItem(LEGACY_KEY);
      if (!raw) return;
      const parsed = JSON.parse(raw);
      const out = emptyStore();
      TIERS.forEach(function (t) {
        if (Array.isArray(parsed[t])) {
          parsed[t].forEach(function (r) {
            out[t].independent.push(Object.assign({}, r, { policy: 'independent' }));
          });
        }
      });
      localStorage.setItem(STORAGE_KEY, JSON.stringify(out));
      localStorage.removeItem(LEGACY_KEY);
    } catch (e) {}
  }

  function loadStore() {
    migrateLegacy();
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return emptyStore();
      const parsed = JSON.parse(raw);
      const out = emptyStore();
      TIERS.forEach(function (t) {
        POLICIES.forEach(function (p) {
          if (Array.isArray(parsed[t] && parsed[t][p])) out[t][p] = parsed[t][p];
        });
      });
      return stripSandboxFromStore(out);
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
    return values.reduce(function (a, x) {
      return a + x;
    }, 0) / values.length;
  }

  function policyStats(store, tier, policy) {
    const rows = (store[tier] && store[tier][policy]) || [];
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

  function apiBase() {
    return global.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';
  }

  function rowKey(row) {
    return [row.tier, row.policy, row.preset || '', row.tA_s, row.tB_s, row.ts].join('|');
  }

  function normalizePolicy(policy) {
    if (policy === 'kv_cache' || policy === 'kv_mask') return policy;
    return 'independent';
  }

  function pushRow(store, row) {
    if (isSandboxRow(row)) return false;
    const tier = row.tier;
    const pol = normalizePolicy(row.policy);
    if (!TIERS.includes(tier)) return false;
    if (!store[tier]) store[tier] = emptyPolicyBuckets();
    const bucket = store[tier][pol];
    const key = rowKey(row);
    const exists = bucket.some(function (r) {
      return rowKey(r) === key;
    });
    if (exists) return false;
    bucket.push(row);
    return true;
  }

  function postTrial(row) {
    fetch(apiBase() + '/pilot/recognition_times', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(row),
    }).catch(function () {});
  }

  function flattenStore(store) {
    const rows = [];
    TIERS.forEach(function (tier) {
      POLICIES.forEach(function (pol) {
        ((store[tier] && store[tier][pol]) || []).forEach(function (r) {
          rows.push(r);
        });
      });
    });
    return rows;
  }

  function recordTrial(tier, presetKey, tA_s, tB_s, policy, meta) {
    const pol = normalizePolicy(policy);
    if (!TIERS.includes(tier)) return;
    if (tA_s == null || tB_s == null || !isFinite(tA_s) || !isFinite(tB_s)) return;
    const row = {
      tier: tier,
      preset: presetKey || '',
      tA_s: Math.round(tA_s * 10) / 10,
      tB_s: Math.round(tB_s * 10) / 10,
      policy: pol,
      ts: Date.now(),
    };
    if (meta && typeof meta === 'object') {
      Object.keys(meta).forEach(function (k) {
        if (meta[k] != null && meta[k] !== '') row[k] = meta[k];
      });
    }
    const store = loadStore();
    pushRow(store, row);
    saveStore(store);
    postTrial(row);
    currentPartial = null;
    render();
    if (window.PilotStudyRunner && typeof window.PilotStudyRunner.onTrialRecorded === 'function') {
      try {
        window.PilotStudyRunner.onTrialRecorded();
      } catch (err) {
        console.error('[pilot-study] onTrialRecorded failed', err);
      }
    }
  }

  function setCurrentPartial(tier, policy, tA_s, tB_s) {
    currentPartial = { tier: tier, policy: policy, tA_s: tA_s, tB_s: tB_s };
    render();
  }

  function clearAll() {
    saveStore(emptyStore());
    currentPartial = null;
    fetch(apiBase() + '/pilot/recognition_times', { method: 'DELETE' }).catch(function () {});
    render();
  }

  function hydrateFromDisk() {
    return fetch(apiBase() + '/pilot/recognition_times')
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(function (data) {
        const store = loadStore();
        const before = {};
        flattenStore(store).forEach(function (r) {
          before[rowKey(r)] = true;
        });
        (data.trials || []).forEach(function (row) {
          pushRow(store, row);
        });
        stripSandboxFromStore(store);
        saveStore(store);
        flattenStore(store).forEach(function (r) {
          if (!before[rowKey(r)]) return;
          const onServer = (data.trials || []).some(function (s) {
            return rowKey(s) === rowKey(r);
          });
          if (!onServer) postTrial(r);
        });
        render();
      })
      .catch(function () {
        render();
      });
  }

  function formatSec(v) {
    if (v == null || !isFinite(v)) return '—';
    return v.toFixed(1);
  }

  function scaleMax(store) {
    let m = 10;
    TIERS.forEach(function (t) {
      POLICIES.forEach(function (p) {
        (store[t][p] || []).forEach(function (r) {
          m = Math.max(m, r.tA_s, r.tB_s);
        });
        const st = policyStats(store, t, p);
        if (st.meanA != null) m = Math.max(m, st.meanA);
        if (st.meanB != null) m = Math.max(m, st.meanB);
      });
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
    const pairSpan = BAR_W * 2 + INNER_GAP;

    host.innerHTML = '';
    const svg = ns('svg');
    svg.setAttribute('class', 'tier-chart-svg');
    svg.setAttribute('viewBox', '0 0 ' + SVG_W + ' ' + SVG_H);
    svg.setAttribute('role', 'img');
    svg.setAttribute('aria-label', 'Recognition time: Independent vs KV-cache by tier');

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
      const yVal = yMax * (1 - frac);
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
      label.textContent = yVal.toFixed(0) + 's';
      svg.appendChild(label);
    }

    const yBase = PAD.t + plotH;

    function barHeight(seconds) {
      if (seconds == null || !isFinite(seconds) || seconds <= 0) return 0;
      return (seconds / yMax) * plotH;
    }

    function drawBar(cx, value, fill) {
      if (value == null || !isFinite(value)) return;
      const h = barHeight(value);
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
      txt.textContent = formatSec(value);
      svg.appendChild(txt);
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
      const st = policyStats(store, tier, policy);
      drawBar(xA, st.meanA, COLORS[policy].A);
      drawBar(xB, st.meanB, COLORS[policy].B);

      const aTag = ns('text');
      aTag.setAttribute('x', String(xA));
      aTag.setAttribute('y', String(yBase + 14));
      aTag.setAttribute('text-anchor', 'middle');
      aTag.setAttribute('class', 'chart-bar-tag');
      aTag.textContent = 'A';
      svg.appendChild(aTag);

      const bTag = ns('text');
      bTag.setAttribute('x', String(xB));
      bTag.setAttribute('y', String(yBase + 14));
      bTag.setAttribute('text-anchor', 'middle');
      bTag.setAttribute('class', 'chart-bar-tag');
      bTag.textContent = 'B';
      svg.appendChild(bTag);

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
        sep.setAttribute('stroke-width', '1');
        svg.appendChild(sep);
      }

      POLICIES.forEach(function (policy, pi) {
        drawPolicyPair(centers[pi], policy, tier);
      });

      const live =
        currentPartial && currentPartial.tier === tier ? currentPartial : null;
      if (live) {
        const pi = Math.max(0, POLICIES.indexOf(normalizePolicy(live.policy)));
        const pairCx = centers[pi];
        const xA = pairCx - (BAR_W + INNER_GAP) / 2;
        const xB = pairCx + (BAR_W + INNER_GAP) / 2;
        if (live.tA_s != null) drawBar(xA, live.tA_s, 'rgba(255,255,255,0.25)');
        if (live.tB_s != null) drawBar(xB, live.tB_s, 'rgba(255,255,255,0.25)');
      }

      const nIndep = policyStats(store, tier, 'independent').n;
      const nKv = policyStats(store, tier, 'kv_cache').n;
      const nMask = policyStats(store, tier, 'kv_mask').n;

      const tierName = ns('text');
      tierName.setAttribute('x', String(groupCx));
      tierName.setAttribute('y', String(SVG_H - 22));
      tierName.setAttribute('text-anchor', 'middle');
      tierName.setAttribute('class', 'chart-tier-name');
      tierName.textContent = TIER_LABEL[tier];
      svg.appendChild(tierName);

      const tierMeta = ns('text');
      tierMeta.setAttribute('x', String(groupCx));
      tierMeta.setAttribute('y', String(SVG_H - 6));
      tierMeta.setAttribute('text-anchor', 'middle');
      tierMeta.setAttribute('class', 'chart-tier-meta');
      tierMeta.textContent = 'indep n=' + nIndep + ' · KV n=' + nKv + ' · mask n=' + nMask;
      svg.appendChild(tierMeta);
    });

    host.appendChild(svg);
  }

  function init() {
    const resetBtn = document.getElementById('tierCompareReset');
    if (resetBtn) {
      resetBtn.addEventListener('click', function () {
        if (window.confirm('Clear recognition times and 3-AFC accuracy logs (browser + aromagen/data)?')) {
          clearAll();
          if (global.PilotTierAccuracy && global.PilotTierAccuracy.clearServer) {
            global.PilotTierAccuracy.clearServer().then(function () {
              if (global.PilotTierAccuracy.refresh) global.PilotTierAccuracy.refresh();
            });
          }
        }
      });
    }
    hydrateFromDisk();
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