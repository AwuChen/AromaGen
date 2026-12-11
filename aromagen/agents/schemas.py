from __future__ import annotations

import logging
from typing import Any, Dict, List, Literal, Optional

PulseSchedule = Literal["even", "front", "back"]
from pydantic import BaseModel, Field, ValidationError, field_validator

from .settings import settings

log = logging.getLogger(__name__)

SCENT_DURATION_MAX = settings.scent_duration_max


class ComposeRequest(BaseModel):
    sentence: str = Field(min_length=1)
    pulse_schedule: Optional[PulseSchedule] = None
    include_generated_image: bool = True
    palette_slots: Literal[6, 12] = 12


def scent_name_literal(choices: list[str]):
    # Utility to create a Literal type dynamically for static tooling awareness isn't possible at runtime,
    # but we keep this for clarity; we will validate via enum in OpenAI schema and Pydantic validator.
    return Literal[tuple(choices)]  # type: ignore[misc]


class ScentItem(BaseModel):
    scent_name: str
    scent_duration: float = Field(gt=0, le=SCENT_DURATION_MAX)
    ratio: float = Field(default=1.0, gt=0, le=1)


class ComposeResponse(BaseModel):
    scent_sequence: List[ScentItem]
    justification: str
    validated_sequence: List[ScentItem] = []
    removed_scents: List[str] = []
    validation_reasoning: str = ""
    compatibility_warnings: List[str] = []
    pulse_sequence: List[ScentItem] = []
    pulse_schedule: PulseSchedule = "even"
    playback_meta: Dict[str, Any] = {}
    request_category: str = ""
    ensemble_stability: Optional[Dict[str, Any]] = None
    generated_image_url: Optional[str] = None
    generated_image_prompt: Optional[str] = None
    generated_image_status: Optional[str] = None
    rag_metadata: Optional[Dict[str, Any]] = None
    session_id: str = ""


class FeedbackRound(BaseModel):
    feedback_text: str
    changes_made: str
    resulting_sequence: List[ScentItem]


class FeedbackRequest(BaseModel):
    original_sentence: str = Field(min_length=1)
    original_sequence: List[ScentItem]
    prior_rounds: List[FeedbackRound] = []
    latest_feedback: str = Field(min_length=1)
    session_id: Optional[str] = None
    pulse_schedule: Optional[PulseSchedule] = None
    palette_slots: Literal[6, 12] = 12


class FeedbackResponse(BaseModel):
    scent_sequence: List[ScentItem]
    justification: str
    changes_made: str
    validated_sequence: List[ScentItem] = []
    removed_scents: List[str] = []
    validation_reasoning: str = ""
    compatibility_warnings: List[str] = []
    pulse_sequence: List[ScentItem] = []
    pulse_schedule: PulseSchedule = "even"
    playback_meta: Dict[str, Any] = {}
    session_id: str = ""


class PlaybackSegmentSpec(BaseModel):
    scent_sequence: List[ScentItem] = Field(min_length=1)
    schedule: PulseSchedule = "even"


class BridgeSpec(BaseModel):
    scent_sequence: List[ScentItem] = Field(min_length=1)
    rounds: int = Field(default=2, ge=1, le=32)


class PlaybackExpandRequest(BaseModel):
    segments: List[PlaybackSegmentSpec] = Field(min_length=1, max_length=8)
    bridge: Optional[BridgeSpec] = None
    clearance_between_segments_seconds: float = Field(default=0.0, ge=0.0, le=120.0)
    pulse_seconds: Optional[float] = Field(default=None, gt=0, le=60)
    rounds: Optional[int] = Field(default=None, ge=1, le=64)
    session_id: Optional[str] = None


class PlaybackExpandResponse(BaseModel):
    pulse_sequence: List[ScentItem]
    pulse_schedule_summary: str = ""
    playback_meta: Dict[str, Any] = {}
    session_id: str = ""


class PlaybackDeltaRequest(BaseModel):
    """B1 KV-cache: gap pulses from target recipe minus session lingering vector."""

    session_id: str = Field(min_length=1)
    scent_sequence: List[ScentItem] = Field(min_length=1)
    schedule: PulseSchedule = "front"
    rounds: int = Field(default=7, ge=1, le=64)
    pulse_seconds: Optional[float] = Field(default=None, gt=0, le=60)
    idle_seconds_before: float = Field(
        default=0.0,
        ge=0.0,
        le=120.0,
        description="Apply harness decay before gap (e.g. inter-segment clearance)",
    )
    mask: bool = Field(
        default=False,
        description="Prepend a short Benz Sal cover when linger exceeds target B, then the gap train",
    )


class PlaybackRampRequest(BaseModel):
    """Track 1 pilot: noise/base hold, then ramp one accent (e.g. Lavender) by pulse fraction."""

    base_sequence: List[ScentItem] = Field(min_length=1)
    accent_name: str = Field(min_length=1)
    hold_pulses: int = Field(default=12, ge=0, le=256)
    ramp_pulses: int = Field(default=16, ge=1, le=256)
    tail_pulses: int = Field(default=8, ge=0, le=256)
    final_accent_fraction: float = Field(default=0.45, gt=0.0, le=1.0)
    pulse_seconds: Optional[float] = Field(default=None, gt=0, le=60)
    session_id: Optional[str] = None


class PlaybackRampResponse(BaseModel):
    pulse_sequence: List[ScentItem]
    pulse_schedule_summary: str = ""
    playback_meta: Dict[str, Any] = {}
    session_id: str = ""


class AcceptRequest(BaseModel):
    original_sentence: str = Field(min_length=1)
    final_sequence: List[ScentItem]
    feedback_rounds: List[FeedbackRound] = []
    session_id: Optional[str] = None
    rating: Optional[int] = Field(default=None, ge=1, le=5)


class ValidationResponse(BaseModel):
    # Only kept_scent_names is asked of the model -- removed is derived in code
    # as the complement, so the model can't produce a self-contradictory
    # response where the same name appears in both lists.
    kept_scent_names: List[str] = Field(min_length=1)
    reasoning: str


class ClassificationResponse(BaseModel):
    category: Literal["concrete", "abstract"]


class EnsembleValidationResponse(BaseModel):
    # Unlike ValidationResponse, an empty list is a legitimate outcome here --
    # the strong-consensus set may already fully cover the target, in which
    # case every moderate/weak candidate is correctly rejected.
    kept_scent_names: List[str] = []
    reasoning: str


class AcceptResponse(BaseModel):
    success: bool = True
    example_id: str
    session_id: str = ""
    message: str = "Composition saved for future learning"


class LogInteractionRequest(BaseModel):
    target_smell: str = Field(min_length=1)
    aromagen_ratio: str = Field(min_length=1)
    similarity: int = Field(ge=1, le=7)
    feedback: str = ""
    session_id: Optional[str] = None


class LogInteractionResponse(BaseModel):
    success: bool = True


class SimplexAnchor(BaseModel):
    token: str = Field(min_length=1, max_length=8)
    label: str = ""
    scent_sequence: List[ScentItem] = Field(min_length=1)


class SimplexInterpolateRequest(BaseModel):
    anchors: List[SimplexAnchor] = Field(min_length=3, max_length=3)
    weights: List[float] = Field(min_length=3, max_length=3)
    use_corpus_nearest: bool = False


class SimplexPointRequest(BaseModel):
    anchors: List[SimplexAnchor] = Field(min_length=3, max_length=3)
    point_x: float
    point_y: float
    use_corpus_nearest: bool = False


class SimplexPrepareAnchorsRequest(BaseModel):
    target: str = Field(min_length=1)
    corner_mode: Literal["preset", "cluster", "llm"] = "preset"
    neutral_labels: bool = False


class TriangleDirectionItem(BaseModel):
    short_label: str = Field(min_length=1, max_length=48)
    facet: str = Field(min_length=1)


class TriangleDirectionPlan(BaseModel):
    directions: List[TriangleDirectionItem] = Field(min_length=3, max_length=3)


class DevicePlayItem(BaseModel):
    scent_id: int = Field(ge=1, le=12)
    duration: float = Field(gt=0, le=60)


class DevicePlaySequenceRequest(BaseModel):
    sequence: List[DevicePlayItem] = Field(min_length=1)


class PilotRampEventRequest(BaseModel):
    session_id: str = Field(min_length=1)
    event: Literal["trial_start", "trigger_lavender", "recognize", "trial_stop"]
    pulse_index: int = Field(default=-1, ge=-1)
    elapsed_ms: float = Field(default=0.0, ge=0)
    accent_fraction: Optional[float] = None
    note: str = ""


class PilotParticipantFacilitatorSync(BaseModel):
    run_id: str = Field(min_length=1)
    participant_id: str = ""
    trial_index: int = Field(default=-1, ge=-1)
    phase: Literal["waiting", "smell_A", "smell_B", "afc", "rest", "idle"] = "waiting"
    smell_key: Literal["", "A", "B"] = ""
    target_descriptor: str = ""
    navigation_tier: Literal["", "intra", "adjacent", "distant"] = ""
    emission_policy: Literal["", "independent", "kv_cache", "kv_mask"] = ""
    message: str = ""


class PilotParticipantRunRequest(BaseModel):
    run_id: str = Field(min_length=1)


class PilotParticipantAfcRequest(BaseModel):
    run_id: str = Field(min_length=1)
    choice_index: int = Field(ge=0, le=2)
    choice_label: str = ""


class PilotRecognitionTrial(BaseModel):
    """One finished A→B recognition time, used to rebuild the condition chart."""

    tier: Literal["intra", "adjacent", "distant"]
    policy: Literal["independent", "kv_cache", "kv_mask"] = "independent"
    preset: str = ""
    tA_s: float = Field(ge=0)
    tB_s: float = Field(ge=0)
    ts: int = Field(ge=0)
    # User-study export fields (optional)
    participant_id: str = ""
    run_id: str = ""
    trial_index: Optional[int] = None
    descriptor_a: str = ""
    descriptor_b: str = ""
    rest_before_s: Optional[float] = None
    clearance_s: Optional[float] = None
    mask_agent: str = ""
    session_id: str = ""


class SimplexBlendResponse(BaseModel):
    weights: List[float]
    scent_sequence: List[ScentItem]
    validated_sequence: List[ScentItem] = []
    pulse_sequence: List[ScentItem] = []
    vector: Dict[str, float] = {}
    compatibility_warnings: List[str] = []
    corpus_match: Optional[Dict[str, Any]] = None
    source: Literal["blend", "corpus"] = "blend"

