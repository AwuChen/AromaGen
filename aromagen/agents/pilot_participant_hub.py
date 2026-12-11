"""Facilitator ↔ participant tablet sync for KV pilot (timer, recognize, 3-AFC)."""
from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .settings import DATA_ROOT
from .study_distractors import build_descriptor_3afc

LOG_PATH = DATA_ROOT / "pilot_participant_responses.jsonl"
_lock = threading.Lock()
_runs: Dict[str, "ParticipantRunState"] = {}
_rng = random.Random()


@dataclass
class ParticipantRunState:
    run_id: str
    participant_id: str = ""
    trial_index: int = -1
    phase: str = "waiting"  # waiting | smell_A | smell_B | afc | rest | idle
    smell_key: str = ""
    target_descriptor: str = ""
    phase_started_ms: int = 0
    participant_recognized: bool = False
    recognize_elapsed_s: Optional[float] = None
    afc_options: List[str] = field(default_factory=list)
    afc_correct_index: int = -1
    afc_answered: bool = False
    used_distractors: Set[str] = field(default_factory=set)
    distractor_tally: Dict[str, int] = field(default_factory=dict)
    cluster_used_sets: Dict[str, Set[str]] = field(default_factory=dict)
    afc_option_meta: List[Dict[str, Any]] = field(default_factory=list)
    navigation_tier: str = ""
    emission_policy: str = ""
    last_message: str = "Waiting for facilitator…"

    def to_public(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "participant_id": self.participant_id,
            "trial_index": self.trial_index,
            "phase": self.phase,
            "smell_key": self.smell_key,
            "target_descriptor": self.target_descriptor,
            "phase_started_ms": self.phase_started_ms,
            "participant_recognized": self.participant_recognized,
            "recognize_elapsed_s": self.recognize_elapsed_s,
            "afc_options": list(self.afc_options),
            "afc_answered": self.afc_answered,
            "last_message": self.last_message,
        }


def _get_or_create_unlocked(run_id: str) -> ParticipantRunState:
    run_id = (run_id or "").strip()
    if not run_id:
        raise ValueError("run_id required")
    if run_id not in _runs:
        _runs[run_id] = ParticipantRunState(run_id=run_id)
    return _runs[run_id]


def facilitator_sync(
    run_id: str,
    participant_id: str = "",
    trial_index: int = -1,
    phase: str = "waiting",
    smell_key: str = "",
    target_descriptor: str = "",
    navigation_tier: str = "",
    emission_policy: str = "",
    message: str = "",
) -> Dict[str, Any]:
    with _lock:
        st = _get_or_create_unlocked(run_id)
        if st.phase == "afc" and not st.afc_answered and phase in ("waiting", "rest", "idle"):
            return st.to_public()

        if participant_id:
            st.participant_id = participant_id
        if trial_index >= 0:
            st.trial_index = trial_index
        phase = phase or "waiting"

        if phase in ("smell_A", "smell_B"):
            st.phase = phase
            st.smell_key = smell_key or ("A" if phase == "smell_A" else "B")
            if target_descriptor:
                st.target_descriptor = target_descriptor
            if navigation_tier:
                st.navigation_tier = navigation_tier
            if emission_policy:
                st.emission_policy = emission_policy
            st.phase_started_ms = int(time.time() * 1000)
            st.participant_recognized = False
            st.recognize_elapsed_s = None
            st.afc_options = []
            st.afc_correct_index = -1
            st.afc_answered = False
            st.afc_option_meta = []
        else:
            # Out-of-order facilitator syncs: never clobber an active smell segment.
            if phase in ("waiting", "rest", "idle") and st.phase in ("smell_A", "smell_B"):
                if message:
                    st.last_message = message
                return st.to_public()
            st.phase = phase
            if smell_key:
                st.smell_key = smell_key
            if phase in ("waiting", "rest", "idle") and not (st.phase == "afc" and not st.afc_answered):
                st.participant_recognized = False
                st.recognize_elapsed_s = None
        if message:
            st.last_message = message
        elif phase in ("smell_A", "smell_B"):
            st.last_message = "Smell, then tap when you recognize it."
        elif phase == "rest":
            st.last_message = "Rest — wait for the next smell."
        elif phase == "waiting":
            st.last_message = "Waiting for facilitator…"
        return st.to_public()


def get_state(run_id: str) -> Optional[Dict[str, Any]]:
    with _lock:
        st = _runs.get((run_id or "").strip())
        if not st:
            return None
        return st.to_public()


def participant_recognize(run_id: str) -> Dict[str, Any]:
    with _lock:
        st = _get_or_create_unlocked(run_id)
        if st.phase not in ("smell_A", "smell_B"):
            return {**st.to_public(), "error": "not_in_smell_phase"}
        if st.participant_recognized:
            return st.to_public()
        now_ms = int(time.time() * 1000)
        st.participant_recognized = True
        if st.phase_started_ms:
            st.recognize_elapsed_s = round((now_ms - st.phase_started_ms) / 1000.0, 2)
        target = (st.target_descriptor or "").strip()
        if not target:
            st.last_message = "Session error: facilitator label missing. Tell the experimenter."
            return {**st.to_public(), "error": "missing_target_descriptor"}
        options, correct_idx, meta = build_descriptor_3afc(
            target,
            st.used_distractors,
            _rng,
            st.distractor_tally,
            st.cluster_used_sets,
        )
        st.afc_options = options
        st.afc_option_meta = meta
        st.afc_correct_index = correct_idx
        st.afc_answered = False
        st.phase = "afc"
        st.last_message = "Which option is the smell you recognized?"
        row = {
            "event": "recognize",
            "run_id": st.run_id,
            "participant_id": st.participant_id,
            "trial_index": st.trial_index,
            "smell_key": st.smell_key,
            "target_descriptor": target,
            "navigation_tier": st.navigation_tier,
            "emission_policy": st.emission_policy,
            "recognize_elapsed_s": st.recognize_elapsed_s,
            "ts": now_ms,
        }
        rows_to_log = [row]
        out = st.to_public()
    for row in rows_to_log:
        _append_log(row)
    return out


def participant_afc_choice(run_id: str, choice_index: int, choice_label: str = "") -> Dict[str, Any]:
    with _lock:
        st = _get_or_create_unlocked(run_id)
        if st.phase != "afc":
            return {**st.to_public(), "error": "not_in_afc_phase"}
        if st.afc_answered:
            return st.to_public()
        correct = choice_index == st.afc_correct_index
        if choice_label and 0 <= choice_index < len(st.afc_options):
            if st.afc_options[choice_index] != choice_label:
                correct = st.afc_options[choice_index] == st.target_descriptor
        st.afc_answered = True
        st.phase = "waiting"
        st.last_message = "Thanks — waiting for next smell."
        row = {
            "event": "afc",
            "run_id": st.run_id,
            "participant_id": st.participant_id,
            "trial_index": st.trial_index,
            "smell_key": st.smell_key,
            "target_descriptor": st.target_descriptor,
            "navigation_tier": st.navigation_tier,
            "emission_policy": st.emission_policy,
            "choice_index": choice_index,
            "choice_label": choice_label or (st.afc_options[choice_index] if 0 <= choice_index < len(st.afc_options) else ""),
            "correct_index": st.afc_correct_index,
            "is_correct": correct,
            "options": list(st.afc_options),
            "option_meta": list(st.afc_option_meta),
            "ts": int(time.time() * 1000),
        }
        payload = {**st.to_public(), "afc_correct": correct}
    _append_log(row)
    return payload


def _append_log(row: Dict[str, Any]) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def consume_participant_recognized(run_id: str, smell_key: str) -> Optional[float]:
    """Facilitator polling: returns elapsed seconds if participant recognized this smell_key."""
    with _lock:
        st = _runs.get((run_id or "").strip())
        if not st or not st.participant_recognized:
            return None
        if smell_key and st.smell_key != smell_key:
            return None
        return st.recognize_elapsed_s