import numpy as np
import pytest

from courtlab_data.features import SCHEMA, features
from courtlab_data.preprocessing import normalise, resample
from courtlab_data.references import balanced, build, eligible, evaluate, verify_profile
from app.core.config import Settings
from app.schemas.reference_profile import ReferenceProfile
from tests.phase_fixtures import clip

KEY = ("foreflat", "right", "side", "fixed_full_body")


@pytest.mark.parametrize("width,height", [(800, 600), (600, 800), (1920, 1080)])
def test_normalisation(width, height):
    source, rec = clip(width=width, height=height, motion=lambda t: 0.5)
    seq = normalise(source, rec.summary.reliability)
    np.testing.assert_allclose(seq["xy"][0, 16], [0.5, -0.25], atol=1e-8)
    np.testing.assert_allclose(seq["xy"][:, [23, 24]].mean(axis=1), 0, atol=1e-8)
    fixed = resample(seq)
    assert fixed["xy"].shape == (32, 33, 2)
    assert fixed["confidence"].shape == (32, 33)
    assert np.isnan(fixed["xy"][:, 0]).all() and not fixed["mask"][:, 0].any()


def test_missing_support():
    src, rec = clip(weak=[0])
    src.frames[1].landmarks = [p for p in src.frames[1].landmarks if p.landmark_id != 23]
    seq = normalise(src, rec.summary.reliability)
    assert not seq["mask"][0, 16] and not seq["mask"][1].any()


def test_irregular_gap():
    src, rec = clip(times=[0, 40, 100, 200, 400], missing=[1, 3], motion=lambda t: t/1000)
    seq = normalise(src, rec.summary.reliability)
    fixed = resample(seq, 9, 150)
    assert fixed["interpolated"][1, 16] and fixed["xy"][1, 16, 0] == pytest.approx(0.05)
    assert not fixed["mask"][3:8, 16].any() and np.isnan(fixed["xy"][4, 16]).all()
    assert fixed["mask"][-1, 16]
    seq["times"][1] = 0
    with pytest.raises(ValueError):
        resample(seq)


def test_stroke_independent_schema():
    src, rec = clip(motion=lambda t: t/2000)
    seq = normalise(src, rec.summary.reliability)
    v = features(seq, rec, 150)
    assert len(v) == len(set(SCHEMA)) == 44
    assert v[SCHEMA.index("right_speed_median")] == pytest.approx(0.5)
    assert not any(key in name for key in ("stroke", "expert", "filename", "participant", "split", "url")
                   for name in SCHEMA)
    seq["xy"][:, 16] = np.nan
    v = features(seq, rec, 150)
    assert np.isnan(v[SCHEMA.index("right_speed_median")]) and not np.isinf(v).any()
    seq["times"][0] = np.inf
    with pytest.raises(ValueError):
        features(seq, rec, 150)


def test_participant_balance():
    samples = [("a", 100, 1, 1)] * 20 + [("b", 20, 1, 1), ("c", 10, 1, 1)]
    stats = balanced(samples)
    assert stats["median"] == 20 and stats["mad"] == 10
    assert stats["iqr"] == 45 and stats["recordings"] == 22 and stats["participants"] == 3


def test_eligibility():
    row = dict(recording_id="clip", expertise="expert", original_label="foreflat", checksum="abc")
    reviews = {"clip": dict(handedness="right", camera="side", conditions="fixed_full_body",
                            confirmed=True, evidence="review", checksum="abc")}
    assert eligible(row, "train", reviews) == KEY
    assert eligible(row, "test", reviews) is None
    assert eligible(row, "train", {}) is None
    assert eligible(row | {"checksum": "new"}, "train", reviews) is None
    assert eligible(row | {"expertise": "beginner"}, "train", reviews) is None
    assert eligible(row | {"expertise": "beginner"}, "validation", reviews) == KEY
    assert eligible(row | {"original_label": "backhand"}, "train", reviews) is None
    assert eligible(row | {"original_label": "foreopen"}, "train", reviews) != KEY


@pytest.fixture
def cohort():
    settings = Settings(_env_file=None)
    ev = evaluate(*clip(), "right", settings)
    rows = []
    for i in range(6):
        sample = ev.model_copy(deep=True)
        next(f for f in sample.results if f.rule_id == "UB01").observed_value = 90.0+i
        rows.append((str(i), sample))
    return settings.scoring_policy, rows, {"UB01": dict(unit="degrees", value=0.1, evidence="synthetic test")}


def test_insufficient(cohort):
    policy, rows, res = cohort
    for subset in ([], rows[:4], rows[:1]*6):
        profile, report = build(KEY, subset, policy, res)
        assert profile is None and report["UB01"]["reason"] == "insufficient_support"
    assert build(KEY, rows, policy, {})[0] is None
    assert build(KEY, rows, policy, {"UB01": dict(unit="degrees", value=20, evidence="test")})[0] is None


def test_profile_scoring_contract(cohort):
    policy, rows, res = cohort
    profile, report = build(KEY, rows[:5], policy, res)
    assert ReferenceProfile.model_validate_json(profile.model_dump_json(), strict=True) == profile
    assert profile.validation == "experimental" and not profile.coach_reviewed
    assert profile.source_type == "research_dataset" and profile.metrics[0].median == 92
    assert profile.metrics[0].sample_count == 5 and report["UB01"]["participants"] == 5
    result = verify_profile(profile, KEY, report, rows[:5], rows[5:], policy)
    assert result["withheld"] == 1 and result["median"] is None
    with pytest.raises(ValueError, match="overlap"):
        verify_profile(profile, KEY, report, rows, rows[:1], policy)
    with pytest.raises(ValueError, match="Incompatible"):
        verify_profile(profile.model_copy(update={"camera": "rear"}), KEY, report, rows, [], policy)
