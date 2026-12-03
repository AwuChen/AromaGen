/**
 * KV-cache pilot preset specs — filled with study recipes after loadStudyRecipes().
 *
 * Expand (A→B) presets share EXPAND_POLICY: study best-sim recipes, separate BLE
 * one cycle per smell, loop until Recognize A/B (see ramp_demo.js playExpandUntilRecognized).
 */
(function () {
  const PILOT_DESCRIPTORS = ['Lavender', 'rose', 'Orange', 'Cinnamon roll', 'Peppermint tea'];

  /** Every type:'expand' preset must use these unless protocol doc overrides. */
  const EXPAND_POLICY = {
    rounds: 7,
    clearance_between_segments_seconds: 3,
  };

  function expandPreset(tier, label, descriptorA, descriptorB, segments) {
    return {
      tier: tier,
      type: 'expand',
      label: label,
      descriptorA: descriptorA,
      descriptorB: descriptorB,
      body: {
        rounds: EXPAND_POLICY.rounds,
        clearance_between_segments_seconds: EXPAND_POLICY.clearance_between_segments_seconds,
        segments: segments,
      },
    };
  }

  function cloneSeq(seq) {
    return (seq || []).map(function (item) {
      return {
        scent_name: item.scent_name,
        ratio: item.ratio,
        scent_duration: item.scent_duration || 1,
      };
    });
  }

  function seqFor(recipes, descriptor) {
    const rec = recipes[descriptor];
    if (!rec || !rec.scent_sequence || !rec.scent_sequence.length) {
      throw new Error('Missing study recipe for ' + descriptor);
    }
    return cloneSeq(rec.scent_sequence);
  }

  function lavenderAccentFraction(seq) {
    const row = (seq || []).find(function (x) {
      return x.scent_name === 'Lavender + Rose';
    });
    return row ? row.ratio : 0.7;
  }

  function lavenderHoldLow(lavenderSeq, lavenderFraction) {
    const full = cloneSeq(lavenderSeq);
    const accent = 'Lavender + Rose';
    const others = full.filter(function (x) {
      return x.scent_name !== accent;
    });
    const otherSum = others.reduce(function (a, x) {
      return a + x.ratio;
    }, 0);
    const holdFrac = Math.min(Math.max(lavenderFraction, 0), 1);
    const remainder = 1 - holdFrac;
    const seq = [{ scent_name: accent, ratio: holdFrac, scent_duration: 1 }];
    others.forEach(function (x) {
      seq.push({
        scent_name: x.scent_name,
        ratio: otherSum > 0 ? (x.ratio / otherSum) * remainder : 0,
        scent_duration: 1,
      });
    });
    return seq;
  }

  function simLabel(recipes, descriptor) {
    const rec = recipes[descriptor];
    if (!rec || rec.best_similarity == null) return '';
    return ' · ' + rec.best_similarity + '/7';
  }

  function buildKvPresets(recipes) {
    const lavender = seqFor(recipes, 'Lavender');
    const rose = seqFor(recipes, 'rose');
    const orange = seqFor(recipes, 'Orange');
    const cinnamon = seqFor(recipes, 'Cinnamon roll');
    const peppermint = seqFor(recipes, 'Peppermint tea');
    const lavAccent = lavenderAccentFraction(lavender);

    return {
      tiers: {
        intra: {
          label: '1 — Intra-category',
          blurb:
            'Same cluster (e.g. Floral): move between study descriptors in that family — Lavender → rose, or a ramp within Lavender.',
        },
        adjacent: {
          label: '2 — Adjacent-category',
          blurb:
            'Neighbor clusters — study descriptors such as Orange → Lavender or Lavender → Peppermint tea.',
        },
        distant: {
          label: '3 — Distant-category',
          blurb:
            'Low-overlap descriptors (e.g. Cinnamon roll → Lavender). Vent after trial; comfort 1–7 on sheet.',
        },
      },
      presets: {
        intra_lavender_easy: {
          tier: 'intra',
          type: 'ramp',
          label: 'Floral · Lavender — low mix → study Lavender' + simLabel(recipes, 'Lavender'),
          descriptorTarget: 'Lavender',
          body: {
            base_sequence: lavenderHoldLow(lavender, 0.12),
            accent_name: 'Lavender + Rose',
            hold_pulses: 10,
            ramp_pulses: 12,
            tail_pulses: 8,
            final_accent_fraction: lavAccent,
          },
        },
        intra_lavender_rose: expandPreset(
          'intra',
          'Floral · Lavender → rose' +
            simLabel(recipes, 'Lavender') +
            ' → ' +
            simLabel(recipes, 'rose'),
          'Lavender',
          'rose',
          [
            { schedule: 'even', scent_sequence: lavender },
            { schedule: 'front', scent_sequence: rose },
          ]
        ),
        adjacent_orange_lavender: expandPreset(
          'adjacent',
          'Orange → Lavender' + simLabel(recipes, 'Orange') + ' / ' + simLabel(recipes, 'Lavender'),
          'Orange',
          'Lavender',
          [
            { schedule: 'even', scent_sequence: orange },
            { schedule: 'front', scent_sequence: lavender },
          ]
        ),
        adjacent_lavender_peppermint: expandPreset(
          'adjacent',
          'Lavender → Peppermint tea' + simLabel(recipes, 'Lavender'),
          'Lavender',
          'Peppermint tea',
          [
            { schedule: 'even', scent_sequence: lavender },
            { schedule: 'front', scent_sequence: peppermint },
          ]
        ),
        distant_cinnamon_lavender: expandPreset(
          'distant',
          'Cinnamon roll → Lavender' + simLabel(recipes, 'Cinnamon roll'),
          'Cinnamon roll',
          'Lavender',
          [
            { schedule: 'even', scent_sequence: cinnamon },
            { schedule: 'front', scent_sequence: lavender },
          ]
        ),
      },
    };
  }

  window.KV_PRESETS = { tiers: {}, presets: {} };

  function applyRecipes(recipes, missing) {
    const need = PILOT_DESCRIPTORS.slice();
    const stillMissing = need.filter(function (d) {
      return (
        !(recipes[d] && recipes[d].scent_sequence && recipes[d].scent_sequence.length)
      );
    });
    if (missing && missing.length) {
      stillMissing.push.apply(
        stillMissing,
        missing.filter(function (m) {
          return stillMissing.indexOf(m) === -1;
        })
      );
    }
    if (stillMissing.length) {
      throw new Error('Missing recipes: ' + stillMissing.join(', '));
    }
    window.STUDY_RECIPES = recipes;
    window.KV_PRESETS = buildKvPresets(recipes);
    return recipes;
  }

  window.loadStudyRecipes = async function loadStudyRecipes() {
    const base = window.AROMAGEN_API_BASE || 'http://127.0.0.1:8000';
    const q = encodeURIComponent(PILOT_DESCRIPTORS.join(','));
    try {
      const res = await fetch(base + '/pilot/descriptor_recipes?targets=' + q);
      const data = await res.json();
      if (res.ok) {
        return applyRecipes(data.recipes || {}, data.missing || []);
      }
      if (res.status !== 404) {
        throw new Error(data.detail || 'Could not load study recipes');
      }
    } catch (netErr) {
      if (netErr.message && netErr.message.indexOf('Missing recipes') === 0) {
        throw netErr;
      }
    }
    const staticRes = await fetch('study_descriptor_recipes.json');
    if (!staticRes.ok) {
      throw new Error(
        'AI backend missing /pilot/descriptor_recipes — restart agents and reload (or add study_descriptor_recipes.json beside this page).'
      );
    }
    const cached = await staticRes.json();
    const recipes = {};
    PILOT_DESCRIPTORS.forEach(function (d) {
      const rec = (cached.recipes || {})[d];
      if (rec) recipes[d] = rec;
    });
    return applyRecipes(recipes, []);
  };
})();