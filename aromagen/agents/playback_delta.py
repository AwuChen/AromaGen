"""State-aware emission: target recipe minus harness lingering vector (B1 pilot).

Mask mode prepends a short Benz Sal cover when linger exceeds the target on
other channels. PROTOCOL.md Track 4: Perfumed/Clean notes are a cover, not
proven air neutralization.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .pulse_schedule import PulseSchedule, _ratio_map_from_sequence, expand_single_segment
from .schemas import ScentItem

COVER_NAME = "Benz Sal"
RESIDUAL_EPS = 0.08
MASK_ROUNDS = 2


def gap_scent_sequence(
    target: List[ScentItem],
    lingering: Dict[str, float],
    *,
    min_gap_total: float = 1e-4,
) -> Tuple[List[ScentItem], Dict[str, Any]]:
    """Return ratio-weighted gap mix (per-channel max(0, target − linger), renormalized)."""
    order, ratio_by_name = _ratio_map_from_sequence(target)
    if not order:
        return [], {"target_vector": {}, "lingering_vector": dict(lingering or {}), "gap_vector": {}}

    total = sum(ratio_by_name.values()) or 1.0
    target_norm = {name: ratio_by_name[name] / total for name in order}
    linger = {k: float(v) for k, v in (lingering or {}).items()}

    gap_raw = {name: max(0.0, target_norm[name] - linger.get(name, 0.0)) for name in order}
    gap_total = sum(gap_raw.values())
    meta: Dict[str, Any] = {
        "target_vector": target_norm,
        "lingering_vector": linger,
        "gap_vector": {},
        "top_up": False,
    }

    if gap_total < min_gap_total:
        deficit = {name: max(0.0, target_norm[name] - linger.get(name, 0.0)) for name in order}
        top = max(deficit, key=lambda k: deficit[k])
        meta["gap_vector"] = {top: 1.0}
        meta["top_up"] = True
        return [ScentItem(scent_name=top, ratio=1.0, scent_duration=1.0)], meta

    gap_norm = {name: gap_raw[name] / gap_total for name in order if gap_raw[name] > 1e-9}
    meta["gap_vector"] = gap_norm
    seq = [
        ScentItem(scent_name=name, ratio=gap_norm[name], scent_duration=1.0)
        for name in order
        if name in gap_norm
    ]
    return seq, meta


def residual_excess(target_norm: Dict[str, float], linger: Dict[str, float]) -> Dict[str, float]:
    """Linger mass above the target on each channel (undesired residual)."""
    names = set(target_norm) | set(linger)
    excess: Dict[str, float] = {}
    for name in names:
        d = float(linger.get(name, 0.0)) - float(target_norm.get(name, 0.0))
        if d > RESIDUAL_EPS:
            excess[name] = d
    return excess


def mask_cover_sequence(excess: Dict[str, float]) -> Tuple[List[ScentItem], Dict[str, Any]]:
    """Short cover for residual that is not itself the cover note."""
    other = {name: mass for name, mass in excess.items() if name != COVER_NAME}
    if not other:
        note = (
            "residual is the cover note; no extra cover"
            if excess
            else "no residual outside B"
        )
        return [], {"mask_vector": {}, "mask_note": note, "residual_excess": excess}
    return (
        [ScentItem(scent_name=COVER_NAME, ratio=1.0, scent_duration=1.0)],
        {
            "mask_vector": {COVER_NAME: 1.0},
            "mask_note": "Benz Sal cover for residual outside B (not cancellation)",
            "residual_excess": excess,
        },
    )


def expand_delta_train(
    target: List[ScentItem],
    lingering: Dict[str, float],
    pulse_seconds: float,
    rounds: int,
    schedule: PulseSchedule = "front",
    *,
    mask: bool = False,
) -> Tuple[List[ScentItem], Dict[str, Any]]:
    gap_seq, meta = gap_scent_sequence(target, lingering)
    pulses: List[ScentItem] = []
    if mask:
        excess = residual_excess(meta.get("target_vector") or {}, lingering or {})
        cover_seq, mask_meta = mask_cover_sequence(excess)
        meta.update(mask_meta)
        if cover_seq:
            pulses.extend(
                expand_single_segment(cover_seq, pulse_seconds, MASK_ROUNDS, schedule="front")
            )
    if gap_seq:
        pulses.extend(
            expand_single_segment(gap_seq, pulse_seconds, rounds, schedule=schedule)  # type: ignore[arg-type]
        )
    meta["mode"] = "delta_mask" if mask else "delta"
    meta["pulse_count"] = len(pulses)
    return pulses, meta