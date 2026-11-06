from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from .schemas import ScentItem

_lock = threading.Lock()
_store: Dict[str, "SmellContextState"] = {}


@dataclass
class SmellContextState:
    """Harness state: integrated emission + simple decay (smell KV-cache v0)."""

    lingering: Dict[str, float] = field(default_factory=dict)
    last_updated_utc: Optional[str] = None
    total_channel_seconds: float = 0.0
    pulse_count: int = 0

    def apply_decay(self, delta_seconds: float, tau_seconds: float) -> None:
        if delta_seconds <= 0 or tau_seconds <= 0:
            return
        factor = math.exp(-delta_seconds / tau_seconds)
        for name in list(self.lingering.keys()):
            self.lingering[name] *= factor
            if self.lingering[name] < 1e-6:
                del self.lingering[name]

    def integrate_pulses(
        self,
        pulse_sequence: List[ScentItem],
        *,
        now: Optional[datetime] = None,
        tau_seconds: float = 30.0,
    ) -> None:
        now = now or datetime.now(timezone.utc)
        if self.last_updated_utc:
            try:
                prev = datetime.fromisoformat(self.last_updated_utc)
                delta = (now - prev).total_seconds()
                self.apply_decay(delta, tau_seconds)
            except ValueError:
                pass

        for item in pulse_sequence:
            mass = float(item.scent_duration)
            self.lingering[item.scent_name] = self.lingering.get(item.scent_name, 0.0) + mass
            self.total_channel_seconds += mass
            self.pulse_count += 1

        total = sum(self.lingering.values())
        if total > 0:
            self.lingering = {k: v / total for k, v in self.lingering.items()}
        self.last_updated_utc = now.isoformat()

    def to_prompt_block(self) -> dict:
        return {
            "lingering_vector": dict(self.lingering),
            "total_channel_seconds": round(self.total_channel_seconds, 3),
            "pulse_count": self.pulse_count,
            "last_updated_utc": self.last_updated_utc,
        }


def get_state(session_id: str) -> SmellContextState:
    with _lock:
        if session_id not in _store:
            _store[session_id] = SmellContextState()
        return _store[session_id]


def update_from_playback(
    session_id: str,
    pulse_sequence: List[ScentItem],
    *,
    tau_seconds: float = 30.0,
) -> SmellContextState:
    with _lock:
        state = _store.setdefault(session_id, SmellContextState())
        state.integrate_pulses(pulse_sequence, tau_seconds=tau_seconds)
        return state


def reset_session(session_id: str) -> None:
    with _lock:
        _store.pop(session_id, None)
