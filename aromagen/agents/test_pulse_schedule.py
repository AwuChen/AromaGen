from __future__ import annotations

from collections import Counter

from aromagen.agents.pulse_schedule import (
    AccentRampSpec,
    expand_accent_ramp,
    expand_playback_plan,
    expand_single_segment,
    expand_to_pulse_sequence,
)
from aromagen.agents.schemas import ScentItem


def _counts_by_name(pulses):
    return Counter(p.scent_name for p in pulses)


def test_even_front_back_same_totals_per_odorant():
    recipe = [
        ScentItem(scent_name="Lavender", scent_duration=5, ratio=0.6),
        ScentItem(scent_name="Lemon", scent_duration=5, ratio=0.4),
    ]
    even = expand_single_segment(recipe, 1.0, 8, schedule="even")
    front = expand_single_segment(recipe, 1.0, 8, schedule="front")
    back = expand_single_segment(recipe, 1.0, 8, schedule="back")
    assert _counts_by_name(even) == _counts_by_name(front) == _counts_by_name(back)
    assert len(even) == len(front) == len(back)


def test_front_loads_dominant_note_earlier():
    recipe = [
        ScentItem(scent_name="Lavender", scent_duration=5, ratio=0.7),
        ScentItem(scent_name="Lemon", scent_duration=5, ratio=0.3),
    ]
    front = expand_single_segment(recipe, 1.0, 8, schedule="front")
    even = expand_single_segment(recipe, 1.0, 8, schedule="even")
    third = max(1, len(front) // 3)
    lav_front_early = sum(1 for p in front[:third] if p.scent_name == "Lavender")
    lav_even_early = sum(1 for p in even[:third] if p.scent_name == "Lavender")
    assert lav_front_early >= lav_even_early


def test_phased_concatenates_segments():
    seg_a = [ScentItem(scent_name="Lemon", scent_duration=5, ratio=1.0)]
    seg_b = [ScentItem(scent_name="Lavender", scent_duration=5, ratio=1.0)]
    bridge = [ScentItem(scent_name="Benz Sal", scent_duration=5, ratio=1.0)]
    out = expand_playback_plan(
        [(seg_a, "front"), (seg_b, "back")],
        pulse_seconds=1.0,
        rounds=4,
        bridge_sequence=bridge,
        bridge_rounds=2,
    )
    assert len(out.pulse_sequence) > len(seg_a) + len(seg_b)
    assert len(out.segment_boundaries) == 2
    assert out.bridge_boundary is not None


def test_expand_to_pulse_sequence_default_even():
    recipe = [ScentItem(scent_name="Vanilla", scent_duration=5, ratio=1.0)]
    assert len(expand_to_pulse_sequence(recipe, 1.0, 4)) == 4


def test_accent_ramp_increases_lavender_over_time():
    noise = [
        ScentItem(scent_name="Lemon", scent_duration=1, ratio=0.25),
        ScentItem(scent_name="Clove Bud", scent_duration=1, ratio=0.25),
        ScentItem(scent_name="Vanilla", scent_duration=1, ratio=0.25),
        ScentItem(scent_name="Cypress", scent_duration=1, ratio=0.25),
    ]
    spec = AccentRampSpec(
        hold_pulses=8,
        ramp_pulses=12,
        tail_pulses=4,
        final_accent_fraction=0.5,
        accent_name="Lavender",
    )
    expanded, meta = expand_accent_ramp(noise, spec, 1.0)
    assert meta["accent_ramp"]["ramp_start_pulse"] == 8
    tail = expanded.pulse_sequence[-8:]
    lav_tail = sum(1 for p in tail if p.scent_name == "Lavender")
    assert lav_tail >= 2
    hold = expanded.pulse_sequence[:8]
    assert all(p.scent_name != "Lavender" for p in hold)
