import badlands_study as study
import numpy as np
import pandas as pd
import pytest
from badlands_fsm import prepare_run


def test_screening_and_stratified_sampling():
    bounds = {"rain": (0.5, 1.5), "marine": (0.8, 2.0)}
    screen = study.design(bounds, study.SCREEN, 0, 1)
    assert len(screen) == 5
    assert all(sum(case[k] != 1 for k in bounds) == 1 for case in screen[1:])
    cases = study.design(bounds, study.SAMPLE, 8, 7)
    assert cases == study.design(bounds, study.SAMPLE, 8, 7)
    for k, (lo, hi) in bounds.items():
        assert sorted(int(8 * (c[k] - lo) / (hi - lo)) for c in cases[1:]) == list(
            range(8)
        )


def test_study_retry_preserves_final_cases(tmp_path, monkeypatch):
    base = tmp_path / "base"
    prepare_run(base, {"nx": 5, "ny": 5})
    original = (base / "model.xml").read_bytes()
    path = study.create_study(
        tmp_path / "studies",
        base,
        {"rain": (0.5, 1.5)},
        study.SCREEN,
        0,
        42,
        {"backend": "python", "python": "unused"},
        False,
    )
    attempts = []

    def solver(run, *args):
        attempts.append(run)
        return int(run.parent.name == "rain_low" and len(attempts) == 2)

    monkeypatch.setattr(study, "run_model", solver)
    monkeypatch.setattr(study, "score_case", lambda run, obs: {"thickness_m": 1.0})
    study.execute(path)
    assert study.read_status(path)["status"] == "failed"
    study.execute(path)
    assert study.read_status(path)["status"] == "completed"
    assert [r.parent.name for r in attempts] == [
        "reference",
        "rain_low",
        "rain_high",
        "rain_low",
    ]
    assert original == (base / "model.xml").read_bytes()
    assert (
        study.ET.parse(attempts[-1] / "model.xml").findtext("precipitation/rain/rval")
        == "0.5"
    )


def test_invalid_observations_do_not_create_study(tmp_path):
    base = tmp_path / "base"
    prepare_run(base, {"nx": 5, "ny": 5})
    obs = pd.DataFrame({"x_m": [1e6], "y_m": [0], "observed_m": [1]})
    with pytest.raises(ValueError, match="outside"):
        study.create_study(
            tmp_path / "studies",
            base,
            {"rain": (0.5, 1.5)},
            study.SAMPLE,
            4,
            42,
            None,
            False,
            obs,
        )
    assert not list((tmp_path / "studies").iterdir())


def test_validated_interaction_surface():
    bounds = {"rain": (0.5, 1.5), "land": (0.5, 1.5)}
    df = pd.DataFrame(study.design(bounds, study.SAMPLE, 20, 7)[1:])
    df["y"] = df.rain + 2 * df.land + df.rain * df.land
    prediction, q2, rmse = study.response_surface(
        df, bounds, "y", {"rain": 1.0, "land": 1.0}
    )
    assert np.isclose(prediction, 4) and np.isclose(q2, 1) and rmse < 1e-10
    assert study.response_surface(df.iloc[:4], bounds, "y", bounds) is None

def test_parallel_cases_overlap_and_cancel_without_losing_completed_results(tmp_path, monkeypatch):
    import threading
    import time

    base = tmp_path / "base"
    prepare_run(base, {"nx": 5, "ny": 5})
    path = study.create_study(tmp_path / "studies", base, {"rain": (.8, 1.2)}, study.SAMPLE,
                              4, 42, {"backend":"python", "python":"unused"}, False, workers=2)
    barrier = threading.Barrier(2)
    seen = []
    def cancel_during_solve(run, *args):
        seen.append(run)
        barrier.wait(timeout=10)
        (path/"cancel.request").touch()
        deadline = time.monotonic() + 10
        while not (run/"cancel.request").exists():
            assert time.monotonic() < deadline
            time.sleep(.02)
        return 1
    monkeypatch.setattr(study, "run_model", cancel_during_solve)
    study.execute(path)
    assert len(seen) == 2 and study.read_status(path)["status"] == "cancelled"
    assert not list(path.glob("*/result.json"))
    (path/"cancel.request").unlink()
    monkeypatch.setattr(study,"run_model",lambda *args: 0)
    monkeypatch.setattr(study,"score_case",lambda *args: {"thickness_m": 1})
    study.execute(path)
    assert len(list(path.glob("*/result.json"))) == 5
    assert study.read_status(path)["status"] == "completed"
