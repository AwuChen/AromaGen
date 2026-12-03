/**
 * KV-cache pilot preset specs — filled with study recipes after loadStudyRecipes().
 * Five A→B expand presets per navigation tier (intra / adjacent / distant).
 */
(function () {
  /** From user study/Final User Study/pilot_config.py CLUSTERS */
  const CLUSTERS = {
    Floral: ['Lavender', 'rose', 'jasmine tea', 'peony and rose oil shampoo'],
    Citrus: ['Orange', 'mango', 'Lemonade', 'Lime soda (Sprite)'],
    'Woody & Resinous': ['birch', 'patchouli', 'Whiskey and oak candle', 'Incense'],
    'Herbal & Cooling': ['Basil', 'Cucumber', 'Peppermint tea', 'Mint chewing gum'],
    Spice: ['Ginger', 'Black pepper', 'chai tea', 'Cinnamon roll'],
    'Sweet & Gourmand': [
      'Coke',
      'dark chocolate',
      'Apple pie',
      'Sweet popcorn',
      'chocolate and marshmallow pop tarts',
    ],
    'Roasted & Smoky': ['coffee beans', 'Bacon', 'korean barbeque beef patty', 'Hot dog with hot sauce'],
    'Fermented & Sour': ['Greek yogurt', 'Pickled cucumber', 'Fries with ranch sauce', 'Nacho with sour cream'],
    'Putrid & Decay': ['Blue cheese', 'durian', 'Canned sardines', 'Natto beans'],
    'Chemical & Solvent': ['Whiskey', 'Tequila', 'Mint Fluoride mouthwash', 'Lavender nail polish remover'],
    'Perfumed & Clean': ['Aloe vera', 'Hand sanitizer', 'Mint fluoride toothpaste', 'Almond oil shampoo'],
    'Savoury & Umami': [
      'Soy sauce',
      'Parmesan cheese',
      'Garlic',
      'Seasoned pull pork in barbeque sauce',
      'Salty popcorn',
    ],
  };

  const DESCRIPTOR_TO_CLUSTER = {};
  Object.keys(CLUSTERS).forEach(function (cluster) {
    CLUSTERS[cluster].forEach(function (d) {
      DESCRIPTOR_TO_CLUSTER[d] = cluster;
    });
  });

  /**
   * [[descriptorA, descriptorB], …] × 5 per tier.
   * Selection: user study/Temporal Sequencing Study/STIMULUS_SELECTION.md
   * (Final Study 20/20/20 cut — identification + t₀ similarity).
   */
  const TIER_PAIRS = {
    intra: [
      ['peony and rose oil shampoo', 'jasmine tea'],
      ['jasmine tea', 'peony and rose oil shampoo'],
      ['peony and rose oil shampoo', 'rose'],
      ['Lavender', 'jasmine tea'],
      ['rose', 'Lavender'],
    ],
    adjacent: [
      ['mango', 'rose'],
      ['Orange', 'Lavender'],
      ['Peppermint tea', 'rose'],
      ['Mint chewing gum', 'jasmine tea'],
      ['Lime soda (Sprite)', 'Lavender'],
    ],
    distant: [
      ['Black pepper', 'Lavender'],
      ['durian', 'rose'],
      ['Blue cheese', 'jasmine tea'],
      ['Bacon', 'rose'],
      ['Whiskey', 'jasmine tea'],
    ],
  };

  function allPairDescriptors() {
    const set = {};
    Object.keys(TIER_PAIRS).forEach(function (tier) {
      TIER_PAIRS[tier].forEach(function (pair) {
        set[pair[0]] = true;
        set[pair[1]] = true;
      });
    });
    return Object.keys(set).sort();
  }

  const PILOT_DESCRIPTORS = allPairDescriptors();

  const EXPAND_POLICY = {
    rounds: 7,
    clearance_between_segments_seconds: 3,
  };

  function slug(s) {
    return String(s)
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_|_$/g, '');
  }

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

  function simLabel(recipes, descriptor) {
    const rec = recipes[descriptor];
    if (!rec || rec.best_similarity == null) return '';
    return ' · ' + rec.best_similarity + '/7';
  }

  function presetId(tier, descriptorA, descriptorB) {
    return tier + '_' + slug(descriptorA) + '_to_' + slug(descriptorB);
  }

  function presetLabel(tier, descriptorA, descriptorB, recipes) {
    const clA = DESCRIPTOR_TO_CLUSTER[descriptorA] || '';
    const clB = DESCRIPTOR_TO_CLUSTER[descriptorB] || '';
    let head = '';
    if (tier === 'intra' && clA === clB) {
      head = clA.split(' & ')[0] + ' · ';
    } else if (tier === 'adjacent') {
      head = 'Adj · ';
    } else {
      head = 'Dist · ';
    }
    return (
      head +
      descriptorA +
      ' → ' +
      descriptorB +
      simLabel(recipes, descriptorA) +
      ' / ' +
      simLabel(recipes, descriptorB)
    );
  }

  function buildKvPresets(recipes) {
    const presets = {};

    Object.keys(TIER_PAIRS).forEach(function (tier) {
      TIER_PAIRS[tier].forEach(function (pair) {
        const descriptorA = pair[0];
        const descriptorB = pair[1];
        const seqA = seqFor(recipes, descriptorA);
        const seqB = seqFor(recipes, descriptorB);
        const id = presetId(tier, descriptorA, descriptorB);
        presets[id] = expandPreset(
          tier,
          presetLabel(tier, descriptorA, descriptorB, recipes),
          descriptorA,
          descriptorB,
          [
            { schedule: 'even', scent_sequence: seqA },
            { schedule: 'front', scent_sequence: seqB },
          ]
        );
      });
    });

    return {
      tiers: {
        intra: { label: '1 — Intra-category' },
        adjacent: { label: '2 — Adjacent-category' },
        distant: { label: '3 — Distant-category' },
      },
      presets: presets,
    };
  }

  window.KV_PRESETS = { tiers: {}, presets: {} };

  function applyRecipes(recipes, missing) {
    const stillMissing = PILOT_DESCRIPTORS.filter(function (d) {
      return !(recipes[d] && recipes[d].scent_sequence && recipes[d].scent_sequence.length);
    });
    if (missing && missing.length) {
      missing.forEach(function (m) {
        if (stillMissing.indexOf(m) === -1) stillMissing.push(m);
      });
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