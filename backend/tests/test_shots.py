from pathlib import Path

import cv2
import numpy as np
import pytest

from app.services import shots as shots_module
from app.services.shots import detect_shots


def write_clip(path: Path, frames: list[np.ndarray], fps: int = 10) -> None:
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    for frame in frames:
        writer.write(frame)
    writer.release()


def color_frame(color: tuple[int, int, int]) -> np.ndarray:
    return np.full((90, 160, 3), color, dtype=np.uint8)


def test_hard_cut_starts_a_new_shot_at_boundary(tmp_path):
    clip = tmp_path / "hard-cut.mp4"
    write_clip(clip, [color_frame((0, 170, 0))] * 20 + [color_frame((170, 0, 0))] * 20)

    shots = detect_shots(clip)

    assert [shot.start_frame for shot in shots] == [0, 20]
    assert shots[0].end_frame == 19
    assert shots[-1].end_frame == 39


def test_gradual_dissolve_is_detected_within_transition_window(tmp_path):
    clip = tmp_path / "dissolve.mp4"
    green = np.full((90, 160, 3), (0, 170, 0), dtype=np.uint8)
    blue = np.full((90, 160, 3), (170, 0, 0), dtype=np.uint8)
    dissolve = [
        cv2.addWeighted(green, 1 - amount, blue, amount, 0)
        for amount in np.linspace(0.1, 0.9, 8)
    ]
    write_clip(clip, [green] * 10 + dissolve + [blue] * 10)

    shots = detect_shots(clip)

    assert len(shots) == 2
    assert 11 <= shots[1].start_frame <= 17


def test_empty_and_unreadable_videos(tmp_path, monkeypatch):
    class EmptyCapture:
        def isOpened(self):
            return True

        def get(self, _):
            return 0

        def read(self):
            return False, None

        def release(self):
            pass

    with monkeypatch.context() as patch:
        patch.setattr(shots_module.cv2, "VideoCapture", lambda _: EmptyCapture())
        assert detect_shots(tmp_path / "empty.mp4") == []

    with pytest.raises(ValueError, match="could not open"):
        detect_shots(tmp_path / "missing.mp4")


def test_single_frame_returns_single_shot(tmp_path):
    clip = tmp_path / "one-frame.mp4"
    write_clip(clip, [color_frame((0, 170, 0))])

    shots = detect_shots(clip)

    assert len(shots) == 1
    assert (shots[0].start_frame, shots[0].end_frame) == (0, 0)


def test_zero_fps_uses_configured_fallback_for_single_frame(monkeypatch, tmp_path):
    class OneFrameCapture:
        def __init__(self):
            self.read_count = 0

        def isOpened(self):
            return True

        def get(self, _):
            return 0

        def read(self):
            self.read_count += 1
            if self.read_count == 1:
                return True, color_frame((0, 170, 0))
            return False, None

        def release(self):
            pass

    with monkeypatch.context() as patch:
        patch.setattr(
            shots_module.cv2,
            "VideoCapture",
            lambda _: OneFrameCapture(),
        )
        shots = detect_shots(tmp_path / "zero-fps.mp4")

    assert len(shots) == 1
    assert shots[0].start_s == shots[0].end_s == 0
