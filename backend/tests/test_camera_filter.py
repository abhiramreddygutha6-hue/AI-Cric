from pathlib import Path

import cv2
import numpy as np

from app.services.camera_filter import classify_shots
from app.services.shots import Shot


def write_clip(path: Path, frames: list[np.ndarray], fps: int = 10) -> None:
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    for frame in frames:
        writer.write(frame)
    writer.release()


def pitch_frame(index: int = 0) -> np.ndarray:
    frame = np.zeros((90, 160, 3), dtype=np.uint8)
    frame[:] = (0, 145, 0)
    frame[18:, 62:98] = (90, 140, 170)
    cv2.circle(frame, (20 + index * 3 % 120, 65), 5, (245, 245, 245), -1)
    return frame


def classify_single(path: Path, frames: list[np.ndarray]):
    write_clip(path, frames)
    shot = Shot(0, len(frames) - 1, 0.0, (len(frames) - 1) / 10)
    return classify_shots(path, [shot])[0]


def test_static_pitch_scene_is_main_camera(tmp_path):
    result = classify_single(
        tmp_path / "pitch.mp4",
        [pitch_frame(i) for i in range(30)],
    )

    assert result.label == "main_camera"
    assert result.classification == "MAIN_CAMERA"
    assert result.reason is None
    assert result.scores["pitch_strip_ratio"] > 0


def test_static_frames_are_not_mistaken_for_a_replay(tmp_path):
    result = classify_single(
        tmp_path / "static-pitch.mp4",
        [pitch_frame(0)] * 20,
    )

    assert result.label == "main_camera"
    assert result.classification == "MAIN_CAMERA"


def test_crowd_texture_is_rejected_as_crowd(tmp_path):
    rng = np.random.default_rng(7)
    frames = [
        rng.integers(0, 256, (90, 160, 3), dtype=np.uint8)
        for _ in range(20)
    ]

    result = classify_single(tmp_path / "crowd.mp4", frames)

    assert result.label == "crowd"
    assert result.classification == "REJECT"
    assert result.reason == "crowd"


def test_border_banner_is_rejected_as_graphic_overlay(tmp_path):
    frames = []
    for i in range(20):
        frame = pitch_frame(i)
        frame[:14, :] = (10, 10, 10)
        cv2.rectangle(frame, (8, 3), (55, 11), (245, 245, 245), -1)
        frames.append(frame)

    result = classify_single(tmp_path / "banner.mp4", frames)

    assert result.label == "graphic"
    assert result.classification == "REJECT"
    assert result.reason == "graphic_overlay"


def test_skin_tone_closeup_is_rejected(tmp_path):
    frames = []
    for i in range(20):
        frame = np.full((90, 160, 3), (80, 130, 200), dtype=np.uint8)
        cv2.circle(frame, (75 + i % 5, 45), 10, (40, 90, 180), -1)
        frames.append(frame)

    result = classify_single(tmp_path / "closeup.mp4", frames)

    assert result.label == "close_up"
    assert result.classification == "REJECT"
    assert result.reason == "close_up"
