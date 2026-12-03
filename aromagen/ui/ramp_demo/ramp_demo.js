const API_BASE = window.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';

/** Always read live object — loadStudyRecipes() replaces window.KV_PRESETS async. */
function kvPresets() {
  return window.KV_PRESETS || { tiers: {}, presets: {} };
}

const ui = {
  backendStatus: document.getElementById('backendStatus'),
  presetSelect: document.getElementById('presetSelect'),
  intraControls: document.getElementById('intraControls'),
  expandControls: document.getElementById('expandControls'),
  startBtn: document.getElementById('startBtn'),
  triggerBtn: document.getElementById('triggerBtn'),
  recognizeBtn: document.getElementById('recognizeBtn'),
  stopBtn: document.getElementById('stopBtn'),
  startExpandBtn: document.getElementById('startExpandBtn'),
  recognizeABtn: document.getElementById('recognizeABtn'),
  recognizeBBtn: document.getElementById('recognizeBBtn'),
  stopExpandBtn: document.getElementById('stopExpandBtn'),
  phaseLabel: document.getElementById('phaseLabel'),
  targetMixLabel: document.getElementById('targetMixLabel'),
  pulseNowLabel: document.getElementById('pulseNowLabel'),
  recipeDeltaLabel: document.getElementById('recipeDeltaLabel'),
  elapsedLabel: document.getElementById('elapsedLabel'),
  fracLabel: document.getElementById('fracLabel'),
  lingerLabel: document.getElementById('lingerLabel'),
};

let activeTier = 'intra';

function recipeToRatioMap(scentSequence) {
  const map = {};
  (scentSequence || []).forEach(function (item) {
    const name = item.scent_name;
    const r = Number(item.ratio) || 0;
    if (r <= 0) return;
    map[name] = (map[name] || 0) + r;
  });
  return map;
}

function normalizeRecipeMap(map) {
  const total = Object.keys(map).reduce(function (a, k) {
    return a + map[k];
  }, 0);
  if (total <= 0) return {};
  const out = {};
  Object.keys(map).forEach(function (k) {
    out[k] = map[k] / total;
  });
  return out;
}

function formatRecipeMap(map) {
  const norm = normalizeRecipeMap(map);
  return Object.keys(norm)
    .sort()
    .map(function (k) {
      return k + ' · ' + Math.round(norm[k] * 100) + '%';
    })
    .join('\n');
}

/** Odorants B adds or emphasizes vs study mix A (recipe-level, not linger). */
function recipeDeltaTowardB(mapA, mapB) {
  const a = normalizeRecipeMap(mapA);
  const b = normalizeRecipeMap(mapB);
  const keys = {};
  Object.keys(a).forEach(function (k) {
    keys[k] = true;
  });
  Object.keys(b).forEach(function (k) {
    keys[k] = true;
  });
  const lines = [];
  Object.keys(keys)
    .sort()
    .forEach(function (k) {
      const av = a[k] || 0;
      const bv = b[k] || 0;
      const d = bv - av;
      if (d > 0.0001) {
        lines.push({ name: k, delta: d, a: av, b: bv });
      }
    });
  lines.sort(function (x, y) {
    return y.delta - x.delta;
  });
  return lines;
}

function formatRecipeDeltaLines(lines) {
  if (!lines.length) return '(no positive Δ)';
  return lines
    .map(function (row) {
      return (
        '+ ' +
        row.name +
        '  +' +
        Math.round(row.delta * 100) +
        '%  (A ' +
        Math.round(row.a * 100) +
        '% → B ' +
        Math.round(row.b * 100) +
        '%)'
      );
    })
    .join('\n');
}

function clearExpandLivePanels() {
  setText(ui.targetMixLabel, '—');
  setText(ui.pulseNowLabel, '—');
  setText(ui.recipeDeltaLabel, '—');
}

function showActiveTargetMix(descriptor, map) {
  if (!ui.targetMixLabel) return;
  setText(ui.targetMixLabel, descriptor + '\n' + formatRecipeMap(map));
}

function showRecipeDeltaPanel(lines, highlightName) {
  if (!ui.recipeDeltaLabel) return;
  let text = formatRecipeDeltaLines(lines);
  if (highlightName) {
    text += '\n\n▶ ' + highlightName;
  }
  setText(ui.recipeDeltaLabel, text);
}

function presetsForTier(tier) {
  const presets = kvPresets().presets;
  return Object.keys(presets).filter(function (key) {
    return presets[key].tier === tier;
  });
}

function selectedPresetSpec() {
  const key = ui.presetSelect && ui.presetSelect.value;
  if (!key) return null;
  return kvPresets().presets[key] || null;
}

/** Ramp vs A→B controls follow preset type (intra tier can include both). */
function syncPlaybackControls() {
  const spec = selectedPresetSpec();
  const isRamp = !spec || spec.type === 'ramp';
  if (ui.intraControls) ui.intraControls.classList.toggle('hidden', !isRamp);
  if (ui.expandControls) ui.expandControls.classList.toggle('hidden', isRamp);
  document.querySelectorAll('.expand-only').forEach(function (el) {
    el.classList.toggle('hidden', isRamp);
  });
  document.querySelectorAll('.intra-only').forEach(function (el) {
    el.classList.toggle('hidden', !isRamp);
  });
}

function rebuildPresetSelect() {
  const tier = activeTier;
  const keys = presetsForTier(tier);
  const kv = kvPresets();
  if (ui.presetSelect) {
    ui.presetSelect.innerHTML = '';
    keys.forEach(function (key) {
      const opt = document.createElement('option');
      opt.value = key;
      opt.textContent = kv.presets[key].label || key;
      ui.presetSelect.appendChild(opt);
    });
  }
  syncPlaybackControls();
}

function initTierRadios() {
  document.querySelectorAll('input[name="navTier"]').forEach(function (radio) {
    radio.addEventListener('change', function () {
      if (!radio.checked) return;
      activeTier = radio.value;
      rebuildPresetSelect();
    });
  });
  if (ui.presetSelect) {
    ui.presetSelect.addEventListener('change', syncPlaybackControls);
  }
  rebuildPresetSelect();
}

let scentsByName = {};
let trial = null;
let backendOk = false;

function setText(el, text) {
  if (el) el.textContent = text;
}

async function checkBackend() {
  try {
    const res = await fetch(API_BASE + '/health', { method: 'GET' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();
    backendOk = true;
    const bleReach = !!data.ble_backend_reachable;
    ui.backendStatus.className = 'status ' + (bleReach ? 'ok' : 'warn');
    setText(ui.backendStatus, bleReach ? 'Ready' : 'BLE offline');
  } catch (e) {
    backendOk = false;
    ui.backendStatus.className = 'status err';
    setText(ui.backendStatus, 'AI backend offline');
  }
}

checkBackend();
setInterval(checkBackend, 8000);

if (typeof window.loadStudyRecipes === 'function') {
  window
    .loadStudyRecipes()
    .then(function () {
      initTierRadios();
    })
    .catch(function (e) {
      setText(ui.backendStatus, 'Recipes: ' + e.message);
      ui.backendStatus.className = 'status err';
      initTierRadios();
    });
} else {
  initTierRadios();
}

function logLine(text) {
  if (typeof console !== 'undefined' && console.debug) console.debug('[pilot]', text);
}

function elapsedMs() {
  if (!trial || !trial.clockStarted || !trial.t0) return 0;
  return performance.now() - trial.t0;
}

function startPulseClock() {
  if (!trial || trial.clockStarted) return;
  trial.clockStarted = true;
  trial.t0 = performance.now();
  logLine('Pulse clock started (first hardware pulse)');
}

function secondsSincePhaseStart(phaseT0) {
  if (phaseT0 == null) return null;
  return (performance.now() - phaseT0) / 1000;
}

function markExpandSmellPhaseClock() {
  if (!trial || trial.mode !== 'expand' || !trial.clockStarted) return;
  const phase = trial.expandSmellPhase;
  if (phase === 'A' && trial.smellAT0 == null) trial.smellAT0 = trial.t0;
  if (phase === 'B' && trial.smellBT0 == null) trial.smellBT0 = performance.now();
}

async function warmupBle() {
  const tConnect = performance.now();
  setText(ui.phaseLabel, 'Connecting…');
  const res = await fetch(API_BASE + '/device/warmup', { method: 'POST' });
  const body = await res.json().catch(function () {
    return {};
  });
  if (!res.ok) {
    throw new Error(body.detail || body.message || 'BLE warmup failed');
  }
  const connectMs = Math.round(performance.now() - tConnect);
  if (trial) trial.connectMs = connectMs;
  logLine('BLE ready in ' + (connectMs / 1000).toFixed(1) + 's (not counted in elapsed)');
}

function resetExpandButtons() {
  if (ui.recognizeABtn) ui.recognizeABtn.disabled = true;
  if (ui.recognizeBBtn) ui.recognizeBBtn.disabled = true;
}

function accentFractionAt(index) {
  if (!trial || !trial.fracByPulse) return null;
  if (index < 0 || index >= trial.fracByPulse.length) return null;
  return trial.fracByPulse[index];
}

async function loadCatalog() {
  const res = await fetch(API_BASE + '/cartridge/active');
  if (!res.ok) throw new Error('Could not load cartridge catalog');
  const data = await res.json();
  scentsByName = data.scents || {};
}

async function postPilotEvent(event, pulseIndex, note, elapsedOverrideMs) {
  if (!trial || !trial.sessionId) return;
  const frac = accentFractionAt(pulseIndex);
  const pilotNote =
    note ||
    [trial.navigationTier, trial.presetKey, trial.mode].filter(Boolean).join('/');
  const elapsed =
    elapsedOverrideMs != null ? elapsedOverrideMs : Math.round(elapsedMs());
  await fetch(API_BASE + '/pilot/ramp/event', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: trial.sessionId,
      event,
      pulse_index: pulseIndex,
      elapsed_ms: Math.round(elapsed),
      accent_fraction: frac,
      note: pilotNote,
    }),
  });
}

async function defaultPulseSeconds() {
  let pulseSeconds = 0.5;
  try {
    const hres = await fetch(API_BASE + '/health');
    if (hres.ok) {
      const hdata = await hres.json();
      if (hdata.pulse_seconds != null && Number(hdata.pulse_seconds) > 0) {
        pulseSeconds = Number(hdata.pulse_seconds);
      }
    }
  } catch (e) {}
  return pulseSeconds;
}

function scentNameToId(name) {
  const meta = scentsByName[name];
  if (!meta || !meta.location) return null;
  const id = parseInt(meta.location, 10);
  return id >= 1 && id <= 12 ? id : null;
}

function formatCatalogHint(missingName) {
  const keys = Object.keys(scentsByName).sort();
  return (
    'Unknown scent "' +
    missingName +
    '" — use exact catalog names (e.g. "Orange + Lemon", "Lavender + Rose"). Loaded: ' +
    keys.join(', ')
  );
}

function pulseDurationSec(pulse) {
  const d = Number(pulse && pulse.scent_duration);
  if (d > 0) return d;
  if (trial && trial.pulseSeconds > 0) return trial.pulseSeconds;
  return 0.5;
}

function pulsesToBleSequence(pulses) {
  const seq = [];
  for (let i = 0; i < pulses.length; i += 1) {
    const pulse = pulses[i];
    const scentId = scentNameToId(pulse.scent_name);
    if (!scentId) throw new Error(formatCatalogHint(pulse.scent_name));
    seq.push({ scent_id: scentId, duration: pulseDurationSec(pulse) });
  }
  return seq;
}

/** Same path as Multimodal/Simplex: one BLE connection, paced on the device backend. */
async function playBleSequence(pulses) {
  if (!pulses.length) return;
  startPulseClock();
  const url =
    API_BASE +
    '/device/play_sequence?session_id=' +
    encodeURIComponent(trial.sessionId);
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sequence: pulsesToBleSequence(pulses) }),
  });
  const body = await res.json().catch(function () {
    return { detail: 'HTTP ' + res.status };
  });
  if (!res.ok) throw new Error(body.detail || body.message || 'Sequence failed');
  if (body.status === 'error') {
    throw new Error(body.message || 'Device playback failed');
  }
  if (body.smell_context) {
    showSmellContext(body.smell_context);
  } else if (trial && trial.sessionId) {
    refreshSmellContext();
  }
  return body;
}

function shouldStopExpandSmell() {
  if (!trial || trial.mode !== 'expand') return false;
  if (trial.expandSmellPhase === 'A' && trial.smellARecognized) return true;
  if (trial.expandSmellPhase === 'B' && trial.smellBRecognized) return true;
  return false;
}

/** One hardware pulse — expand loops use this so Recognize stops before the next pulse. */
async function playBlePulse(pulse) {
  startPulseClock();
  markExpandSmellPhaseClock();
  const scentId = scentNameToId(pulse.scent_name);
  if (!scentId) throw new Error(formatCatalogHint(pulse.scent_name));
  const duration = pulseDurationSec(pulse);
  const url =
    API_BASE +
    '/device/play_pulse?session_id=' +
    encodeURIComponent(trial.sessionId);
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scent_id: scentId, duration: duration }),
  });
  const body = await res.json().catch(function () {
    return { detail: 'HTTP ' + res.status };
  });
  if (!res.ok) throw new Error(body.detail || body.message || 'Pulse failed');
  if (body.status === 'error') {
    throw new Error(body.message || 'Device playback failed');
  }
  if (body.smell_context) {
    showSmellContext(body.smell_context);
  } else if (trial && trial.sessionId) {
    refreshSmellContext();
  }
  return body;
}

async function playSmellCycleInterruptible(slice, pulseStart, smellKey) {
  for (let i = 0; i < slice.length; i += 1) {
    if (!trial.running || shouldStopExpandSmell()) return;
    const pulse = slice[i];
    const idx = pulseStart + i;
    trial.nextIndex = idx;
    updatePhaseForIndex(idx);
    setText(ui.elapsedLabel, (elapsedMs() / 1000).toFixed(1) + ' s');
    const dur = pulseDurationSec(pulse);
    setText(
      ui.pulseNowLabel,
      smellKey + ' · ' + (idx + 1) + ' · +' + pulse.scent_name + ' · ' + dur + 's'
    );
    if (trial.recipeDeltaLines && (smellKey === 'B' || smellKey === 'A')) {
      showRecipeDeltaPanel(
        trial.recipeDeltaLines,
        smellKey === 'B' ? pulse.scent_name : null
      );
    }
    await playBlePulse(pulse);
    if (!trial.running || shouldStopExpandSmell()) return;
  }
  trial.nextIndex = pulseStart + slice.length;
  setText(ui.pulseNowLabel, '—');
}

function showSmellContext(ctx) {
  if (!ui.lingerLabel || !ctx) return;
  const vec = ctx.lingering_vector || {};
  const parts = Object.keys(vec)
    .sort()
    .map(function (k) {
      return k + ': ' + vec[k].toFixed(3);
    });
  setText(ui.lingerLabel, parts.length ? parts.join('\n') : '(empty)');
}

async function refreshSmellContext() {
  if (!trial || !trial.sessionId) return;
  try {
    const res = await fetch(
      API_BASE + '/session/' + encodeURIComponent(trial.sessionId) + '/smell_context'
    );
    const data = await res.json();
    if (data.smell_context) showSmellContext(data.smell_context);
  } catch (e) {
  }
}

function updatePhaseForIndex(index) {
  if (!trial) return;
  if (trial.mode === 'expand' && trial.currentSmellLabel) {
    setText(ui.phaseLabel, trial.currentSmellLabel);
    return;
  }
  if (trial.awaitingTrigger) {
    setText(ui.phaseLabel, 'Hold');
    return;
  }
  if (trial.inRampLoop) {
    setText(ui.phaseLabel, 'Ramp');
    const frac = accentFractionAt(index);
    setText(ui.fracLabel, frac != null ? frac.toFixed(3) : '—');
    return;
  }
  if (index < trial.rampStartPulse) {
    setText(ui.phaseLabel, 'Hold');
  } else if (index < trial.rampEndPulse) {
    setText(ui.phaseLabel, 'Ramp');
  } else {
    setText(ui.phaseLabel, 'Tail');
  }
  const frac = accentFractionAt(index);
  setText(ui.fracLabel, frac != null ? frac.toFixed(3) : '—');
}

function startPlaybackClock(startIndex, pulseCount) {
  trial.nextIndex = startIndex;
  updatePhaseForIndex(startIndex);
  const stepMs = trial.pulseSeconds * 1000;
  const tick = function () {
    if (!trial || !trial.running) return;
    setText(ui.elapsedLabel, (elapsedMs() / 1000).toFixed(1) + ' s');
    updatePhaseForIndex(trial.nextIndex);
  };
  tick();
  const elapsedIv = setInterval(tick, 100);
  let step = 0;
  const stepIv = setInterval(function () {
    if (!trial || !trial.running) return;
    step += 1;
    if (step >= pulseCount) {
      clearInterval(stepIv);
      return;
    }
    trial.nextIndex = startIndex + step;
    updatePhaseForIndex(trial.nextIndex);
  }, stepMs);
  return function stopPlaybackClock() {
    clearInterval(elapsedIv);
    clearInterval(stepIv);
  };
}

async function playTrainChunk(pulses, startIndex) {
  const stopClock = startPlaybackClock(startIndex, pulses.length);
  try {
    await playBleSequence(pulses);
    trial.nextIndex = startIndex + pulses.length;
  } catch (err) {
    logLine('ERROR: ' + err.message);
    trial.running = false;
    throw err;
  } finally {
    stopClock();
  }
}

async function loopSmellUntilRecognized(slice, pulseStart, smellKey, desc) {
  if (!slice.length) return;
  trial.expandSmellPhase = smellKey;
  trial.currentSmellLabel =
    'smell ' + smellKey + ' — ' + desc + ' (loop — press Recognize smell ' + smellKey + ')';
  setText(ui.phaseLabel, trial.currentSmellLabel);

  if (smellKey === 'A') {
    trial.smellARecognized = false;
    if (ui.recognizeABtn) ui.recognizeABtn.disabled = false;
    if (ui.recognizeBBtn) ui.recognizeBBtn.disabled = true;
  } else {
    trial.smellBRecognized = false;
    if (ui.recognizeABtn) ui.recognizeABtn.disabled = true;
    if (ui.recognizeBBtn) ui.recognizeBBtn.disabled = false;
  }

  logLine(
    '▶ Loop smell ' + smellKey + ' — ' + desc + ' (' + slice.length + ' pulses per cycle)'
  );

  const recipeMap =
    smellKey === 'A' ? trial.recipeMapA : smellKey === 'B' ? trial.recipeMapB : null;
  if (recipeMap) showActiveTargetMix(desc, recipeMap);
  if (smellKey === 'B' && trial.recipeDeltaLines) {
    showRecipeDeltaPanel(trial.recipeDeltaLines, null);
  }

  function recognized() {
    return smellKey === 'A' ? !!trial.smellARecognized : !!trial.smellBRecognized;
  }

  while (trial.running && !recognized()) {
    await playSmellCycleInterruptible(slice, pulseStart, smellKey);
  }
}

/** All type:expand presets — smell A loops until Recognize A, clearance, smell B until Recognize B. */
async function playExpandUntilRecognized(pulses, boundaries, clearanceSec, nameA, nameB) {
  if (boundaries.length < 2) {
    logLine('WARN: need 2 segment_boundaries — falling back to single loop');
    await loopSmellUntilRecognized(pulses, 0, 'A', nameA);
    return;
  }

  const bA = boundaries[0];
  const bB = boundaries[1];
  const sliceA = pulses.slice(bA.pulse_start, bA.pulse_end + 1);
  const sliceB = pulses.slice(bB.pulse_start, bB.pulse_end + 1);

  trial.smellARecognized = false;
  trial.smellBRecognized = false;

  await loopSmellUntilRecognized(sliceA, bA.pulse_start, 'A', nameA);
  if (!trial.running) return;

  if (clearanceSec > 0) {
    trial.expandSmellPhase = 'clearance';
    trial.currentSmellLabel = 'clearance (' + clearanceSec + 's, no pulses)';
    setText(ui.phaseLabel, trial.currentSmellLabel);
    if (ui.recognizeABtn) ui.recognizeABtn.disabled = true;
    if (ui.recognizeBBtn) ui.recognizeBBtn.disabled = true;
    logLine('… clearance ' + clearanceSec + 's between smells');
    await new Promise(function (resolve) {
      setTimeout(resolve, clearanceSec * 1000);
    });
  }

  if (!trial.running) return;
  await loopSmellUntilRecognized(sliceB, bB.pulse_start, 'B', nameB);
}

async function runTrialLoop() {
  trial.running = true;
  trial.inRampLoop = false;
  ui.startBtn.disabled = true;
  ui.triggerBtn.disabled = false;
  ui.recognizeBtn.disabled = true;
  ui.stopBtn.disabled = false;

  const holdPulses = trial.rampStartPulse;
  const holdSlice = trial.pulses.slice(0, holdPulses);
  const rampSlice = trial.pulses.slice(trial.rampStartPulse);

  setText(ui.phaseLabel, 'Hold');

  while (trial.running && trial.awaitingTrigger && holdSlice.length > 0) {
    await playTrainChunk(holdSlice, 0);
  }

  if (!trial.running) return;
  if (!trial.inRampLoop || !rampSlice.length) {
    resetControlsAfterTrial();
    return;
  }

  ui.triggerBtn.disabled = true;
  ui.recognizeBtn.disabled = false;
  trial.nextIndex = trial.rampStartPulse;
  setText(ui.phaseLabel, 'Ramp');

  while (trial.running && trial.inRampLoop) {
    await playTrainChunk(rampSlice, trial.rampStartPulse);
  }

  if (trial.running) {
    logLine('Trial finished');
    setText(ui.phaseLabel, 'done');
  }
  resetControlsAfterTrial();
}

function resetControlsAfterTrial() {
  trial.running = false;
  ui.startBtn.disabled = false;
  ui.triggerBtn.disabled = true;
  ui.recognizeBtn.disabled = true;
  ui.stopBtn.disabled = true;
}

async function startIntraTrial() {
  const presetKey = ui.presetSelect.value;
  const spec = kvPresets().presets[presetKey];
  if (!spec || spec.type !== 'ramp') throw new Error('Invalid intra preset');
  const pulseSeconds = await defaultPulseSeconds();

  const res = await fetch(API_BASE + '/playback/ramp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...spec.body, pulse_seconds: pulseSeconds }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Ramp build failed');

  const rampMeta = data.playback_meta && data.playback_meta.accent_ramp;
  const rampStart = rampMeta ? rampMeta.ramp_start_pulse : 0;
  const rampPulses = rampMeta ? rampMeta.ramp_pulses : 0;

  const metaPulse =
    rampMeta && rampMeta.pulse_seconds != null ? Number(rampMeta.pulse_seconds) : NaN;
  const seqPulse =
    data.pulse_sequence && data.pulse_sequence.length
      ? Number(data.pulse_sequence[0].scent_duration)
      : NaN;
  const resolvedPulseSec = metaPulse > 0 ? metaPulse : seqPulse;

  trial = {
    mode: 'ramp',
    navigationTier: spec.tier,
    presetKey: presetKey,
    sessionId: data.session_id,
    pulseSeconds: resolvedPulseSec > 0 ? resolvedPulseSec : pulseSeconds,
    pulses: data.pulse_sequence,
    fracByPulse: rampMeta ? rampMeta.accent_fraction_by_pulse : [],
    rampStartPulse: rampStart,
    rampEndPulse: rampStart + rampPulses,
    awaitingTrigger: true,
    inRampLoop: false,
    running: false,
    nextIndex: 0,
    clockStarted: false,
    t0: null,
    rampT0: null,
  };

  logLine('Intra trial — ' + presetKey + ', ' + trial.pulseSeconds + 's per pulse');
  await postPilotEvent('trial_start', 0);
  await warmupBle();
  runTrialLoop().catch(function (e) {
    logLine('Loop error: ' + e.message);
    resetControlsAfterTrial();
  });
}

async function startExpandTrial() {
  const presetKey = ui.presetSelect.value;
  const spec = kvPresets().presets[presetKey];
  if (!spec || spec.type !== 'expand') throw new Error('Invalid expand preset');
  const pulseSeconds = await defaultPulseSeconds();

  const res = await fetch(API_BASE + '/playback/expand', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...spec.body, pulse_seconds: pulseSeconds }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Expand build failed');

  const seqPulse =
    data.pulse_sequence && data.pulse_sequence.length
      ? Number(data.pulse_sequence[0].scent_duration)
      : pulseSeconds;

  trial = {
    mode: 'expand',
    navigationTier: spec.tier,
    presetKey: presetKey,
    sessionId: data.session_id,
    pulseSeconds: seqPulse > 0 ? seqPulse : pulseSeconds,
    pulses: data.pulse_sequence,
    fracByPulse: [],
    playbackMeta: data.playback_meta || {},
    running: true,
    nextIndex: 0,
    clockStarted: false,
    t0: null,
    expandSmellPhase: null,
    smellARecognized: false,
    smellBRecognized: false,
    smellAT0: null,
    smellBT0: null,
    timeRecognizeA_s: null,
    timeRecognizeB_s: null,
  };

  ui.startExpandBtn.disabled = true;
  ui.stopExpandBtn.disabled = false;
  resetExpandButtons();

  setText(ui.phaseLabel, 'Preparing…');
  logLine('Expand trial — ' + presetKey + ' (' + spec.tier + ')');
  await postPilotEvent('trial_start', 0);
  await warmupBle();

  const boundaries = (data.playback_meta && data.playback_meta.segment_boundaries) || [];
  const clearanceSec =
    spec.body.clearance_between_segments_seconds != null
      ? Number(spec.body.clearance_between_segments_seconds)
      : 3;
  const nameA = spec.descriptorA || 'A';
  const nameB = spec.descriptorB || 'B';
  const study = window.STUDY_RECIPES || {};
  const seqA = (study[nameA] && study[nameA].scent_sequence) || [];
  const seqB = (study[nameB] && study[nameB].scent_sequence) || [];
  trial.descriptorA = nameA;
  trial.descriptorB = nameB;
  trial.recipeMapA = recipeToRatioMap(seqA);
  trial.recipeMapB = recipeToRatioMap(seqB);
  trial.recipeDeltaLines = recipeDeltaTowardB(trial.recipeMapA, trial.recipeMapB);
  clearExpandLivePanels();
  setText(ui.recipeDeltaLabel, formatRecipeDeltaLines(trial.recipeDeltaLines));

  try {
    await playExpandUntilRecognized(trial.pulses, boundaries, clearanceSec, nameA, nameB);
    trial.currentSmellLabel = '';
    trial.expandSmellPhase = 'done';
    if (trial.running) {
      setText(ui.phaseLabel, 'done');
      resetExpandButtons();
      logLine('Trial complete (A and B recognized)');
    }
  } catch (e) {
    logLine('Expand error: ' + e.message);
  } finally {
    ui.startExpandBtn.disabled = false;
    ui.stopExpandBtn.disabled = true;
    trial.running = false;
    setText(ui.pulseNowLabel, '—');
  }
}

async function ensureBackendAndCatalog() {
  await checkBackend();
  if (!backendOk) throw new Error('AI backend not running on ' + API_BASE);
  const hres = await fetch(API_BASE + '/health');
  const hdata = hres.ok ? await hres.json() : {};
  if (!hdata.ble_backend_reachable) {
    throw new Error('BLE backend not reachable — bash scripts/ensure_ble_backend.sh');
  }
  await loadCatalog();
}

ui.startBtn.addEventListener('click', function () {
  ensureBackendAndCatalog()
    .then(startIntraTrial)
    .catch(function (e) {
      setText(ui.phaseLabel, 'Error: ' + e.message);
    });
});

ui.startExpandBtn.addEventListener('click', function () {
  ensureBackendAndCatalog()
    .then(startExpandTrial)
    .catch(function (e) {
      setText(ui.phaseLabel, 'Error: ' + e.message);
    });
});

ui.triggerBtn.addEventListener('click', function () {
  if (!trial || !trial.running || !trial.awaitingTrigger) return;
  trial.awaitingTrigger = false;
  trial.inRampLoop = true;
  trial.rampT0 = performance.now();
  const idx = trial.nextIndex;
  logLine(
    'Start accent ramp @ hold idx ' +
      idx +
      ' — ramp loop starts after current hold cycle, t=' +
      (elapsedMs() / 1000).toFixed(2) +
      's'
  );
  postPilotEvent('trigger_lavender', idx);
});

ui.recognizeBtn.addEventListener('click', function () {
  if (!trial || !trial.running || !trial.inRampLoop) return;
  trial.inRampLoop = false;
  trial.running = false;
  const idx = trial.nextIndex;
  const frac = accentFractionAt(idx);
  const sinceRamp =
    trial.rampT0 != null ? ((performance.now() - trial.rampT0) / 1000).toFixed(2) : '?';
  logLine(
    'RECOGNIZE @ pulse ' +
      idx +
      ', frac=' +
      (frac != null ? frac.toFixed(3) : '?') +
      ', t=' +
      (elapsedMs() / 1000).toFixed(2) +
      's, since ramp ' +
      sinceRamp +
      's'
  );
  postPilotEvent('recognize', idx);
});

ui.stopBtn.addEventListener('click', function () {
  if (!trial) return;
  trial.running = false;
  trial.awaitingTrigger = false;
  trial.inRampLoop = false;
  postPilotEvent('trial_stop', trial.nextIndex);
  logLine('Stopped');
  resetControlsAfterTrial();
  setText(ui.phaseLabel, 'stopped');
});

ui.recognizeABtn.addEventListener('click', function () {
  if (!trial || trial.mode !== 'expand') return;
  if (trial.expandSmellPhase !== 'A') {
    logLine('Recognize smell A ignored (not in smell A phase)');
    return;
  }
  trial.smellARecognized = true;
  trial.timeRecognizeA_s = secondsSincePhaseStart(trial.smellAT0);
  logLine('RECOGNIZE smell A — stopping loop, t=' + (trial.timeRecognizeA_s || 0).toFixed(2) + 's');
  postPilotEvent(
    'recognize',
    trial.nextIndex,
    'smell_A',
    trial.timeRecognizeA_s != null ? trial.timeRecognizeA_s * 1000 : null
  );
  if (ui.recognizeABtn) ui.recognizeABtn.disabled = true;
  if (window.PilotTierCompare && trial.timeRecognizeA_s != null) {
    window.PilotTierCompare.setCurrentPartial(trial.navigationTier, trial.timeRecognizeA_s, null);
  }
});

ui.recognizeBBtn.addEventListener('click', function () {
  if (!trial || trial.mode !== 'expand') return;
  if (trial.expandSmellPhase !== 'B') {
    logLine('Recognize smell B ignored (not in smell B phase)');
    return;
  }
  trial.smellBRecognized = true;
  trial.timeRecognizeB_s = secondsSincePhaseStart(trial.smellBT0);
  logLine('RECOGNIZE smell B — stopping loop, t=' + (trial.timeRecognizeB_s || 0).toFixed(2) + 's');
  postPilotEvent(
    'recognize',
    trial.nextIndex,
    'smell_B',
    trial.timeRecognizeB_s != null ? trial.timeRecognizeB_s * 1000 : null
  );
  if (ui.recognizeBBtn) ui.recognizeBBtn.disabled = true;
  if (
    window.PilotTierCompare &&
    trial.timeRecognizeA_s != null &&
    trial.timeRecognizeB_s != null
  ) {
    window.PilotTierCompare.setCurrentPartial(
      trial.navigationTier,
      trial.timeRecognizeA_s,
      trial.timeRecognizeB_s
    );
    window.PilotTierCompare.recordTrial(
      trial.navigationTier,
      trial.presetKey,
      trial.timeRecognizeA_s,
      trial.timeRecognizeB_s
    );
  }
});

ui.stopExpandBtn.addEventListener('click', function () {
  if (!trial) return;
  trial.running = false;
  trial.smellARecognized = true;
  trial.smellBRecognized = true;
  postPilotEvent('trial_stop', trial.nextIndex);
  logLine('Stopped expand');
  ui.startExpandBtn.disabled = false;
  ui.stopExpandBtn.disabled = true;
  resetExpandButtons();
  setText(ui.phaseLabel, 'stopped');
});
