from .playback_delta import expand_delta_train, gap_scent_sequence
from .schemas import ScentItem


def test_gap_subtracts_linger():
    target = [
        ScentItem(scent_name="Lavender + Rose", ratio=0.7, scent_duration=1.0),
        ScentItem(scent_name="Benz Sal", ratio=0.3, scent_duration=1.0),
    ]
    linger = {"Lavender + Rose": 0.5, "Benz Sal": 0.5}
    gap_seq, meta = gap_scent_sequence(target, linger)
    assert meta["gap_vector"]["Lavender + Rose"] > meta["gap_vector"].get("Benz Sal", 0.0)
    assert sum(item.ratio for item in gap_seq) == 1.0


def test_gap_empty_target_top_up():
    target = [ScentItem(scent_name="Orange + Lemon", ratio=1.0, scent_duration=1.0)]
    linger = {"Orange + Lemon": 0.99, "Benz Sal": 0.01}
    gap_seq, meta = gap_scent_sequence(target, linger)
    assert meta["top_up"] is True
    assert len(gap_seq) >= 1


def test_mask_prefixes_cover_then_gap():
    target = [
        ScentItem(scent_name="Lavender + Rose", ratio=0.5, scent_duration=1.0),
        ScentItem(scent_name="Sandalwood", ratio=0.5, scent_duration=1.0),
    ]
    linger = {"Isovaleric acid": 0.7, "Cognac": 0.3}
    pulses, meta = expand_delta_train(
        target, linger, pulse_seconds=0.5, rounds=4, schedule="front", mask=True
    )
    assert meta["mode"] == "delta_mask"
    assert pulses[0].scent_name == "Benz Sal"
    assert any(p.scent_name != "Benz Sal" for p in pulses)


def test_mask_skips_when_residual_is_the_cover():
    target = [ScentItem(scent_name="Orange + Lemon", ratio=1.0, scent_duration=1.0)]
    linger = {"Benz Sal": 1.0}
    pulses, meta = expand_delta_train(
        target, linger, pulse_seconds=0.5, rounds=3, schedule="front", mask=True
    )
    assert all(p.scent_name != "Benz Sal" for p in pulses)
    assert "cover note" in meta["mask_note"]


def test_expand_delta_produces_pulses():
    target = [
        ScentItem(scent_name="Lavender + Rose", ratio=0.6, scent_duration=1.0),
        ScentItem(scent_name="Vanilla Sugar + Almond Extract", ratio=0.4, scent_duration=1.0),
    ]
    pulses, meta = expand_delta_train(target, {}, pulse_seconds=0.5, rounds=4, schedule="front")
    assert meta["mode"] == "delta"
    assert len(pulses) >= 4