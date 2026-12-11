(function () {
  const API = window.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';
  const ui = {
    runIdInput: document.getElementById('runIdInput'),
    runIdBlock: document.getElementById('runIdBlock'),
    phaseLabel: document.getElementById('phaseLabel'),
    timerLabel: document.getElementById('timerLabel'),
    recognizeBtn: document.getElementById('recognizeBtn'),
    recognizeBlock: document.getElementById('recognizeBlock'),
    afcBlock: document.getElementById('afcBlock'),
    afcOptions: document.getElementById('afcOptions'),
    statusErr: document.getElementById('statusErr'),
    hintRecognize: document.getElementById('hintRecognize'),
    hintAfc: document.getElementById('hintAfc'),
  };

  let runId = '';
  let lastState = null;
  let tickIv = null;
  let afcSelectedIndex = 0;
  let renderedAfcKey = '';
  let recognizeInFlight = false;
  let afcInFlight = false;

  function afcOptionsKey(options, state) {
    const labels = (options || []).join('\u0001');
    const trial = state && state.trial_index != null ? String(state.trial_index) : '';
    const smell = state && state.smell_key ? String(state.smell_key) : '';
    return trial + '|' + smell + '|' + labels;
  }

  function params() {
    return new URLSearchParams(window.location.search || '');
  }

  function setErr(msg) {
    if (!ui.statusErr) return;
    if (msg) {
      ui.statusErr.textContent = msg;
      ui.statusErr.classList.remove('hidden');
    } else {
      ui.statusErr.textContent = '';
      ui.statusErr.classList.add('hidden');
    }
  }

  function afcButtons() {
    if (!ui.afcOptions) return [];
    return Array.prototype.slice.call(ui.afcOptions.querySelectorAll('button.afc-btn'));
  }

  function updateAfcHighlight() {
    const buttons = afcButtons();
    buttons.forEach(function (btn, i) {
      btn.classList.toggle('afc-btn-selected', i === afcSelectedIndex && !btn.disabled);
      btn.setAttribute('aria-selected', i === afcSelectedIndex ? 'true' : 'false');
    });
    const active = buttons[afcSelectedIndex];
    if (active && active.scrollIntoView) {
      active.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }

  function setHintMode(mode) {
    const afc = mode === 'afc';
    if (ui.hintRecognize) ui.hintRecognize.classList.toggle('hidden', afc);
    if (ui.hintAfc) ui.hintAfc.classList.toggle('hidden', !afc);
  }

  function showAfc(options, meta) {
    if (!ui.afcBlock || !ui.afcOptions) return;
    meta = meta || {};
    const key = afcOptionsKey(options, meta.state || lastState);
    const samePrompt =
      key === renderedAfcKey && afcButtons().length === (options && options.length);

    setHintMode('afc');
    ui.recognizeBlock.classList.add('hidden');
    ui.afcBlock.classList.remove('hidden');

    if (samePrompt && !meta.force) {
      updateAfcHighlight();
      return;
    }

    renderedAfcKey = key;
    ui.afcOptions.innerHTML = '';
    afcSelectedIndex = 0;
    options.forEach(function (label, idx) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'participant-btn afc-btn';
      btn.textContent = label;
      btn.setAttribute('role', 'option');
      btn.addEventListener('click', function () {
        afcSelectedIndex = idx;
        submitAfc(idx, label);
      });
      ui.afcOptions.appendChild(btn);
    });
    if (ui.afcOptions.setAttribute) {
      ui.afcOptions.setAttribute('role', 'listbox');
    }
    updateAfcHighlight();
    focusPanel();
  }

  function showRecognize(enabled) {
    setHintMode('recognize');
    ui.recognizeBlock.classList.remove('hidden');
    ui.afcBlock.classList.add('hidden');
    renderedAfcKey = '';
    if (ui.recognizeBtn) ui.recognizeBtn.disabled = !enabled;
  }

  function updateTimer(state) {
    if (!state) {
      ui.timerLabel.textContent = '—';
      ui.timerLabel.classList.add('idle');
      return;
    }
    if (state.phase === 'afc' || state.participant_recognized) {
      ui.timerLabel.classList.remove('idle');
      const frozen =
        state.recognize_elapsed_s != null ? Number(state.recognize_elapsed_s) : null;
      ui.timerLabel.textContent = frozen != null ? frozen.toFixed(1) : '—';
      return;
    }
    const phase = state.phase;
    const active = phase === 'smell_A' || phase === 'smell_B';
    if (!active || !state.phase_started_ms) {
      ui.timerLabel.textContent = '—';
      ui.timerLabel.classList.add('idle');
      return;
    }
    ui.timerLabel.classList.remove('idle');
    const elapsed = (Date.now() - state.phase_started_ms) / 1000;
    ui.timerLabel.textContent = elapsed.toFixed(1);
  }

  function applyState(state) {
    if (!state) {
      ui.phaseLabel.textContent = 'Waiting for session…';
      setHintMode('recognize');
      showRecognize(false);
      return;
    }
    const smellPhase = state.phase === 'smell_A' || state.phase === 'smell_B';
    if (
      lastState &&
      lastState.phase === 'afc' &&
      !lastState.afc_answered &&
      !smellPhase &&
      state.phase !== 'afc' &&
      state.phase !== 'waiting'
    ) {
      return;
    }
    if (
      lastState &&
      smellPhase &&
      lastState.trial_index != null &&
      state.trial_index != null &&
      state.trial_index > lastState.trial_index
    ) {
      lastState = null;
    }
    if (state.error) {
      setErr(String(state.error));
    }
    lastState = state;
    ui.phaseLabel.textContent = state.last_message || state.phase || '—';

    if (smellPhase) {
      if (!state.participant_recognized) {
        showRecognize(true);
        if (ui.recognizeBtn) ui.recognizeBtn.disabled = false;
        focusPanel();
      } else {
        showRecognize(false);
      }
    } else if (state.phase === 'afc' && state.afc_options && state.afc_options.length === 3 && !state.afc_answered) {
      showAfc(state.afc_options, { state: state });
    } else {
      showRecognize(false);
      if (state.phase !== 'afc') {
        ui.afcBlock.classList.add('hidden');
        ui.recognizeBlock.classList.remove('hidden');
      }
    }
    updateTimer(state);
  }

  async function poll() {
    if (!runId) return;
    try {
      const res = await fetch(API + '/pilot/participant/state?run_id=' + encodeURIComponent(runId));
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'HTTP ' + res.status);
      applyState(data.state);
      setErr('');
    } catch (e) {
      setErr('Cannot reach study server — check Wi‑Fi and session code.');
    }
  }

  function focusPanel() {
    const panel = document.querySelector('.participant-panel');
    if (panel && panel.focus) panel.focus({ preventScroll: true });
  }

  function typingInField() {
    const el = document.activeElement;
    if (!el) return false;
    const tag = el.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || el.isContentEditable;
  }

  function recognizeEnabled() {
    return (
      ui.recognizeBtn &&
      !ui.recognizeBtn.disabled &&
      ui.recognizeBlock &&
      !ui.recognizeBlock.classList.contains('hidden')
    );
  }

  function afcVisible() {
    return ui.afcBlock && !ui.afcBlock.classList.contains('hidden');
  }

  function confirmAfcSelection() {
    const buttons = afcButtons();
    const btn = buttons[afcSelectedIndex];
    if (!btn || btn.disabled || afcInFlight) return;
    submitAfc(afcSelectedIndex, btn.textContent || '');
  }

  function onParticipantKeyDown(e) {
    if (typingInField() || !runId) return;

    if (e.code === 'Space' || e.key === ' ') {
      if (afcVisible()) {
        e.preventDefault();
        confirmAfcSelection();
        return;
      }
      if (recognizeEnabled() && !recognizeInFlight) {
        e.preventDefault();
        submitRecognize();
      }
      return;
    }

    if (!afcVisible() || afcInFlight) return;
    const buttons = afcButtons();
    if (!buttons.length) return;

    if (e.key === 'ArrowDown') {
      e.preventDefault();
      afcSelectedIndex = (afcSelectedIndex + 1) % buttons.length;
      updateAfcHighlight();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      afcSelectedIndex = (afcSelectedIndex - 1 + buttons.length) % buttons.length;
      updateAfcHighlight();
    } else if (e.key === 'Enter') {
      e.preventDefault();
      confirmAfcSelection();
    }
  }

  async function submitRecognize() {
    if (!runId || recognizeInFlight) return;
    if (ui.recognizeBtn && ui.recognizeBtn.disabled) return;
    recognizeInFlight = true;
    ui.recognizeBtn.disabled = true;
    try {
      const res = await fetch(API + '/pilot/participant/recognize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: runId }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'HTTP ' + res.status);
      if (data.state && data.state.error) {
        setErr(data.state.error);
        applyState(data.state);
        ui.recognizeBtn.disabled = false;
        recognizeInFlight = false;
        return;
      }
      applyState(data.state);
      if (data.state && data.state.phase === 'afc' && data.state.afc_options && data.state.afc_options.length === 3) {
        showAfc(data.state.afc_options, { state: data.state, force: true });
        setErr('');
      }
    } catch (e) {
      setErr(e.message || 'Recognize failed');
      ui.recognizeBtn.disabled = false;
    } finally {
      recognizeInFlight = false;
    }
  }

  async function submitAfc(index, label) {
    if (!runId || afcInFlight) return;
    afcInFlight = true;
    const buttons = ui.afcOptions.querySelectorAll('button');
    buttons.forEach(function (b) {
      b.disabled = true;
    });
    try {
      const res = await fetch(API + '/pilot/participant/afc', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ run_id: runId, choice_index: index, choice_label: label }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'HTTP ' + res.status);
      applyState(data.state);
      ui.afcBlock.classList.add('hidden');
      ui.recognizeBlock.classList.remove('hidden');
    } catch (e) {
      setErr(e.message || 'Choice failed');
      buttons.forEach(function (b) {
        b.disabled = false;
      });
      updateAfcHighlight();
    } finally {
      afcInFlight = false;
    }
  }

  function bindRunId() {
    runId = (ui.runIdInput && ui.runIdInput.value.trim()) || '';
    if (runId && ui.runIdBlock) {
      ui.runIdBlock.classList.add('hidden');
      focusPanel();
    }
    poll();
  }

  function init() {
    const panel = document.querySelector('.participant-panel');
    if (panel) {
      panel.setAttribute('tabindex', '-1');
    }
    const fromUrl = params().get('run_id') || '';
    if (fromUrl && ui.runIdInput) {
      ui.runIdInput.value = fromUrl;
      bindRunId();
    }
    if (ui.runIdInput) {
      ui.runIdInput.addEventListener('change', bindRunId);
      ui.runIdInput.addEventListener('blur', bindRunId);
    }
    if (ui.recognizeBtn) {
      ui.recognizeBtn.addEventListener('click', submitRecognize);
    }
    document.addEventListener('keydown', onParticipantKeyDown);
    tickIv = setInterval(function () {
      if (lastState) updateTimer(lastState);
    }, 100);
    setInterval(poll, 450);
    poll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();