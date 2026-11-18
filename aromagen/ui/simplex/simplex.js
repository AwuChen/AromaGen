const API_BASE = window.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';

const TRIANGLE = {
  A: { x: 0.5, y: Math.sqrt(3) / 2 },
  B: { x: 0, y: 0 },
  C: { x: 1, y: 0 },
};

const CORNER_SNAP_RADIUS = 0.06;

let anchors = [];
let centerSmell = null;
let scentsData = {};
let currentBlend = null;
let dragActive = false;
let triangleReady = false;

const els = {
  targetInput: document.getElementById('targetInput'),
  statusLine: document.getElementById('statusLine'),
  anchorsGrid: document.getElementById('anchorsGrid'),
  stage: document.getElementById('stage'),
  stageHint: document.getElementById('stageHint'),
  simplexSvg: document.getElementById('simplexSvg'),
  blendDot: document.getElementById('blendDot'),
  wA: document.getElementById('wA'),
  wB: document.getElementById('wB'),
  wC: document.getElementById('wC'),
  cornerLabelsTop: document.getElementById('cornerLabelsTop'),
  cornerLabelsBottom: document.getElementById('cornerLabelsBottom'),
  capTitleA: document.getElementById('capTitleA'),
  capTitleB: document.getElementById('capTitleB'),
  capTitleC: document.getElementById('capTitleC'),
  nameA: document.getElementById('nameA'),
  nameB: document.getElementById('nameB'),
  nameC: document.getElementById('nameC'),
  recipeOut: document.getElementById('recipeOut'),
  centerRecipe: document.getElementById('centerRecipe'),
  mixPlayBtn: document.getElementById('mixPlayBtn'),
  anchorsPanel: document.getElementById('anchorsPanel'),
  anchorCards: document.getElementById('anchorCards'),
  centerAnchorTitle: document.getElementById('centerAnchorTitle'),
  centerAnchorRecipe: document.getElementById('centerAnchorRecipe'),
  smellCenterBtn: document.getElementById('smellCenterBtn'),
};

function setStatus(text, isError) {
  if (!els.statusLine) return;
  els.statusLine.textContent = text || '';
  els.statusLine.classList.toggle('error', !!isError);
}

function setStageLocked(locked) {
  triangleReady = !locked;
  if (els.stage) els.stage.classList.toggle('is-locked', locked);
  if (els.mixPlayBtn) els.mixPlayBtn.disabled = locked;
  if (els.stageHint) {
    els.stageHint.textContent = locked
      ? 'Prepare a target to unlock the triangle'
      : 'Click or drag to place your memory';
  }
}

function explainFetchError(err, context) {
  const msg = String((err && err.message) || err || 'Failed to fetch');
  if (msg.toLowerCase().includes('failed to fetch') || err instanceof TypeError) {
    if (window.location.protocol === 'file:') {
      return 'Open http://127.0.0.1:8081 after running ./scripts/start_simplex_ui.sh';
    }
    return (context ? context + ': ' : '') + 'Cannot reach ' + API_BASE + '. Run ./restart_ai_backend.sh';
  }
  return (context ? context + ': ' : '') + msg;
}

async function checkApiHealth() {
  const res = await fetch(API_BASE + '/health', { method: 'GET' });
  if (!res.ok) throw new Error('AI backend health check failed');
  return res.json();
}

function summarizeRecipe(sequence) {
  if (!sequence || !sequence.length) return '—';
  const total = sequence.reduce(function (sum, item) {
    return sum + (typeof item.ratio === 'number' ? item.ratio : 0);
  }, 0);
  return sequence.map(function (item) {
    const pct = total > 0 ? Math.round((item.ratio / total) * 100) + '%' : '';
    return (item.scent_name || '') + (pct ? ' ' + pct : '');
  }).join('\n');
}

function summarizeRecipeInline(sequence, maxItems) {
  if (!sequence || !sequence.length) return '';
  const total = sequence.reduce(function (sum, item) {
    return sum + (typeof item.ratio === 'number' ? item.ratio : 0);
  }, 0);
  const limit = typeof maxItems === 'number' ? maxItems : 4;
  const parts = sequence.slice(0, limit).map(function (item) {
    const pct = total > 0 ? Math.round((item.ratio / total) * 100) + '%' : '';
    return (item.scent_name || '') + (pct ? ' ' + pct : '');
  });
  if (sequence.length > limit) parts.push('…');
  return parts.join(' · ');
}

function anchorDirectionTitle(anchor) {
  if (!anchor) return '';
  const hint = (anchor.direction_hint || '').trim();
  if (hint) return hint;
  const lab = (anchor.label || '').trim();
  const m = lab.match(/^Token\s+[ABC]\s*·\s*(.+)$/i);
  if (m && m[1]) return m[1].trim();
  if (lab && !/^Token\s+[ABC]$/i.test(lab)) return lab;
  return 'Corner ' + (anchor.token || '');
}

function barycentricFromPoint(px, py) {
  const a = TRIANGLE.A;
  const b = TRIANGLE.B;
  const c = TRIANGLE.C;
  const v0x = c.x - a.x;
  const v0y = c.y - a.y;
  const v1x = b.x - a.x;
  const v1y = b.y - a.y;
  const v2x = px - a.x;
  const v2y = py - a.y;
  const dot00 = v0x * v0x + v0y * v0y;
  const dot01 = v0x * v1x + v0y * v1y;
  const dot11 = v1x * v1x + v1y * v1y;
  const dot20 = v2x * v0x + v2y * v0y;
  const dot21 = v2x * v1x + v2y * v1y;
  const denom = dot00 * dot11 - dot01 * dot01;
  if (Math.abs(denom) < 1e-12) return [1 / 3, 1 / 3, 1 / 3];
  const coeffC = (dot11 * dot20 - dot01 * dot21) / denom;
  const coeffB = (dot00 * dot21 - dot01 * dot20) / denom;
  let wA = Math.max(1 - coeffC - coeffB, 0);
  let wB = Math.max(coeffB, 0);
  let wC = Math.max(coeffC, 0);
  const s = wA + wB + wC || 1;
  return [wA / s, wB / s, wC / s];
}

function pointFromBarycentric(weights) {
  const w = weights;
  const s = w[0] + w[1] + w[2] || 1;
  return {
    x: (w[0] / s) * TRIANGLE.A.x + (w[1] / s) * TRIANGLE.B.x + (w[2] / s) * TRIANGLE.C.x,
    y: (w[0] / s) * TRIANGLE.A.y + (w[1] / s) * TRIANGLE.B.y + (w[2] / s) * TRIANGLE.C.y,
  };
}

function updateWeightsDisplay(weights) {
  const fmt = function (v) {
    return typeof v === 'number' && !isNaN(v) ? v.toFixed(2) : '—';
  };
  if (els.wA) els.wA.textContent = fmt(weights && weights[0]);
  if (els.wB) els.wB.textContent = fmt(weights && weights[1]);
  if (els.wC) els.wC.textContent = fmt(weights && weights[2]);
}

function setDotPosition(px, py) {
  const weights = barycentricFromPoint(px, py);
  const constrained = pointFromBarycentric(weights);
  if (els.blendDot) {
    els.blendDot.setAttribute('cx', constrained.x);
    els.blendDot.setAttribute('cy', constrained.y);
  }
  updateWeightsDisplay(weights);
  return weights;
}

function syncTriangleSvgGeometry() {
  const poly = document.getElementById('simplexFill');
  if (!poly) return;
  poly.setAttribute(
    'points',
    [TRIANGLE.A, TRIANGLE.B, TRIANGLE.C].map(function (v) { return v.x + ',' + v.y; }).join(' ')
  );
}

function snapToCorner(px, py) {
  const corners = [TRIANGLE.A, TRIANGLE.B, TRIANGLE.C];
  let best = null;
  let bestDist = CORNER_SNAP_RADIUS;
  corners.forEach(function (v) {
    const dx = px - v.x;
    const dy = py - v.y;
    const d = Math.sqrt(dx * dx + dy * dy);
    if (d < bestDist) {
      bestDist = d;
      best = v;
    }
  });
  return best ? { x: best.x, y: best.y } : { x: px, y: py };
}

function svgPointFromEvent(evt) {
  const svg = els.simplexSvg;
  const pt = svg.createSVGPoint();
  pt.x = evt.clientX;
  pt.y = evt.clientY;
  const ctm = svg.getScreenCTM();
  if (!ctm) return { x: 0.5, y: 0.288 };
  return pt.matrixTransform(ctm.inverse());
}

function renderTriangleLabels() {
  const titles = [els.capTitleA, els.capTitleB, els.capTitleC];
  titles.forEach(function (el, idx) {
    if (!el) return;
    const anchor = anchors[idx];
    el.textContent = anchor ? anchorDirectionTitle(anchor) : '';
  });
  const show = anchors.length === 3;
  if (els.cornerLabelsTop) els.cornerLabelsTop.hidden = !show;
  if (els.cornerLabelsBottom) {
    els.cornerLabelsBottom.hidden = !show;
    els.cornerLabelsBottom.setAttribute('aria-hidden', show ? 'false' : 'true');
  }
}

function renderWeightCornerNames() {
  const nameEls = [els.nameA, els.nameB, els.nameC];
  anchors.forEach(function (anchor, idx) {
    const el = nameEls[idx];
    if (!el) return;
    el.textContent = anchor.token || String.fromCharCode(65 + idx);
  });
}

function centerDisplayTitle() {
  const target = (els.targetInput && els.targetInput.value.trim()) || '';
  if (target) return target;
  const meta = centerSmell && centerSmell.metadata;
  if (meta && meta.matched_target) return String(meta.matched_target);
  return 'Center blend';
}

function renderAnchorsPanel() {
  if (!els.anchorsPanel) return;
  const ready = anchors.length === 3 && centerSmell;
  els.anchorsPanel.hidden = !ready;
  if (!ready) {
    if (els.anchorCards) els.anchorCards.innerHTML = '';
    return;
  }
  if (els.centerAnchorTitle) els.centerAnchorTitle.textContent = centerDisplayTitle();
  if (els.centerAnchorRecipe) {
    els.centerAnchorRecipe.textContent = summarizeRecipeInline(centerSmell.scent_sequence, 5);
  }
  if (!els.anchorCards) return;
  els.anchorCards.innerHTML = anchors.map(function (anchor, idx) {
    const token = anchor.token || String.fromCharCode(65 + idx);
    const title = anchorDirectionTitle(anchor);
    const recipe = summarizeRecipeInline(anchor.scent_sequence, 5);
    return (
      '<article class="anchor-card" data-idx="' + idx + '">' +
      '<div class="anchor-card-head">' +
      '<span class="anchor-token">' + escapeHtml(token) + '</span>' +
      '<h2 class="anchor-title">' + escapeHtml(title) + '</h2>' +
      '</div>' +
      '<p class="anchor-recipe">' + escapeHtml(recipe || '—') + '</p>' +
      '<button type="button" class="anchor-play" data-idx="' + idx + '">Smell ' + escapeHtml(token) + '</button>' +
      '</article>'
    );
  }).join('');
  els.anchorCards.querySelectorAll('.anchor-play').forEach(function (btn) {
    btn.addEventListener('click', function () {
      const idx = parseInt(btn.getAttribute('data-idx'), 10);
      if (!isNaN(idx)) playAnchor(idx);
    });
  });
}

function escapeHtml(s) {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}

function renderCompositionDetails() {
  if (els.centerRecipe) {
    els.centerRecipe.textContent =
      centerSmell && centerSmell.scent_sequence
        ? summarizeRecipe(centerSmell.scent_sequence)
        : '—';
  }
  if (!els.anchorsGrid) return;
  if (!anchors.length) {
    els.anchorsGrid.innerHTML = '';
    return;
  }
  els.anchorsGrid.innerHTML = anchors.map(function (anchor) {
    const title = anchorDirectionTitle(anchor);
    const token = anchor.token || '';
    return (
      '<div class="anchor-compact"><strong>' + escapeHtml(token + (title ? ' — ' + title : '')) + '</strong>' +
      '<pre>' + escapeHtml(summarizeRecipe(anchor.scent_sequence)) + '</pre></div>'
    );
  }).join('');
}

function renderSession() {
  renderTriangleLabels();
  renderWeightCornerNames();
  renderAnchorsPanel();
  renderCompositionDetails();
}

async function loadCartridgeCatalog() {
  const res = await fetch(API_BASE + '/cartridge/active');
  if (!res.ok) throw new Error('Could not load cartridge catalog');
  const data = await res.json();
  scentsData = data.scents || {};
}

async function playPulseSequence(pulseSequence, fallbackSequence) {
  const source = pulseSequence && pulseSequence.length ? pulseSequence : fallbackSequence;
  if (!source || !source.length) return;
  const bleSequence = [];
  for (const item of source) {
    const meta = scentsData[item.scent_name];
    if (!meta || !meta.location) continue;
    const locId = parseInt(meta.location, 10);
    if (locId < 1 || locId > 12) continue;
    bleSequence.push({ scent_id: locId, duration: item.scent_duration || 1 });
  }
  if (!bleSequence.length) throw new Error('No playable scents');
  const response = await fetch(API_BASE + '/device/play_sequence', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sequence: bleSequence }),
  });
  const result = await response.json().catch(function () {
    return { detail: 'HTTP ' + response.status };
  });
  if (!response.ok) throw new Error(result.detail || result.message || 'Playback failed');
  if (result.status !== 'success') throw new Error(result.message || 'Playback failed');
}

async function playAnchor(index) {
  const anchor = anchors[index];
  if (!anchor) return;
  try {
    setStatus('Playing corner ' + (anchor.token || '') + '…');
    await playPulseSequence(anchor.pulse_sequence, anchor.scent_sequence);
    setStatus('');
  } catch (err) {
    setStatus(explainFetchError(err, 'Playback'), true);
  }
}

async function smellCenter() {
  if (!centerSmell) return;
  try {
    setStatus('Playing center…');
    await playPulseSequence(centerSmell.pulse_sequence, centerSmell.scent_sequence);
    setStatus('');
  } catch (err) {
    setStatus(explainFetchError(err, 'Playback'), true);
  }
}

async function prepareTriangle() {
  const target = (els.targetInput && els.targetInput.value.trim()) || '';
  if (!target) {
    setStatus('Enter a target smell', true);
    return;
  }
  const btn = document.getElementById('prepareTriangleBtn');
  if (btn) btn.disabled = true;
  setStatus('Preparing…');
  try {
    const res = await fetch(API_BASE + '/simplex/prepare_triangle', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        target: target,
        corner_mode: 'llm',
        neutral_labels: false,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(function () { return {}; });
      throw new Error(err.detail || res.statusText);
    }
    const data = await res.json();
    centerSmell = data.center || null;
    anchors = data.anchors || [];
    renderSession();
    centerDot();
    setStageLocked(false);
    setStatus('');
  } catch (err) {
    setStatus(explainFetchError(err, 'Prepare'), true);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function mixFromCurrentPoint() {
  if (anchors.length !== 3) throw new Error('Prepare a target first');
  const px = parseFloat(els.blendDot.getAttribute('cx'));
  const py = parseFloat(els.blendDot.getAttribute('cy'));
  const res = await fetch(API_BASE + '/simplex/from_point', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      anchors: anchors,
      point_x: px,
      point_y: py,
      use_corpus_nearest: false,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(function () { return {}; });
    throw new Error(err.detail || res.statusText);
  }
  currentBlend = await res.json();
  if (els.recipeOut) els.recipeOut.textContent = summarizeRecipe(currentBlend.scent_sequence);
  updateWeightsDisplay(currentBlend.weights);
  return currentBlend;
}

async function mixAndPlay() {
  if (!triangleReady) return;
  try {
    setStatus('Playing…');
    const blend = await mixFromCurrentPoint();
    await playPulseSequence(blend.pulse_sequence, blend.scent_sequence);
    setStatus('');
  } catch (err) {
    setStatus(explainFetchError(err, 'Play'), true);
  }
}

function finishTriangleDrag(evt) {
  if (!dragActive) return;
  dragActive = false;
  if (els.simplexSvg && evt && evt.pointerId != null) {
    try {
      if (els.simplexSvg.hasPointerCapture(evt.pointerId)) {
        els.simplexSvg.releasePointerCapture(evt.pointerId);
      }
    } catch (e) { /* ignore */ }
  }
  if (!evt) return;
  const raw = svgPointFromEvent(evt);
  const snapped = snapToCorner(raw.x, raw.y);
  setDotPosition(snapped.x, snapped.y);
}

function bindTriangle() {
  if (!els.simplexSvg) return;
  const svg = els.simplexSvg;
  svg.addEventListener('pointerdown', function (evt) {
    if (!triangleReady || evt.button !== 0) return;
    dragActive = true;
    svg.setPointerCapture(evt.pointerId);
    const raw = svgPointFromEvent(evt);
    setDotPosition(raw.x, raw.y);
  });
  svg.addEventListener('pointermove', function (evt) {
    if (!dragActive) return;
    if ((evt.buttons & 1) === 0) {
      finishTriangleDrag(evt);
      return;
    }
    const raw = svgPointFromEvent(evt);
    setDotPosition(raw.x, raw.y);
  });
  svg.addEventListener('pointerup', finishTriangleDrag);
  svg.addEventListener('pointercancel', finishTriangleDrag);
  window.addEventListener('pointerup', finishTriangleDrag);
  window.addEventListener('pointercancel', finishTriangleDrag);
  setDotPosition(0.5, 0.288);
}

function centerDot() {
  setDotPosition(0.5, 0.288);
  if (els.recipeOut) els.recipeOut.textContent = '—';
  currentBlend = null;
}

document.getElementById('prepareTriangleBtn')?.addEventListener('click', prepareTriangle);
els.targetInput?.addEventListener('keydown', function (evt) {
  if (evt.key === 'Enter') prepareTriangle();
});
els.mixPlayBtn?.addEventListener('click', mixAndPlay);
els.smellCenterBtn?.addEventListener('click', smellCenter);

syncTriangleSvgGeometry();
bindTriangle();
setStageLocked(true);
updateWeightsDisplay(null);

if (window.location.protocol === 'file:') {
  setStatus('Use http://127.0.0.1:8081', true);
} else {
  checkApiHealth()
    .then(loadCartridgeCatalog)
    .catch(function (err) {
      setStatus(explainFetchError(err, 'Startup'), true);
    });
}
