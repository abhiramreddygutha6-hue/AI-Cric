from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def _pitch_frame(index: int, width: int, height: int) -> np.ndarray:
    frame = np.empty((height, width, 3), dtype=np.uint8)
    frame[:] = (35, 112, 38)
    pitch_left, pitch_right = int(width * 0.42), int(width * 0.58)
    frame[int(height * 0.16) :, pitch_left:pitch_right] = (95, 145, 178)
    cv2.line(
        frame,
        (pitch_left + 4, int(height * 0.50)),
        (pitch_right - 4, int(height * 0.50)),
        (225, 225, 225),
        2,
    )
    ball_x = pitch_left + 8 + (index * 5) % max(1, pitch_right - pitch_left - 16)
    ball_y = int(height * 0.58) + (index % 3)
    cv2.circle(frame, (ball_x, ball_y), max(3, width // 100), (245, 245, 245), -1)
    batter_x = pitch_right + 10 + (index % 2)
    cv2.ellipse(
        frame,
        (batter_x, int(height * 0.70)),
        (max(4, width // 45), max(8, height // 15)),
        0,
        0,
        360,
        (20, 25, 30),
        -1,
    )
    return frame


def _crowd_frames(count: int, width: int, height: int, seed: int = 19) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    base = rng.integers(20, 220, (height, width, 3), dtype=np.uint8)
    frames = []
    for index in range(count):
        frame = base.copy()
        x = (index * 7) % width
        cv2.circle(frame, (x, height // 2), max(5, width // 24), (20, 30, 230), -1)
        frames.append(frame)
    return frames


def _close_up_frame(index: int, width: int, height: int) -> np.ndarray:
    frame = np.full((height, width, 3), (55, 75, 110), dtype=np.uint8)
    center = (width // 2 + (index % 3), height // 2)
    cv2.ellipse(
        frame,
        center,
        (int(width * 0.40), int(height * 0.47)),
        0,
        0,
        360,
        (80, 130, 200),
        -1,
    )
    cv2.ellipse(frame, (width // 2 - 25, height // 2 - 8), (5, 3), 0, 0, 360, (35, 45, 70), -1)
    cv2.ellipse(frame, (width // 2 + 25, height // 2 - 8), (5, 3), 0, 0, 360, (35, 45, 70), -1)
    return frame


def _overlay(frame: np.ndarray) -> np.ndarray:
    result = frame.copy()
    height, width = result.shape[:2]
    result[: height // 10, :] = (10, 10, 10)
    cv2.rectangle(result, (width // 30, height // 40), (width // 4, height // 12), (245, 245, 245), -1)
    cv2.rectangle(result, (width * 3 // 4, height // 40), (width * 29 // 30, height // 12), (25, 25, 220), -1)
    return result


def _graphic_frame(width: int, height: int) -> np.ndarray:
    frame = np.full((height, width, 3), (30, 30, 30), dtype=np.uint8)
    cv2.rectangle(
        frame,
        (width // 5, height // 5),
        (width * 4 // 5, height * 4 // 5),
        (45, 45, 45),
        -1,
    )
    cv2.rectangle(
        frame,
        (width // 4, height // 3),
        (width * 3 // 4, height // 3 + max(4, height // 40)),
        (245, 245, 245),
        -1,
    )
    cv2.rectangle(
        frame,
        (width // 4, height // 2),
        (width * 2 // 3, height // 2 + max(4, height // 40)),
        (170, 170, 170),
        -1,
    )
    return frame


def _write_video(path: Path, frames: list[np.ndarray], fps: int) -> None:
    if not frames:
        raise ValueError("Cannot write an empty fixture")
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    if not writer.isOpened():
        raise RuntimeError(f"OpenCV could not create fixture video: {path}")
    try:
        for frame in frames:
            writer.write(frame)
    finally:
        writer.release()


def make_fixtures(
    output_dir: Path,
    fps: int = 10,
    width: int = 640,
    height: int = 360,
) -> dict[str, Path]:
    """Create deterministic, synthetic video clips in the caller's temporary directory."""
    output_dir.mkdir(parents=True, exist_ok=True)
    pitch = [_pitch_frame(i, width, height) for i in range(fps * 4)]
    crowd = _crowd_frames(fps * 3, width, height)
    overlays = [_graphic_frame(width, height) for _ in range(fps * 3)]
    close_up = [_close_up_frame(i, width, height) for i in range(fps * 3)]
    replay_source = [_pitch_frame(i, width, height) for i in range(fps * 2)]
    replay = [frame for frame in replay_source for _ in range(2)]
    slow_motion = [frame for frame in replay_source for _ in range(3)]

    dissolve_source = _crowd_frames(fps * 3, width, height, seed=23)
    dissolve = [
        cv2.addWeighted(pitch[-1], 1 - amount, dissolve_source[0], amount, 0)
        for amount in np.linspace(0.1, 0.9, fps)
    ]

    fixture_frames = {
        "static_pitch": pitch,
        "cut_to_crowd": pitch[: fps * 3] + crowd,
        "crowd": crowd,
        "graphic_overlay": overlays,
        "close_up": close_up,
        "replay": replay_source + crowd + replay,
        "slow_motion": slow_motion,
        "dissolve": pitch[: fps * 3] + dissolve + dissolve_source,
    }
    return {
        name: _write_and_return(output_dir / f"{name}.mp4", frames, fps)
        for name, frames in fixture_frames.items()
    }


def _write_and_return(path: Path, frames: list[np.ndarray], fps: int) -> Path:
    _write_video(path, frames, fps)
    return path
