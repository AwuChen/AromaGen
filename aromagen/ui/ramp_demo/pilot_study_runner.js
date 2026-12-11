/**
 * User-study run queue: randomized navigation tier × preset × emission policy, with rest gaps.
 * Mask agent is fixed to Benz Sal (server-side); not selected here.
 */
(function (global) {
  const TIERS = ['intra', 'adjacent', 'distant'];
  const POLICIES = ['independent', 'kv_cache', 'kv_mask'];

  function shuffle(arr) {
    const a = arr.slice();
    for (let i = a.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      const t = a[i];
      a[i] = a[j];
      a[j] = t;
    }
    return a;
  }

  function presetKeysForTier(tier) {
    const presets = (global.KV_PRESETS && global.KV_PRESETS.presets) || {};
    return Object.keys(presets).filter(function (k) {
      return presets[k].tier === tier && presets[k].type === 'expand';
    });
  }

  /**
   * Build trial list: shuffle tier order, presets within tier, emission policy within each preset.
   * Then optionally subsample presetsPerTier (1–5) without replacement.
   */
  function buildQueue(opts) {
    const presetsPerTier = Math.min(5, Math.max(1, Number(opts.presetsPerTier) || 5));
    const restTrial = Math.max(0, Number(opts.restBetweenTrials) || 90);
    const restCondition = Math.max(restTrial, Number(opts.restBetweenConditions) || 180);
    const steps = [];

    shuffle(TIERS).forEach(function (tier) {
      const keys = shuffle(presetKeysForTier(tier)).slice(0, presetsPerTier);
      keys.forEach(function (presetKey) {
        shuffle(POLICIES).forEach(function (policy) {
          steps.push({
            tier: tier,
            presetKey: presetKey,
            policy: policy,
            restAfter_s: restTrial,
            mask_agent: policy === 'kv_mask' ? 'Benz Sal' : '',
          });
        });
      });
      if (keys.length) {
        steps[steps.length - 1].restAfter_s = restCondition;
        steps[steps.length - 1].restNote = 'between navigation conditions';
      }
    });

    return {
      participant_id: (opts.participantId || '').trim(),
      run_id: opts.runId || 'run_' + Date.now(),
      created_ts: Date.now(),
      presets_per_tier: presetsPerTier,
      rest_between_trials_s: restTrial,
      rest_between_conditions_s: restCondition,
      steps: steps,
    };
  }

  let activeRun = null;
  let stepIndex = -1;
  let restTimer = null;
  let resting = false;

  function ui() {
    return {
      section: document.getElementById('studyRunSection'),
      participant: document.getElementById('studyParticipantId'),
      presetsPerTier: document.getElementById('studyPresetsPerTier'),
      restTrial: document.getElementById('studyRestTrial'),
      restCondition: document.getElementById('studyRestCondition'),
      queuePreview: document.getElementById('studyQueuePreview'),
      progress: document.getElementById('studyProgress'),
      stepLabel: document.getElementById('studyStepLabel'),
      restLabel: document.getElementById('studyRestLabel'),
      startBtn: document.getElementById('studyStartBtn'),
      nextBtn: document.getElementById('studySkipRestBtn'),
      exportBtn: document.getElementById('studyExportBtn'),
      manualLock: document.getElementById('studyManualLock'),
    };
  }

  function setText(el, text) {
    if (el) el.textContent = text;
  }

  function studyRunActive() {
    return !!(activeRun && stepIndex >= 0 && stepIndex < activeRun.steps.length);
  }

  function emitStudyEvent(name, detail) {
    try {
      global.dispatchEvent(new CustomEvent(name, { detail: detail || {} }));
    } catch (e) {
      /* ignore */
    }
  }

  /** Block Play A→B during inter-trial rest when a study queue is active. */
  function syncStudyPlaybackGate() {
    const btn = document.getElementById('startExpandBtn');
    if (!btn) return;
    if (!studyRunActive()) return;
    const expandBusy = !!(global.pilotExpandTrialRunning);
    btn.disabled = resting || expandBusy;
    if (ui().section) {
      ui().section.classList.toggle('study-rest-active', resting);
    }
  }

  function applyStepToHub(step) {
    const tierRadio = document.querySelector('input[name="navTier"][value="' + step.tier + '"]');
    if (tierRadio) {
      tierRadio.checked = true;
      tierRadio.dispatchEvent(new Event('change', { bubbles: true }));
    }
    setTimeout(function () {
      const sel = document.getElementById('presetSelect');
      if (sel && step.presetKey) {
        sel.value = step.presetKey;
        sel.dispatchEvent(new Event('change', { bubbles: true }));
      }
      const pol = document.querySelector('input[name="emissionPolicy"][value="' + step.policy + '"]');
      if (pol) pol.checked = true;
      if (typeof global.syncEmissionPanels === 'function') global.syncEmissionPanels();
    }, 50);
  }

  function showCurrentStep() {
    const u = ui();
    if (!activeRun || stepIndex < 0 || stepIndex >= activeRun.steps.length) {
      setText(u.stepLabel, '—');
      setText(u.progress, '—');
      return;
    }
    const step = activeRun.steps[stepIndex];
    const spec = (global.KV_PRESETS.presets || {})[step.presetKey] || {};
    setText(
      u.progress,
      'Trial ' + (stepIndex + 1) + ' / ' + activeRun.steps.length
    );
    setText(
      u.stepLabel,
      step.tier +
        ' · ' +
        (spec.descriptorA || '?') +
        ' → ' +
        (spec.descriptorB || '?') +
        ' · ' +
        step.policy +
        (step.mask_agent ? ' · mask ' + step.mask_agent : '')
    );
    applyStepToHub(step);
    global.studyRunContext = {
      participant_id: activeRun.participant_id,
      run_id: activeRun.run_id,
      trial_index: stepIndex,
      step: step,
    };
  }

  function endRestPeriod(advanced) {
    resting = false;
    const u = ui();
    if (u.nextBtn) u.nextBtn.disabled = true;
    if (u.section) u.section.classList.remove('study-rest-active');
    syncStudyPlaybackGate();
    emitStudyEvent('pilot-study-rest-end', { advanced: !!advanced });
  }

  function beginRest(seconds, note) {
    const u = ui();
    clearInterval(restTimer);
    resting = true;
    syncStudyPlaybackGate();
    const sec = Math.max(0, Math.floor(Number(seconds) || 0));
    let left = sec;
    const restLine =
      'Rest ' +
      left +
      's' +
      (note ? ' (' + note + ')' : '') +
      ' — vent / comfort; next trial locked until rest ends';
    setText(u.restLabel, restLine);
    if (u.restLabel && u.restLabel.scrollIntoView) {
      u.restLabel.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
    if (u.nextBtn) u.nextBtn.disabled = false;
    emitStudyEvent('pilot-study-rest-start', { seconds: sec, note: note || '' });
    if (sec <= 0) {
      endRestPeriod(false);
      setText(u.restLabel, 'Rest done — next trial ready');
      advanceStepAfterRest();
      return;
    }
    restTimer = setInterval(function () {
      left -= 1;
      if (left <= 0) {
        clearInterval(restTimer);
        restTimer = null;
        endRestPeriod(true);
        setText(u.restLabel, 'Rest done — next trial ready');
        advanceStepAfterRest();
        return;
      }
      setText(
        u.restLabel,
        'Rest ' + left + 's' + (note ? ' (' + note + ')' : '') + ' — vent / comfort; Play locked'
      );
    }, 1000);
  }

  function advanceStepAfterRest() {
    advanceStep();
    syncStudyPlaybackGate();
  }

  function advanceStep() {
    stepIndex += 1;
    if (!activeRun || stepIndex >= activeRun.steps.length) {
      activeRun = null;
      stepIndex = -1;
      global.studyRunContext = null;
      const u = ui();
      setText(u.stepLabel, 'Run complete');
      setText(u.progress, '—');
      setText(u.restLabel, '—');
      if (u.manualLock) {
        u.manualLock.checked = false;
        applyManualLock(false);
      }
      return;
    }
    showCurrentStep();
    resting = false;
    setText(ui().restLabel, 'Play A→B sequence, then Recognize A and B');
    if (global.PilotParticipantBridge && global.PilotParticipantBridge.sync) {
      global.PilotParticipantBridge.sync({
        phase: 'waiting',
        message: 'Waiting for facilitator to start…',
      });
    }
    syncStudyPlaybackGate();
  }

  function onTrialRecorded() {
    if (!activeRun || stepIndex < 0) {
      console.warn('[pilot-study] onTrialRecorded skipped — no active run');
      return;
    }
    const step = activeRun.steps[stepIndex];
    if (global.PilotParticipantBridge && global.PilotParticipantBridge.sync) {
      global.PilotParticipantBridge.sync({
        phase: 'rest',
        message: 'Rest — please wait.',
      });
    }
    beginRest(step.restAfter_s || activeRun.rest_between_trials_s, step.restNote || '');
  }

  function startRun() {
    const u = ui();
    const run = buildQueue({
      participantId: u.participant && u.participant.value,
      presetsPerTier: u.presetsPerTier && u.presetsPerTier.value,
      restBetweenTrials: u.restTrial && u.restTrial.value,
      restBetweenConditions: u.restCondition && u.restCondition.value,
    });
    if (!run.participant_id) {
      alert('Enter a participant ID (e.g. TS-P01)');
      return;
    }
    if (!run.steps.length) {
      alert('No trials in queue — load study recipes first');
      return;
    }
    activeRun = run;
    stepIndex = -1;
    if (u.manualLock) {
      u.manualLock.checked = true;
      applyManualLock(true);
    }
    if (u.queuePreview) {
      u.queuePreview.textContent = run.steps
        .map(function (s, i) {
          return i + 1 + '. ' + s.tier + ' ' + s.presetKey + ' ' + s.policy;
        })
        .join('\n');
    }
    if (global.PilotParticipantBridge && global.PilotParticipantBridge.updateLink) {
      global.PilotParticipantBridge.updateLink(run.run_id);
    }
    advanceStep();
  }

  function applyManualLock(locked) {
    document.querySelectorAll('input[name="navTier"]').forEach(function (el) {
      el.disabled = locked;
    });
    document.querySelectorAll('input[name="emissionPolicy"]').forEach(function (el) {
      el.disabled = locked;
    });
    const sel = document.getElementById('presetSelect');
    if (sel) sel.disabled = locked;
  }

  function init() {
    const u = ui();
    if (u.manualLock) {
      u.manualLock.addEventListener('change', function () {
        applyManualLock(!!u.manualLock.checked);
      });
    }
    if (u.startBtn) u.startBtn.addEventListener('click', startRun);
    if (u.nextBtn) {
      u.nextBtn.addEventListener('click', function () {
        if (!resting && !restTimer) return;
        if (restTimer) {
          clearInterval(restTimer);
          restTimer = null;
        }
        endRestPeriod(false);
        setText(ui().restLabel, 'Rest skipped — next trial ready');
        advanceStepAfterRest();
      });
    }
    if (u.exportBtn) {
      u.exportBtn.addEventListener('click', function () {
        const base = global.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';
        window.open(base + '/pilot/recognition_times/export.csv', '_blank');
      });
    }
  }

  global.PilotStudyRunner = {
    onTrialRecorded: onTrialRecorded,
    syncStudyPlaybackGate: syncStudyPlaybackGate,
    isResting: function () {
      return resting;
    },
    activeRun: function () {
      return activeRun;
    },
    buildQueue: buildQueue,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})(window);