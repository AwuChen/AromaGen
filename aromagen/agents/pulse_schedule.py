from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Tuple

from .schemas import ScentItem

PulseSchedule = Literal["even", "front", "back"]


def _ratio_map_from_sequence(scent_sequence: List[ScentItem]) -> Tuple[List[str], Dict[str, float]]:
    order: List[str] = []
    ratio_by_name: Dict[str, float] = {}
    for item in scent_sequence:
        if item.scent_name not in ratio_by_name:
            order.append(item.scent_name)
            ratio_by_name[item.scent_name] = 0.0
        ratio_by_name[item.scent_name] += max(item.ratio, 0.0)
    return order, ratio_by_name


def _apportion_counts(order: List[str], ratio_by_name: Dict[str, float], total_slots: int) -> Dict[str, int]:
    n = len(order)
    total_slots = max(total_slots, n)
    total_ratio = sum(ratio_by_name.values()) or float(n)
    shares = {name: (ratio_by_name.get(name, 1.0) / total_ratio) * total_slots for name in order}
    counts = {name: max(1, int(shares[name])) for name in order}
    remainder = total_slots - sum(counts.values())
    if remainder > 0:
        by_fraction = sorted(order, key=lambda name: shares[name] - int(shares[name]), reverse=True)
        for i in range(remainder):
            counts[by_fraction[i % n]] += 1
    return counts


def _nearest_free_slot(slots: List[Optional[str]], pos: int) -> int:
    if slots[pos] is None:
        return pos
    total = len(slots)
    for offset in range(1, total):
        later = pos + offset
        if later < total and slots[later] is None:
            return later
        earlier = pos - offset
        if earlier >= 0 and slots[earlier] is None:
            return earlier
    raise RuntimeError("No free slot available -- more occurrences than total slots")


def _timeline_window(total: int, schedule: PulseSchedule) -> Tuple[float, float]:
    if schedule == "even":
        return 0.0, float(total)
    if schedule == "front":
        end = max(1.0, total / 3.0)
        return 0.0, end
    # back
    start = max(0.0, (2.0 * total) / 3.0)
    return start, float(total)


def _place_by_schedule(order: List[str], counts: Dict[str, int], schedule: PulseSchedule) -> List[str]:
    total = sum(counts.values())
    slots: List[Optional[str]] = [None] * total
    win_start, win_end = _timeline_window(total, schedule)
    span = max(win_end - win_start, 1.0)
    placement_order = sorted(order, key=lambda n: counts[n], reverse=True)
    for name in placement_order:
        count = counts[name]
        for i in range(count):
            frac = (i + 0.5) / count
            pos = int(win_start + frac * span)
            pos = min(max(pos, 0), total - 1)
            pos = _nearest_free_slot(slots, pos)
            slots[pos] = name
    return [name for name in slots if name]


def expand_single_segment(
    scent_sequence: List[ScentItem],
    pulse_seconds: float,
    rounds: int,
    schedule: PulseSchedule = "even",
) -> List[ScentItem]:
    """Ratio-weighted pulse train for one recipe segment."""
    order, ratio_by_name = _ratio_map_from_sequence(scent_sequence)
    if not order:
        return []
    total_slots = rounds * len(order)
    counts = _apportion_counts(order, ratio_by_name, total_slots)
    names = _place_by_schedule(order, counts, schedule)
    return [ScentItem(scent_name=name, scent_duration=pulse_seconds) for name in names]


def expand_to_pulse_sequence(
    scent_sequence: List[ScentItem],
    pulse_seconds: float,
    rounds: int,
    schedule: PulseSchedule = "even",
) -> List[ScentItem]:
    """Backward-compatible entry point (default schedule: even)."""
    return expand_single_segment(scent_sequence, pulse_seconds, rounds, schedule=schedule)


@dataclass
class SegmentBoundary:
    segment_index: int
    pulse_start: int
    pulse_end: int
    schedule: PulseSchedule
    role: str = "segment"


@dataclass
class ExpandedPlayback:
    pulse_sequence: List[ScentItem]
    segment_boundaries: List[SegmentBoundary] = field(default_factory=list)
    bridge_boundary: Optional[SegmentBoundary] = None
    clearance_seconds: List[float] = field(default_factory=list)
    schedules_used: List[PulseSchedule] = field(default_factory=list)

    def to_metadata(self) -> dict:
        return {
            "segment_boundaries": [
                {
                    "segment_index": b.segment_index,
                    "pulse_start": b.pulse_start,
                    "pulse_end": b.pulse_end,
                    "schedule": b.schedule,
                    "role": b.role,
                }
                for b in self.segment_boundaries
            ],
            "bridge_boundary": (
                {
                    "pulse_start": self.bridge_boundary.pulse_start,
                    "pulse_end": self.bridge_boundary.pulse_end,
                    "schedule": self.bridge_boundary.schedule,
                    "role": self.bridge_boundary.role,
                }
                if self.bridge_boundary
                else None
            ),
            "clearance_seconds": list(self.clearance_seconds),
            "schedules_used": list(self.schedules_used),
        }


def expand_playback_plan(
    segments: List[Tuple[List[ScentItem], PulseSchedule]],
    pulse_seconds: float,
    rounds: int,
    *,
    bridge_sequence: Optional[List[ScentItem]] = None,
    bridge_rounds: int = 2,
    clearance_between_segments_seconds: float = 0.0,
) -> ExpandedPlayback:
    """Concatenate segment pulse trains (Tracks 2–3). Optional bridge between segments."""
    if not segments:
        return ExpandedPlayback(pulse_sequence=[])

    combined: List[ScentItem] = []
    boundaries: List[SegmentBoundary] = []
    clearances: List[float] = []
    schedules_used: List[PulseSchedule] = []
    bridge_boundary: Optional[SegmentBoundary] = None

    for seg_idx, (recipe, schedule) in enumerate(segments):
        if seg_idx > 0 and clearance_between_segments_seconds > 0:
            clearances.append(clearance_between_segments_seconds)

        if seg_idx > 0 and bridge_sequence:
            bridge_pulses = expand_single_segment(
                bridge_sequence, pulse_seconds, bridge_rounds, schedule="even"
            )
            if bridge_pulses:
                start = len(combined)
                combined.extend(bridge_pulses)
                bridge_boundary = SegmentBoundary(
                    segment_index=-1,
                    pulse_start=start,
                    pulse_end=len(combined) - 1,
                    schedule="even",
                    role="bridge",
                )

        seg_pulses = expand_single_segment(recipe, pulse_seconds, rounds, schedule=schedule)
        start = len(combined)
        combined.extend(seg_pulses)
        if seg_pulses:
            boundaries.append(
                SegmentBoundary(
                    segment_index=seg_idx,
                    pulse_start=start,
                    pulse_end=len(combined) - 1,
                    schedule=schedule,
                    role="segment",
                )
            )
        schedules_used.append(schedule)

    return ExpandedPlayback(
        pulse_sequence=combined,
        segment_boundaries=boundaries,
        bridge_boundary=bridge_boundary,
        clearance_seconds=clearances,
        schedules_used=schedules_used,
    )


@dataclass
class AccentRampSpec:
    """Pilot Track 1: hold on base (noise), then ramp one accent odorant by pulse fraction."""

    hold_pulses: int
    ramp_pulses: int
    tail_pulses: int
    final_accent_fraction: float
    accent_name: str


def expand_accent_ramp(
    base_sequence: List[ScentItem],
    spec: AccentRampSpec,
    pulse_seconds: float,
) -> Tuple[ExpandedPlayback, dict]:
    """Build a single train: base-only hold, then deterministic accent fraction ramp.

    Each post-hold pulse picks accent vs a base odorant (round-robin base names) so that
    cumulative accent count tracks target fraction * elapsed pulses. Logs per-pulse
    fraction for time-to-recognition analysis.
    """
    order, ratio_by_name = _ratio_map_from_sequence(base_sequence)
    base_order = [n for n in order if n != spec.accent_name]
    if not base_order:
        raise ValueError("base_sequence must include at least one non-accent odorant")
    if spec.final_accent_fraction <= 0 or spec.final_accent_fraction > 1:
        raise ValueError("final_accent_fraction must be in (0, 1]")

    combined: List[ScentItem] = []
    accent_fraction_by_pulse: List[float] = []
    accent_emitted = 0
    base_idx = 0

    hold = max(spec.hold_pulses, 0)
    if hold:
        base_train = expand_single_segment(base_sequence, pulse_seconds, max(1, hold // max(len(order), 1)))
        base_only = [p for p in base_train if p.scent_name != spec.accent_name]
        if not base_only:
            base_only = base_train
        for i in range(hold):
            combined.append(base_only[i % len(base_only)])
            accent_fraction_by_pulse.append(0.0)

    post_hold = max(spec.ramp_pulses, 0) + max(spec.tail_pulses, 0)
    ramp_start = len(combined)
    for j in range(post_hold):
        if j < spec.ramp_pulses and spec.ramp_pulses > 0:
            frac = spec.final_accent_fraction * (j + 1) / spec.ramp_pulses
        else:
            frac = spec.final_accent_fraction
        target_accent = int(round(frac * (j + 1)))
        if accent_emitted < target_accent:
            combined.append(ScentItem(scent_name=spec.accent_name, scent_duration=pulse_seconds, ratio=1.0))
            accent_emitted += 1
        else:
            name = base_order[base_idx % len(base_order)]
            base_idx += 1
            combined.append(ScentItem(scent_name=name, scent_duration=pulse_seconds, ratio=1.0))
        accent_fraction_by_pulse.append(frac)

    if hold and len(combined) > hold:
        boundaries = [
            SegmentBoundary(0, 0, hold - 1, "even", "hold_noise"),
            SegmentBoundary(1, ramp_start, len(combined) - 1, "even", "ramp_and_tail"),
        ]
    elif len(combined):
        boundaries = [SegmentBoundary(0, 0, len(combined) - 1, "even", "ramp_and_tail")]
    else:
        boundaries = []

    expanded = ExpandedPlayback(
        pulse_sequence=combined,
        segment_boundaries=boundaries,
        schedules_used=["even"],
    )
    meta_dict = expanded.to_metadata()
    meta_dict["accent_ramp"] = {
        "accent_name": spec.accent_name,
        "hold_pulses": hold,
        "ramp_pulses": spec.ramp_pulses,
        "tail_pulses": spec.tail_pulses,
        "final_accent_fraction": spec.final_accent_fraction,
        "ramp_start_pulse": ramp_start,
        "accent_fraction_by_pulse": accent_fraction_by_pulse,
        "pulse_seconds": pulse_seconds,
    }
    return expanded, meta_dict


def pulse_schedule_summary(pulse_sequence: List[ScentItem], schedule: str) -> str:
    if not pulse_sequence:
        return f"schedule={schedule}, pulses=0"
    total = sum(p.scent_duration for p in pulse_sequence)
    return (
        f"schedule={schedule}, pulses={len(pulse_sequence)}, "
        f"{pulse_sequence[0].scent_duration:g}s each, {total:g}s total"
    )
