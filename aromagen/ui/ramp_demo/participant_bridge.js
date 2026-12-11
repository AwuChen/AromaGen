/**
 * Sync facilitator ramp demo with participant tablet (see participant.html).
 */
(function (global) {
  const API = function () {
    return global.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';
  };

  function participantTabletEnabled() {
    const el = document.getElementById('useParticipantTablet');
    return !!(el && el.checked);
  }

  function activeRunId() {
    const ctx = global.studyRunContext;
    return ctx && ctx.run_id ? ctx.run_id : '';
  }

  function participantPageUrl(runId) {
    const base = window.location.origin + window.location.pathname.replace(/index\.html$/, '');
    return base + 'participant.html?run_id=' + encodeURIComponent(runId || '');
  }

  function updateParticipantLinkField(runId) {
    const input = document.getElementById('participantTabletUrl');
    if (input) input.value = participantPageUrl(runId);
  }

  async function facilitatorSync(opts) {
    if (!participantTabletEnabled()) return;
    const runId = opts.run_id || activeRunId();
    if (!runId) return;
    const step = global.studyRunContext && global.studyRunContext.step;
    const body = {
      run_id: runId,
      participant_id: opts.participant_id || (global.studyRunContext && global.studyRunContext.participant_id) || '',
      trial_index: opts.trial_index != null ? opts.trial_index : (global.studyRunContext && global.studyRunContext.trial_index),
      phase: opts.phase || 'waiting',
      smell_key: opts.smell_key || '',
      target_descriptor: opts.target_descriptor || '',
      navigation_tier: opts.navigation_tier || (step && step.tier) || '',
      emission_policy: opts.emission_policy || (step && step.policy) || '',
      message: opts.message || '',
    };
    if ((body.phase === 'smell_A' || body.phase === 'smell_B') && !body.target_descriptor) {
      console.warn('[pilot] participant sync missing target_descriptor', body.phase);
    }
    try {
      const res = await fetch(API() + '/pilot/participant/facilitator/sync', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        console.warn('[pilot] participant sync HTTP', res.status);
      }
    } catch (e) {
      /* facilitator path must not block playback */
    }
  }

  async function pollParticipantRecognized(smellKey) {
    if (!participantTabletEnabled()) return null;
    const runId = activeRunId();
    if (!runId) return null;
    try {
      const res = await fetch(
        API() +
          '/pilot/participant/recognized?run_id=' +
          encodeURIComponent(runId) +
          '&smell_key=' +
          encodeURIComponent(smellKey)
      );
      const data = await res.json();
      if (data && data.recognized && data.elapsed_s != null) {
        return Number(data.elapsed_s);
      }
    } catch (e) {
      return null;
    }
    return null;
  }

  function applyFacilitatorRecognizeUi(forceOff) {
    const on = participantTabletEnabled();
    const a = document.getElementById('recognizeABtn');
    const b = document.getElementById('recognizeBBtn');
    if (!on) return;
    if (a) a.disabled = true;
    if (b) b.disabled = true;
    if (forceOff) return;
  }

  async function fetchState() {
    const runId = activeRunId();
    if (!runId) return null;
    try {
      const res = await fetch(API() + '/pilot/participant/state?run_id=' + encodeURIComponent(runId));
      const data = await res.json();
      return data.state || null;
    } catch (e) {
      return null;
    }
  }

  async function waitWhileAfc() {
    if (!participantTabletEnabled()) return;
    for (let i = 0; i < 900; i += 1) {
      const st = await fetchState();
      if (!st || st.phase !== 'afc') return;
      await new Promise(function (resolve) {
        setTimeout(resolve, 350);
      });
    }
  }

  global.PilotParticipantBridge = {
    enabled: participantTabletEnabled,
    sync: facilitatorSync,
    pollRecognized: pollParticipantRecognized,
    updateLink: updateParticipantLinkField,
    urlForRun: participantPageUrl,
    applyFacilitatorRecognizeUi: applyFacilitatorRecognizeUi,
    waitWhileAfc: waitWhileAfc,
  };
})(window);