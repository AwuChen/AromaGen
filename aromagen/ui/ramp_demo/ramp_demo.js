const API_BASE = window.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';

// Names must match aromagen/cartridge_sets.json (composite vials, not legacy single notes).
const ACCENT_FLORAL = 'Lavender + Rose';

const PRESETS = {
  floral: {
    base_sequence: [
      { scent_name: 'Lavender + Rose', scent_duration: 1, ratio: 0.12 },
      { scent_name: 'Benz Sal', scent_duration: 1, ratio: 0.33 },
      { scent_name: 'Orange + Lemon', scent_duration: 1, ratio: 0.28 },
      { scent_name: 'Sandalwood', scent_duration: 1, ratio: 0.27 },
    ],
    accent_name: ACCENT_FLORAL,
    hold_pulses: 10,
    ramp_pulses: 12,
    tail_pulses: 8,
    final_accent_fraction: 0.5,
  },
  noise: {
    base_sequence: [
      { scent_name: 'Orange + Lemon', scent_duration: 1, ratio: 0.25 },
      { scent_name: 'Clove Bud + Cumin', scent_duration: 1, ratio: 0.25 },
      { scent_name: 'Vanilla Sugar + Almond Extract', scent_duration: 1, ratio: 0.25 },
      { scent_name: 'Cognac', scent_duration: 1, ratio: 0.25 },
    ],
    accent_name: ACCENT_FLORAL,
    hold_pulses: 12,
    ramp_pulses: 16,
    tail_pulses: 8,
    final_accent_fraction: 0.45,
  },
};

const ui = {
  backendStatus: document.getElementById('backendStatus'),
  presetSelect: document.getElementById('presetSelect'),
  startBtn: document.getElementById('startBtn'),
  triggerBtn: document.getElementById('triggerBtn'),
  recognizeBtn: document.getElementById('recognizeBtn'),
  stopBtn: document.getElementById('stopBtn'),
  phaseLabel: document.getElementById('phaseLabel'),
  pulseLabel: document.getElementById('pulseLabel'),
  elapsedLabel: document.getElementById('elapsedLabel'),
  fracLabel: document.getElementById('fracLabel'),
  sessionLabel: document.getElementById('sessionLabel'),
  eventLog: document.getElementById('eventLog'),
};

let scentsByName = {};
let trial = null;
let backendOk = false;

async function checkBackend() {
  try {
    const res = await fetch(API_BASE + '/health', { method: 'GET' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();
    backendOk = true;
    const ble = data.ble_backend_reachable ? 'BLE :5001 OK' : 'BLE :5001 not reachable (start ./start_ble_backend.sh)';
    ui.backendStatus.className = 'status ' + (data.ble_backend_reachable ? 'ok' : 'warn');
    ui.backendStatus.textContent = 'AI backend :8000 OK — ' + ble;
  } catch (e) {
    backendOk = false;
    ui.backendStatus.className = 'status err';
    ui.backendStatus.textContent =
      'Cannot reach AI backend at ' +
      API_BASE +
      ' — run ./restart_ai_backend.sh or ./start_all.sh in the repo, then reload.';
  }
}

checkBackend();
setInterval(checkBackend, 8000);

function logLine(text) {
  ui.eventLog.textContent = text + '\n' + ui.eventLog.textContent;
}

function elapsedMs() {
  return trial && trial.t0 ? performance.now() - trial.t0 : 0;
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

async function postPilotEvent(event, pulseIndex) {
  if (!trial || !trial.sessionId) return;
  const frac = accentFractionAt(pulseIndex);
  await fetch(API_BASE + '/pilot/ramp/event', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: trial.sessionId,
      event,
      pulse_index: pulseIndex,
      elapsed_ms: Math.round(elapsedMs()),
      accent_fraction: frac,
    }),
  });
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

async function playOnePulse(scentName, durationSec) {
  const scentId = scentNameToId(scentName);
  if (!scentId) throw new Error(formatCatalogHint(scentName));
  const url =
    API_BASE +
    '/device/play_pulse?session_id=' +
    encodeURIComponent(trial.sessionId);
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ scent_id: scentId, duration: durationSec }),
  });
  const body = await res.json().catch(function () {
    return { detail: 'HTTP ' + res.status };
  });
  if (!res.ok) throw new Error(body.detail || body.message || 'Pulse failed');
  return body;
}

async function runTrialLoop() {
  trial.running = true;
  ui.startBtn.disabled = true;
  ui.triggerBtn.disabled = false;
  ui.recognizeBtn.disabled = false;
  ui.stopBtn.disabled = false;

  while (trial.running && trial.awaitingTrigger && trial.rampStartPulse > 0) {
    ui.phaseLabel.textContent = 'hold (press Smell Lavender now when ready)';
    const holdIdx = trial.holdCursor % trial.rampStartPulse;
    trial.holdCursor += 1;
    trial.nextIndex = holdIdx;
    await playPulseAtIndex(holdIdx, 'hold');
  }

  let i = trial.nextIndex;
  if (i < trial.rampStartPulse) {
    i = trial.rampStartPulse;
  }
  trial.nextIndex = i;

  while (trial.running && i < trial.pulses.length) {
    if (i < trial.rampEndPulse) {
      ui.phaseLabel.textContent = 'ramp';
    } else {
      ui.phaseLabel.textContent = 'tail';
    }
    trial.nextIndex = i;
    await playPulseAtIndex(i, i < trial.rampEndPulse ? 'ramp' : 'tail');
    i += 1;
    trial.nextIndex = i;
  }

  if (trial.running) {
    logLine('Trial finished');
    ui.phaseLabel.textContent = 'done';
  }
  resetControlsAfterTrial();
}

async function playPulseAtIndex(index, phase) {
  const pulse = trial.pulses[index];
  ui.pulseLabel.textContent = index + ' / ' + trial.pulses.length + ' — ' + pulse.scent_name;
  ui.elapsedLabel.textContent = (elapsedMs() / 1000).toFixed(1) + ' s';
  const frac = accentFractionAt(index);
  ui.fracLabel.textContent = frac != null ? frac.toFixed(3) : '—';
  try {
    await playOnePulse(pulse.scent_name, pulse.scent_duration || 1);
  } catch (err) {
    logLine('ERROR: ' + err.message);
    trial.running = false;
    throw err;
  }
}

function resetControlsAfterTrial() {
  trial.running = false;
  ui.startBtn.disabled = false;
  ui.triggerBtn.disabled = true;
  ui.recognizeBtn.disabled = true;
  ui.stopBtn.disabled = true;
}

async function startTrial() {
  if (!backendOk) {
    await checkBackend();
    if (!backendOk) {
      throw new Error('AI backend not running on ' + API_BASE);
    }
  }
  await loadCatalog();
  const presetKey = ui.presetSelect.value;
  const body = PRESETS[presetKey];

  const res = await fetch(API_BASE + '/playback/ramp', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || 'Ramp build failed');

  const rampMeta = data.playback_meta && data.playback_meta.accent_ramp;
  const rampStart = rampMeta ? rampMeta.ramp_start_pulse : 0;
  const holdPulses = rampMeta ? rampMeta.hold_pulses : 0;
  const rampPulses = rampMeta ? rampMeta.ramp_pulses : 0;

  trial = {
    sessionId: data.session_id,
    pulses: data.pulse_sequence,
    fracByPulse: rampMeta ? rampMeta.accent_fraction_by_pulse : [],
    rampStartPulse: rampStart,
    rampEndPulse: rampStart + rampPulses,
    awaitingTrigger: true,
    holdCursor: 0,
    running: false,
    nextIndex: 0,
    t0: performance.now(),
  };

  ui.sessionLabel.textContent = trial.sessionId;
  ui.eventLog.textContent = '';
  logLine('Trial started — preset ' + presetKey);
  await postPilotEvent('trial_start', 0);
  runTrialLoop().catch(function (e) {
    logLine('Loop error: ' + e.message);
    resetControlsAfterTrial();
  });
}

ui.startBtn.addEventListener('click', function () {
  startTrial().catch(function (e) {
    logLine('Start failed: ' + e.message);
  });
});

ui.triggerBtn.addEventListener('click', function () {
  if (!trial || !trial.running) return;
  trial.awaitingTrigger = false;
  const idx = trial.nextIndex;
  logLine(
    'Smell Lavender now @ hold pulse ' +
      idx +
      ' → ramp at ' +
      trial.rampStartPulse +
      ', t=' +
      (elapsedMs() / 1000).toFixed(2) +
      's'
  );
  postPilotEvent('trigger_lavender', idx);
});

ui.recognizeBtn.addEventListener('click', function () {
  if (!trial) return;
  const idx = trial.nextIndex;
  const frac = accentFractionAt(idx);
  logLine(
    'RECOGNIZE @ pulse ' +
      idx +
      ', frac=' +
      (frac != null ? frac.toFixed(3) : '?') +
      ', t=' +
      (elapsedMs() / 1000).toFixed(2) +
      's'
  );
  postPilotEvent('recognize', idx);
});

ui.stopBtn.addEventListener('click', function () {
  if (!trial) return;
  trial.running = false;
  postPilotEvent('trial_stop', trial.nextIndex);
  logLine('Stopped');
  resetControlsAfterTrial();
  ui.phaseLabel.textContent = 'stopped';
});
