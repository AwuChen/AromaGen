from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .schemas import (
    AcceptRequest,
    AcceptResponse,
    ComposeRequest,
    ComposeResponse,
    FeedbackRequest,
    FeedbackResponse,
    LogInteractionRequest,
    LogInteractionResponse,
    ScentItem,
    SimplexAnchor,
    SimplexBlendResponse,
    SimplexInterpolateRequest,
    SimplexPointRequest,
    SimplexPrepareAnchorsRequest,
    DevicePlayItem,
    DevicePlaySequenceRequest,
    PilotParticipantAfcRequest,
    PilotParticipantFacilitatorSync,
    PilotParticipantRunRequest,
    PilotRampEventRequest,
    PilotRecognitionTrial,
    PlaybackDeltaRequest,
    PlaybackExpandRequest,
    PlaybackExpandResponse,
    PlaybackRampRequest,
    PlaybackRampResponse,
    PulseSchedule,
)
from .playback_delta import expand_delta_train
from .pilot_afc_store import clear_afc_log, load_afc_for_chart
from .pilot_participant_hub import (
    consume_participant_recognized,
    facilitator_sync,
    get_state as participant_hub_state,
    participant_afc_choice,
    participant_recognize,
)
from .pilot_recognition_store import append_trial, clear_trials, export_trials_csv, load_trials
from .simplex_triangle import prepare_triangle
from .simplex import (
    DEFAULT_ANCHOR_PRESETS,
    blend_vectors,
    barycentric_from_point,
    load_corpus_vectors,
    nearest_corpus_recipe,
    sequence_to_vector,
    vector_to_sequence,
)
from .settings import settings
from .openai_client import (
    classify_request_with_openai,
    compose_with_ensemble,
    compose_with_openai,
    describe_image,
    refine_with_openai,
    transcribe_audio,
    validate_relevance_with_openai,
)
from .pulse_schedule import (
    AccentRampSpec,
    expand_accent_ramp,
    expand_playback_plan,
    expand_to_pulse_sequence,
    pulse_schedule_summary,
)
from .smell_context import get_state, reset_session, update_from_playback
from .conversation_logger import append_event, new_session_id
from .example_bank import add_example
from .interaction_retrieval import append_local_log
from .cartridge import (
    build_catalog_scents,
    catalog_name_by_slot,
    check_compatibility_warnings,
    filter_catalog_by_max_location,
    get_cartridge_status,
    load_cartridge_config,
    validate_composition,
)
from .descriptor_filter import filter_relevant_scents
from .rag_compose import compose_with_rag_or_llm, rag_compose_stats
from .study_descriptor_recipes import resolve_descriptor_recipe, resolve_many
from .image_gen import (
    build_scene_image_prompt,
    get_generated_image_status,
    schedule_scene_image_generation,
)
from .video_frames import extract_early_video_frame, ffmpeg_available

log = logging.getLogger(__name__)


def _format_pulse_summary(pulse_sequence: List[ScentItem]) -> str:
    """Run-length-encoded, human-readable description of the actual pulse
    train (e.g. "Vanilla x7, Peppermint x1, Vanilla x3, ...") -- the AI can't
    write this into its own justification since the pulse train is computed
    deterministically after the AI call, from `ratio` and `strength`."""
    if not pulse_sequence:
        return ""
    groups: List[str] = []
    current_name = pulse_sequence[0].scent_name
    current_count = 1
    for item in pulse_sequence[1:]:
        if item.scent_name == current_name:
            current_count += 1
        else:
            groups.append(f"{current_name} x{current_count}")
            current_name = item.scent_name
            current_count = 1
    groups.append(f"{current_name} x{current_count}")

    pulse_seconds = pulse_sequence[0].scent_duration
    total_seconds = sum(item.scent_duration for item in pulse_sequence)
    return (
        f"Device playback -- {len(pulse_sequence)} pulses, {pulse_seconds:g}s each, "
        f"{total_seconds:g}s total: " + ", ".join(groups)
    )


def _resolve_pulse_schedule(request_schedule: Optional[PulseSchedule]) -> PulseSchedule:
    if request_schedule in ("even", "front", "back"):
        return request_schedule
    default = settings.pulse_schedule
    if default in ("even", "front", "back"):
        return default  # type: ignore[return-value]
    return "even"


def _validate_and_expand(
    sentence: str,
    scent_sequence: List[ScentItem],
    catalog: Dict[str, Dict[str, Any]],
    justification: str,
    pulse_schedule: PulseSchedule = "even",
) -> Dict[str, Any]:
    """Run the second-layer relevance validator, then expand the surviving
    (validated) odorants into the ratio-weighted pulse train. Falls back to
    the unfiltered sequence if the validator call itself fails, so a
    validator hiccup doesn't take down an otherwise-good composition."""
    candidate_names: List[str] = []
    for item in scent_sequence:
        if item.scent_name not in candidate_names:
            candidate_names.append(item.scent_name)

    if not settings.validation_layer_enabled:
        validated_sequence = scent_sequence
        removed_scents = []
        validation_reasoning = "Validation layer disabled (VALIDATION_LAYER_ENABLED=false)."
    else:
        try:
            validation = validate_relevance_with_openai(sentence, scent_sequence, catalog)
            kept = set(validation.kept_scent_names)
            validated_sequence = [item for item in scent_sequence if item.scent_name in kept] or scent_sequence
            # Derived from kept, not asked of the model separately -- guarantees
            # removed can never disagree with what was actually filtered.
            removed_scents = [name for name in candidate_names if name not in kept]
            validation_reasoning = validation.reasoning
        except Exception as e:
            log.warning("Relevance validation failed (%s); using unfiltered sequence", e)
            validated_sequence = scent_sequence
            removed_scents = []
            validation_reasoning = f"Validation skipped due to an error: {e}"

    compatibility_warnings = check_compatibility_warnings(validated_sequence, catalog)
    pulse_sequence = expand_to_pulse_sequence(
        validated_sequence,
        settings.pulse_seconds,
        settings.pulse_rounds,
        schedule=pulse_schedule,
    )
    pulse_summary = _format_pulse_summary(pulse_sequence)
    sched_line = pulse_schedule_summary(pulse_sequence, pulse_schedule)
    combined_justification = f"{justification}\n\n{pulse_summary}\n{sched_line}" if pulse_summary else justification
    return {
        "validated_sequence": validated_sequence,
        "removed_scents": removed_scents,
        "validation_reasoning": validation_reasoning,
        "compatibility_warnings": compatibility_warnings,
        "pulse_sequence": pulse_sequence,
        "pulse_schedule": pulse_schedule,
        "playback_meta": {"mode": "single_segment", "schedules_used": [pulse_schedule]},
        "justification": combined_justification,
    }


def _cartridge_context() -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]:
    config = load_cartridge_config(settings.cartridge_sets_path)
    catalog = build_catalog_scents(config)
    return config, catalog


def _palette_slots_value(slots: int) -> int:
    return 6 if slots == 6 else 12


def _catalog_for_palette_slots(slots: int) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]:
    config, catalog = _cartridge_context()
    max_loc = _palette_slots_value(slots)
    catalog = filter_catalog_by_max_location(catalog, max_loc)
    return config, catalog


def _simplex_blend_from_weights(
    anchors: List[SimplexAnchor],
    weights: List[float],
    *,
    use_corpus_nearest: bool,
) -> SimplexBlendResponse:
    try:
        _, catalog = _cartridge_context()
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    odorant_names = list(catalog.keys())
    sequences = [anchor.scent_sequence for anchor in anchors]
    for seq in sequences:
        validate_composition(seq, catalog)

    vectors = [sequence_to_vector(seq, odorant_names) for seq in sequences]
    blended = blend_vectors(vectors[0], vectors[1], vectors[2], (weights[0], weights[1], weights[2]))
    corpus = load_corpus_vectors(settings.learned_examples_path, odorant_names)
    corpus_match = nearest_corpus_recipe(blended, corpus) if use_corpus_nearest else None
    corpus_max_distance = 0.35

    if (
        use_corpus_nearest
        and corpus_match
        and corpus_match.get("scent_sequence")
        and float(corpus_match.get("distance", 1.0)) <= corpus_max_distance
    ):
        sequence = corpus_match["scent_sequence"]
        source = "corpus"
    else:
        sequence = vector_to_sequence(blended, pulse_seconds=settings.pulse_seconds)
        source = "blend"

    validate_composition(sequence, catalog)
    compatibility_warnings = check_compatibility_warnings(sequence, catalog)
    pulse_sequence = expand_to_pulse_sequence(sequence, settings.pulse_seconds, settings.pulse_rounds)
    w_sum = sum(weights)
    norm_weights = [w / w_sum for w in weights] if w_sum > 0 else [1 / 3, 1 / 3, 1 / 3]

    return SimplexBlendResponse(
        weights=norm_weights,
        scent_sequence=sequence,
        validated_sequence=sequence,
        pulse_sequence=pulse_sequence,
        vector=blended,
        compatibility_warnings=compatibility_warnings,
        corpus_match=corpus_match,
        source=source,
    )


def load_scents() -> Dict[str, Any]:
    """Return the full (fixed, 12-odorant) scent catalog for AI composition."""
    _, catalog = _cartridge_context()
    return catalog


app = FastAPI(title="AromaGen Scent Composer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

settings.generated_images_dir.mkdir(parents=True, exist_ok=True)
app.mount(
    "/generated_images",
    StaticFiles(directory=str(settings.generated_images_dir)),
    name="generated_images",
)


@app.get("/health")
def health() -> Dict[str, Any]:
    ble_ok = False
    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(f"{settings.ble_backend_url.rstrip('/')}/health")
            ble_ok = resp.status_code == 200
    except Exception:
        ble_ok = False
    logging_configured = bool(
        settings.interaction_log_apps_script_url and settings.interaction_log_token
    )
    payload: Dict[str, Any] = {
        "status": "ok",
        "ble_backend_url": settings.ble_backend_url,
        "ble_backend_reachable": ble_ok,
        "interaction_logging_configured": logging_configured,
        "pulse_seconds": settings.pulse_seconds,
    }
    if logging_configured and settings.interaction_log_sheet_url:
        payload["interaction_log_sheet_url"] = settings.interaction_log_sheet_url
    payload["rag_compose"] = rag_compose_stats()
    return payload


def _scent_items_from_device_play(
    sequence: List[DevicePlayItem],
    catalog: Dict[str, Dict[str, Any]],
) -> List[ScentItem]:
    by_slot = catalog_name_by_slot(catalog)
    items: List[ScentItem] = []
    for item in sequence:
        name = by_slot.get(item.scent_id) or f"slot_{item.scent_id}"
        items.append(ScentItem(scent_name=name, scent_duration=item.duration, ratio=1.0))
    return items


async def _forward_play_scent(item: DevicePlayItem) -> Dict[str, Any]:
    url = f"{settings.ble_backend_url.rstrip('/')}/play_scent"
    # /play_scent returns after the BLE write (pacing is client-side for one-at-a-time pilots).
    timeout = max(15.0, float(item.duration) + 5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, json={"scent_id": item.scent_id, "duration": item.duration})
    if resp.status_code >= 400:
        try:
            detail = resp.json()
        except ValueError:
            detail = resp.text
        raise HTTPException(status_code=resp.status_code, detail=detail)
    try:
        return resp.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="BLE backend returned non-JSON")


@app.post("/device/play_pulse")
async def device_play_pulse(
    item: DevicePlayItem,
    session_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """Play one pulse (real-time orchestration — browser sends pulses one at a time)."""
    try:
        body = await _forward_play_scent(item)
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail=f"BLE backend not reachable at {settings.ble_backend_url}.",
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"BLE backend request failed: {e}")

    if session_id and settings.smell_context_enabled:
        try:
            _, catalog = _cartridge_context()
            log_items = _scent_items_from_device_play([item], catalog)
        except FileNotFoundError:
            log_items = [
                ScentItem(scent_name=f"slot_{item.scent_id}", scent_duration=item.duration, ratio=1.0)
            ]
        state = update_from_playback(
            session_id,
            log_items,
            tau_seconds=settings.smell_decay_tau_seconds,
        )
        body = {**body, "smell_context": state.to_prompt_block()}
    return body


@app.post("/device/warmup")
async def device_warmup() -> Dict[str, Any]:
    """Pre-connect BLE (Wearable scan) so playback starts without ~10s first-pulse lag."""
    url = f"{settings.ble_backend_url.rstrip('/')}/warmup"
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url)
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail=f"BLE backend not reachable at {settings.ble_backend_url}.",
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"BLE warmup failed: {e}")
    try:
        body = resp.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="BLE warmup returned non-JSON")
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=body.get("message") or body)
    if body.get("status") == "error":
        raise HTTPException(status_code=502, detail=body.get("message") or "BLE warmup failed")
    return body


@app.post("/device/play_sequence")
async def device_play_sequence(
    request: DevicePlaySequenceRequest,
    session_id: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """Forward pulse train to the Flask BLE backend (browser only talks to :8000)."""
    url = f"{settings.ble_backend_url.rstrip('/')}/play_sequence"
    payload = {"sequence": [item.model_dump() for item in request.sequence]}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, json=payload)
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail=(
                f"BLE backend not reachable at {settings.ble_backend_url}. "
                "Start it with ./start_ble_backend.sh or the BLE tab from ./start_all.sh."
            ),
        )
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"BLE backend request failed: {e}")

    try:
        body = resp.json()
    except ValueError:
        raise HTTPException(
            status_code=502,
            detail=f"BLE backend returned non-JSON (HTTP {resp.status_code})",
        )
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=body.get("message") or body)
    if body.get("status") == "error":
        raise HTTPException(
            status_code=502,
            detail=body.get("message") or "BLE backend reported playback error",
        )

    if session_id and settings.smell_context_enabled and request.sequence:
        try:
            _, catalog = _cartridge_context()
            log_items = _scent_items_from_device_play(request.sequence, catalog)
        except FileNotFoundError:
            log_items = [
                ScentItem(scent_name=f"slot_{item.scent_id}", scent_duration=item.duration, ratio=1.0)
                for item in request.sequence
            ]
        state = update_from_playback(
            session_id,
            log_items,
            tau_seconds=settings.smell_decay_tau_seconds,
        )
        body = {**body, "smell_context": state.to_prompt_block()}

    return body


@app.delete("/session/{session_id}/smell_context")
def session_smell_context_reset(session_id: str) -> Dict[str, Any]:
    reset_session(session_id)
    return {"success": True, "session_id": session_id}


@app.get("/session/{session_id}/smell_context")
def session_smell_context(session_id: str) -> Dict[str, Any]:
    """Debug/read harness state for temporal sequencing studies."""
    if not settings.smell_context_enabled:
        return {"enabled": False, "smell_context": {}}
    return {"enabled": True, "smell_context": get_state(session_id).to_prompt_block()}


@app.post("/playback/expand", response_model=PlaybackExpandResponse)
def playback_expand(request: PlaybackExpandRequest) -> PlaybackExpandResponse:
    """Build phased pulse trains (Track 1–3) without calling the LLM."""
    pulse_seconds = request.pulse_seconds if request.pulse_seconds is not None else settings.pulse_seconds
    rounds = request.rounds if request.rounds is not None else settings.pulse_rounds
    segment_specs = [(seg.scent_sequence, seg.schedule) for seg in request.segments]
    bridge_seq = request.bridge.scent_sequence if request.bridge else None
    bridge_rounds = request.bridge.rounds if request.bridge else 2
    expanded = expand_playback_plan(
        segment_specs,
        pulse_seconds,
        rounds,
        bridge_sequence=bridge_seq,
        bridge_rounds=bridge_rounds,
        clearance_between_segments_seconds=request.clearance_between_segments_seconds,
    )
    meta = expanded.to_metadata()
    meta["mode"] = "phased"
    summary_sched = expanded.schedules_used[0] if len(expanded.schedules_used) == 1 else "phased"
    session_id = request.session_id or new_session_id()
    return PlaybackExpandResponse(
        pulse_sequence=expanded.pulse_sequence,
        pulse_schedule_summary=pulse_schedule_summary(expanded.pulse_sequence, summary_sched),  # type: ignore[arg-type]
        playback_meta=meta,
        session_id=session_id,
    )


@app.post("/playback/delta", response_model=PlaybackExpandResponse)
def playback_delta(request: PlaybackDeltaRequest) -> PlaybackExpandResponse:
    """State-aware segment: target mix minus session lingering (smell KV-cache B1)."""
    pulse_seconds = request.pulse_seconds if request.pulse_seconds is not None else settings.pulse_seconds
    state = get_state(request.session_id)
    if request.idle_seconds_before > 0 and settings.smell_context_enabled:
        state.apply_decay(request.idle_seconds_before, settings.smell_decay_tau_seconds)
    linger = dict(state.lingering) if settings.smell_context_enabled else {}
    pulses, meta = expand_delta_train(
        request.scent_sequence,
        linger,
        pulse_seconds,
        request.rounds,
        schedule=request.schedule,
        mask=request.mask,
    )
    summary = pulse_schedule_summary(pulses, request.schedule)
    return PlaybackExpandResponse(
        pulse_sequence=pulses,
        pulse_schedule_summary=summary,
        playback_meta=meta,
        session_id=request.session_id,
    )


@app.get("/pilot/descriptor_recipe")
def pilot_descriptor_recipe(target: str = Query(..., min_length=1)) -> Dict[str, Any]:
    """Study descriptor mix — interaction log best-similarity round, else feedback CSV."""
    rec = resolve_descriptor_recipe(target)
    if not rec:
        raise HTTPException(status_code=404, detail=f"No recipe for descriptor {target!r}")
    return rec


@app.get("/pilot/descriptor_recipes")
def pilot_descriptor_recipes(
    targets: str = Query(..., description="Comma-separated study descriptors"),
) -> Dict[str, Any]:
    descriptors = [t.strip() for t in targets.split(",") if t.strip()]
    if not descriptors:
        raise HTTPException(status_code=422, detail="targets is empty")
    return resolve_many(descriptors)


@app.post("/pilot/ramp/event")
def pilot_ramp_event(request: PilotRampEventRequest) -> Dict[str, Any]:
    """Log Track 1 pilot button events (recognize / smell-now) to dialogue JSONL."""
    append_event(
        "pilot_ramp",
        session_id=request.session_id,
        request=request.model_dump(),
        response={"logged": True},
    )
    return {"success": True}


@app.get("/pilot/recognition_times")
def pilot_recognition_times() -> Dict[str, Any]:
    """Chart rows saved under aromagen/data/pilot_recognition_times.jsonl."""
    return {"trials": load_trials()}


@app.post("/pilot/recognition_times")
def pilot_recognition_times_append(trial: PilotRecognitionTrial) -> Dict[str, Any]:
    wrote = append_trial(trial.model_dump())
    return {"success": True, "written": wrote}


@app.delete("/pilot/recognition_times")
def pilot_recognition_times_clear() -> Dict[str, Any]:
    clear_trials()
    return {"success": True}


@app.post("/pilot/participant/facilitator/sync")
def pilot_participant_facilitator_sync(body: PilotParticipantFacilitatorSync) -> Dict[str, Any]:
    """Facilitator UI pushes smell phase / rest for the participant tablet."""
    state = facilitator_sync(
        body.run_id,
        participant_id=body.participant_id,
        trial_index=body.trial_index,
        phase=body.phase,
        smell_key=body.smell_key,
        target_descriptor=body.target_descriptor,
        navigation_tier=body.navigation_tier,
        emission_policy=body.emission_policy,
        message=body.message,
    )
    return {"success": True, "state": state}


@app.get("/pilot/participant/state")
def pilot_participant_state_get(run_id: str = Query(..., min_length=1)) -> Dict[str, Any]:
    state = participant_hub_state(run_id)
    if state is None:
        return {"success": True, "state": None}
    return {"success": True, "state": state}


@app.get("/pilot/participant/recognized")
def pilot_participant_recognized_poll(
    run_id: str = Query(..., min_length=1),
    smell_key: str = Query(..., pattern="^[AB]$"),
) -> Dict[str, Any]:
    elapsed = consume_participant_recognized(run_id, smell_key)
    return {"recognized": elapsed is not None, "elapsed_s": elapsed}


@app.post("/pilot/participant/recognize")
def pilot_participant_recognize_post(body: PilotParticipantRunRequest) -> Dict[str, Any]:
    state = participant_recognize(body.run_id)
    return {"success": True, "state": state}


@app.post("/pilot/participant/afc")
def pilot_participant_afc_post(body: PilotParticipantAfcRequest) -> Dict[str, Any]:
    state = participant_afc_choice(body.run_id, body.choice_index, body.choice_label)
    return {"success": True, **state}


@app.get("/pilot/afc_accuracy")
def pilot_afc_accuracy() -> Dict[str, Any]:
    """3-AFC correctness rows for facilitator accuracy chart."""
    return {"events": load_afc_for_chart()}


@app.delete("/pilot/afc_accuracy")
def pilot_afc_accuracy_clear() -> Dict[str, Any]:
    clear_afc_log()
    return {"success": True}


@app.get("/pilot/recognition_times/export.csv")
def pilot_recognition_times_export_csv() -> PlainTextResponse:
    """Download recognition times as CSV (Excel-friendly UTF-8 BOM)."""
    body = export_trials_csv()
    headers = {
        "Content-Disposition": 'attachment; filename="pilot_recognition_times.csv"',
    }
    return PlainTextResponse(content=body, media_type="text/csv; charset=utf-8", headers=headers)


@app.post("/playback/ramp", response_model=PlaybackRampResponse)
def playback_ramp(request: PlaybackRampRequest) -> PlaybackRampResponse:
    """Noise/base hold then linear accent ramp (time-to-recognition pilot)."""
    pulse_seconds = request.pulse_seconds if request.pulse_seconds is not None else settings.pulse_seconds
    spec = AccentRampSpec(
        hold_pulses=request.hold_pulses,
        ramp_pulses=request.ramp_pulses,
        tail_pulses=request.tail_pulses,
        final_accent_fraction=request.final_accent_fraction,
        accent_name=request.accent_name,
    )
    try:
        expanded, meta = expand_accent_ramp(request.base_sequence, spec, pulse_seconds)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    session_id = request.session_id or new_session_id()
    return PlaybackRampResponse(
        pulse_sequence=expanded.pulse_sequence,
        pulse_schedule_summary=pulse_schedule_summary(expanded.pulse_sequence, "accent_ramp"),
        playback_meta=meta,
        session_id=session_id,
    )


@app.get("/cartridge/status")
def cartridge_status() -> Dict[str, Any]:
    try:
        config, catalog = _cartridge_context()
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    status = get_cartridge_status(config)
    return {
        **status,
        "active_scents": catalog,
    }


@app.get("/cartridge/active")
def cartridge_active(palette_slots: int = Query(default=12, ge=6, le=12)) -> Dict[str, Any]:
    """Active odorant catalog with slot locations (palette_slots 6 or 12 for playback)."""
    try:
        config, catalog = _catalog_for_palette_slots(palette_slots)
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    status = get_cartridge_status(config)
    status["odorant_count"] = len(catalog)
    status["palette_slots"] = _palette_slots_value(palette_slots)
    return {
        "status": status,
        "scents": catalog,
        "palette_slots": _palette_slots_value(palette_slots),
    }


@app.get("/simplex/presets")
def simplex_presets() -> Dict[str, Any]:
    """Fixed token-labeled anchor recipes for offline triangle navigation."""
    anchors: List[Dict[str, Any]] = []
    for preset in DEFAULT_ANCHOR_PRESETS:
        sequence = [ScentItem(**item) for item in preset["scent_sequence"]]
        pulse = expand_to_pulse_sequence(sequence, settings.pulse_seconds, settings.pulse_rounds)
        anchors.append(
            {
                **preset,
                "scent_sequence": [item.model_dump() for item in sequence],
                "pulse_sequence": [item.model_dump() for item in pulse],
            }
        )
    return {"anchors": anchors}


@app.post("/simplex/interpolate", response_model=SimplexBlendResponse)
def simplex_interpolate(request: SimplexInterpolateRequest) -> SimplexBlendResponse:
    try:
        return _simplex_blend_from_weights(
            request.anchors,
            request.weights,
            use_corpus_nearest=request.use_corpus_nearest,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/simplex/from_point", response_model=SimplexBlendResponse)
def simplex_from_point(request: SimplexPointRequest) -> SimplexBlendResponse:
    """Map a click in normalized triangle space to barycentric weights, then blend."""
    # UI uses A top, B bottom-left, C bottom-right in unit coordinates.
    ax, ay = 0.5, math.sqrt(3) / 2
    bx, by = 0.0, 0.0
    cx, cy = 1.0, 0.0
    weights = barycentric_from_point(
        request.point_x,
        request.point_y,
        ax,
        ay,
        bx,
        by,
        cx,
        cy,
    )
    try:
        return _simplex_blend_from_weights(
            request.anchors,
            list(weights),
            use_corpus_nearest=request.use_corpus_nearest,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/simplex/prepare_anchors")
def simplex_prepare_anchors(request: SimplexPrepareAnchorsRequest) -> Dict[str, Any]:
    """Compose three diverse anchor blends for a target smell phrase (3 LLM calls)."""
    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured")
    try:
        config, catalog = _cartridge_context()
        cartridge_status = get_cartridge_status(config)
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    target = request.target.strip()
    corner_specs = [
        ("A", "bright citrus, herbal, or airy facets"),
        ("B", "sweet, gourmand, powdery, or comforting facets"),
        ("C", "woody, resinous, smoky, or dry facets"),
    ]
    anchors: List[Dict[str, Any]] = []
    for token, facet in corner_specs:
        sentence = (
            f"{target} — emphasize {facet}. "
            "This is one corner anchor in a 3-point smell navigation triangle; "
            "make it clearly distinct from the other corners while still evoking the target."
        )
        narrowed = filter_relevant_scents(sentence, catalog, settings.descriptor_filter_top_k)
        result = compose_with_openai(sentence, narrowed, cartridge_status)
        validate_composition(result.scent_sequence, catalog)
        extra = _validate_and_expand(sentence, result.scent_sequence, narrowed, result.justification)
        anchors.append(
            {
                "token": token,
                "label": f"Token {token}",
                "scent_sequence": [item.model_dump() for item in extra["validated_sequence"]],
                "pulse_sequence": [item.model_dump() for item in extra["pulse_sequence"]],
                "justification": extra["justification"],
            }
        )
    return {"target": target, "anchors": anchors}


@app.post("/simplex/prepare_triangle")
def simplex_prepare_triangle(request: SimplexPrepareAnchorsRequest) -> Dict[str, Any]:
    """RAG-informed center + three spread corners pushed from that center."""
    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured")
    try:
        config, catalog = _cartridge_context()
        cartridge_status = get_cartridge_status(config)
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    try:
        return prepare_triangle(
            request.target,
            catalog,
            cartridge_status,
            corner_mode=request.corner_mode,
            neutral_labels=request.neutral_labels,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        log.error("prepare_triangle failed for target=%r: %s", request.target, e, exc_info=True)
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/compose", response_model=ComposeResponse)
def compose(request: ComposeRequest) -> ComposeResponse:
    try:
        config, catalog = _catalog_for_palette_slots(request.palette_slots)
        cartridge_status = get_cartridge_status(config)
        cartridge_status["odorant_count"] = len(catalog)
        cartridge_status["palette_slots"] = request.palette_slots
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured")

    try:
        narrowed_catalog = filter_relevant_scents(
            request.sentence, catalog, settings.descriptor_filter_top_k
        )

        session_id = new_session_id()
        image_prompt: Optional[str] = None
        generated_image_url: Optional[str] = None
        image_status = "skipped"
        if request.include_generated_image and settings.image_gen_enabled:
            image_prompt = build_scene_image_prompt(request.sentence)
            schedule_scene_image_generation(request.sentence, session_id)
            image_status = "pending"

        result, rag_metadata = compose_with_rag_or_llm(
            request.sentence,
            catalog,
            narrowed_catalog,
            cartridge_status,
        )

        validate_composition(result.scent_sequence, narrowed_catalog)
        schedule = _resolve_pulse_schedule(request.pulse_schedule)
        extra = _validate_and_expand(
            request.sentence, result.scent_sequence, narrowed_catalog, result.justification, schedule
        )
        output = result.model_copy(
            update={
                "session_id": session_id,
                "generated_image_url": generated_image_url,
                "generated_image_prompt": image_prompt,
                "generated_image_status": image_status,
                "rag_metadata": rag_metadata,
                **extra,
            }
        )
        append_event(
            "compose",
            session_id=session_id,
            human_input=request.sentence,
            request=request.model_dump(),
            response=output.model_dump(),
        )
        return output
    except Exception as e:
        log.error("compose failed for sentence=%r: %s", request.sentence, e, exc_info=True)
        raise HTTPException(status_code=422, detail=str(e))


@app.get("/generated_image/{session_id}")
def generated_image_status(session_id: str) -> Dict[str, Any]:
    """Poll async scene image generation started by POST /compose."""
    return get_generated_image_status(session_id)


@app.post("/feedback", response_model=FeedbackResponse)
def feedback(request: FeedbackRequest) -> FeedbackResponse:
    try:
        config, catalog = _catalog_for_palette_slots(request.palette_slots)
        cartridge_status = get_cartridge_status(config)
        cartridge_status["odorant_count"] = len(catalog)
        cartridge_status["palette_slots"] = request.palette_slots
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured")

    try:
        relevance_text = f"{request.original_sentence} {request.latest_feedback}"
        narrowed_catalog = filter_relevant_scents(
            relevance_text, catalog, settings.descriptor_filter_top_k
        )
        # Keep whatever is already in the sequence being revised in scope, even if the
        # re-narrowing for this round wouldn't have picked it -- otherwise a revision could
        # involuntarily drop a scent the user already accepted just because the filter's
        # relevance ranking shifted between rounds.
        current_sequence = (
            request.prior_rounds[-1].resulting_sequence
            if request.prior_rounds
            else request.original_sequence
        )
        for item in current_sequence:
            if item.scent_name in catalog and item.scent_name not in narrowed_catalog:
                narrowed_catalog[item.scent_name] = catalog[item.scent_name]
        result = refine_with_openai(request, narrowed_catalog, cartridge_status)
        validate_composition(result.scent_sequence, narrowed_catalog)
        session_id = request.session_id or new_session_id()
        relevance_sentence = f"{request.original_sentence} {request.latest_feedback}"
        schedule = _resolve_pulse_schedule(request.pulse_schedule)
        extra = _validate_and_expand(
            relevance_sentence, result.scent_sequence, narrowed_catalog, result.justification, schedule
        )
        output = result.model_copy(update={"session_id": session_id, **extra})
        append_event(
            "feedback",
            session_id=session_id,
            human_input=request.latest_feedback,
            request=request.model_dump(),
            response=output.model_dump(),
        )
        return output
    except Exception as e:
        log.error("feedback failed for feedback=%r: %s", request.latest_feedback, e, exc_info=True)
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/accept", response_model=AcceptResponse)
def accept(request: AcceptRequest) -> AcceptResponse:
    try:
        record = add_example(
            sentence=request.original_sentence,
            scent_sequence=request.final_sequence,
            feedback_rounds=request.feedback_rounds,
            rating=request.rating,
        )
        session_id = request.session_id or new_session_id()
        output = AcceptResponse(
            example_id=record["id"],
            session_id=session_id,
        )
        append_event(
            "accept",
            session_id=session_id,
            human_input=request.original_sentence,
            request=request.model_dump(),
            response=output.model_dump(),
        )
        return output
    except Exception as e:
        log.error("accept failed for sentence=%r: %s", request.original_sentence, e, exc_info=True)
        raise HTTPException(status_code=422, detail=str(e))


@app.post("/log_interaction", response_model=LogInteractionResponse)
async def log_interaction(request: LogInteractionRequest) -> LogInteractionResponse:
    if not settings.interaction_log_apps_script_url or not settings.interaction_log_token:
        raise HTTPException(status_code=503, detail="Interaction logging is not configured")
    payload = {
        "token": settings.interaction_log_token,
        "target_smell": request.target_smell,
        "aromagen_ratio": request.aromagen_ratio,
        "similarity": request.similarity,
        "feedback": request.feedback,
        "session_id": request.session_id or "",
    }
    # Dual-write: local copy is the fast read-path retrieval index used by
    # compose_with_openai (see interaction_retrieval.py); the Apps Script
    # Sheet below stays the human-facing copy. Local write is best-effort and
    # never blocks/fails this request on its own.
    append_local_log({k: v for k, v in payload.items() if k != "token"})
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client:
            resp = await client.post(settings.interaction_log_apps_script_url, json=payload)
        resp.raise_for_status()
        body = resp.json()
        if body.get("status") != "ok":
            raise ValueError(f"Apps Script returned: {body}")
    except Exception as e:
        log.error("log_interaction failed: %s", e, exc_info=True)
        raise HTTPException(status_code=502, detail=f"Failed to log interaction: {e}")
    return LogInteractionResponse()


@app.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    session_id: Optional[str] = Form(None),
) -> Dict[str, str]:
    """Transcribe audio using OpenAI Whisper."""
    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured")
    if not audio.content_type or not audio.content_type.startswith("audio/"):
        raise HTTPException(status_code=400, detail="Expected an audio file")
    try:
        content = await audio.read()
        text = transcribe_audio(content, audio.filename or "audio.webm")
        append_event(
            "transcribe",
            session_id=session_id,
            human_input=text,
            request={"filename": audio.filename, "content_type": audio.content_type},
            response={"text": text},
        )
        return {"text": text}
    except Exception as e:
        log.error("transcribe failed: %s", e, exc_info=True)
        raise HTTPException(status_code=422, detail=str(e))


ALLOWED_IMAGE_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/heic",
    "image/heif",
    "image/jpg",
}


@app.post("/describe_image")
async def describe_image_route(
    image: UploadFile = File(...),
    session_id: Optional[str] = Form(None),
) -> Dict[str, str]:
    """Describe an uploaded image for scent composition."""
    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured")
    if not image.content_type or image.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="Expected a JPEG, PNG, WebP, or GIF image")
    try:
        content = await image.read()
        text = describe_image(content, image.content_type)
        append_event(
            "describe_image",
            session_id=session_id,
            human_input=text,
            request={"filename": image.filename, "content_type": image.content_type},
            response={"text": text},
        )
        return {"text": text}
    except Exception as e:
        log.error("describe_image failed: %s", e, exc_info=True)
        raise HTTPException(status_code=422, detail=str(e))


ALLOWED_VIDEO_TYPES = {
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "video/x-m4v",
    "video/mpeg",
}


@app.get("/video/support")
def video_support() -> Dict[str, Any]:
    return {"ffmpeg_available": ffmpeg_available()}


@app.post("/describe_video")
async def describe_video_route(
    video: UploadFile = File(...),
    session_id: Optional[str] = Form(None),
) -> Dict[str, Any]:
    """Extract a mid-clip frame from a short video, then run vision smell analysis."""
    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY not configured")
    if not video.content_type or video.content_type not in ALLOWED_VIDEO_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Expected MP4, WebM, or QuickTime video",
        )
    try:
        content = await video.read()
        frame_bytes, frame_mime, sample_time = extract_early_video_frame(
            content, video.filename or "clip.mp4"
        )
        text = describe_image(frame_bytes, frame_mime)
        append_event(
            "describe_video",
            session_id=session_id,
            human_input=text,
            request={
                "filename": video.filename,
                "content_type": video.content_type,
                "frame_sample_time_sec": sample_time,
            },
            response={"text": text},
        )
        return {
            "text": text,
            "frame_sample_time_sec": sample_time,
            "frame_content_type": frame_mime,
        }
    except RuntimeError as e:
        raise HTTPException(status_code=501, detail=str(e)) from e
    except Exception as e:
        log.error("describe_video failed: %s", e, exc_info=True)
        raise HTTPException(status_code=422, detail=str(e)) from e
