from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class Shot:
    start_frame: int
    end_frame: int
    start_s: float
    end_s: float


@dataclass(frozen=True)
class ShotDetectionSettings:
    """Tune cut detection; histogram/difference floors are normalized to [0, 1].

    The adaptive limit is rolling median + ``mad_multiplier`` times MAD. Gradual
    transitions compare frames within ``gradual_window`` of one another.
    """

    histogram_threshold: float = 0.38
    frame_difference_threshold: float = 0.22
    histogram_frame_difference_floor: float = 0.07
    adaptive_window: int = 15
    mad_multiplier: float = 4.0
    gradual_window: int = 8
    gradual_histogram_threshold: float = 0.28
    gradual_difference_threshold: float = 0.10
    fallback_fps: float = 25.0


def _features(frame: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    histogram = cv2.calcHist([hsv], [0, 1], None, [18, 8], [0, 180, 0, 256])
    cv2.normalize(histogram, histogram, alpha=1, norm_type=cv2.NORM_L1)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    return histogram, gray


def _adaptive_limit(values: deque[float], floor: float, multiplier: float) -> float:
    if len(values) < 3:
        return floor
    data = np.asarray(values, dtype=np.float32)
    median = float(np.median(data))
    mad = float(np.median(np.abs(data - median)))
    return max(floor, median + multiplier * mad)


def detect_shots(
    path: Path,
    settings: ShotDetectionSettings | None = None,
) -> list[Shot]:
    """Split a video at hard cuts and gradual transitions using sampled image features."""
    config = settings or ShotDetectionSettings()
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        cap.release()
        raise ValueError("OpenCV could not open this video")

    fps = cap.get(cv2.CAP_PROP_FPS)
    if not np.isfinite(fps) or fps <= 0:
        fps = config.fallback_fps

    frame_times: list[float] = []
    histograms: deque[tuple[int, np.ndarray, np.ndarray]] = deque(
        maxlen=max(2, config.gradual_window + 1)
    )
    histogram_differences: deque[float] = deque(maxlen=max(1, config.adaptive_window))
    frame_differences: deque[float] = deque(maxlen=max(1, config.adaptive_window))
    hard_cuts: list[int] = []
    gradual_cuts: list[int] = []
    previous_histogram: np.ndarray | None = None
    previous_gray: np.ndarray | None = None
    last_transition = -config.gradual_window
    index = 0

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            position_s = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            timestamp_s = (
                position_s
                if np.isfinite(position_s) and position_s > 0
                else index / fps
            )
            frame_times.append(timestamp_s)
            histogram, gray = _features(frame)

            if previous_histogram is not None and previous_gray is not None:
                hist_diff = float(
                    cv2.compareHist(
                        previous_histogram,
                        histogram,
                        cv2.HISTCMP_BHATTACHARYYA,
                    )
                )
                frame_diff = float(
                    cv2.absdiff(previous_gray, gray).mean() / 255.0
                )
                hard_cut = frame_diff >= _adaptive_limit(
                    frame_differences,
                    config.frame_difference_threshold,
                    config.mad_multiplier,
                ) or (
                    hist_diff
                    >= _adaptive_limit(
                        histogram_differences,
                        config.histogram_threshold,
                        config.mad_multiplier,
                    )
                    and frame_diff >= config.histogram_frame_difference_floor
                )
                if hard_cut:
                    hard_cuts.append(index)
                    last_transition = index
                elif index - last_transition > config.gradual_window:
                    for old_index, old_histogram, old_gray in histograms:
                        span = index - old_index
                        if 2 <= span <= config.gradual_window:
                            cumulative_hist_diff = float(
                                cv2.compareHist(
                                    old_histogram,
                                    histogram,
                                    cv2.HISTCMP_BHATTACHARYYA,
                                )
                            )
                            cumulative_frame_diff = float(
                                cv2.absdiff(old_gray, gray).mean() / 255.0
                            )
                            if (
                                cumulative_hist_diff
                                >= config.gradual_histogram_threshold
                                and cumulative_frame_diff
                                >= config.gradual_difference_threshold
                                and frame_diff
                                < config.frame_difference_threshold
                            ):
                                midpoint = old_index + span // 2
                                if midpoint > 0:
                                    gradual_cuts.append(midpoint)
                                last_transition = index
                                break

                histogram_differences.append(hist_diff)
                frame_differences.append(frame_diff)

            histograms.append((index, histogram, gray))
            previous_histogram, previous_gray = histogram, gray
            index += 1
    finally:
        cap.release()

    if index == 0:
        return []

    grouped_gradual_cuts: list[int] = []
    for candidate in sorted(set(gradual_cuts)):
        if (
            grouped_gradual_cuts
            and candidate - grouped_gradual_cuts[-1] <= 2 * config.gradual_window
        ):
            grouped_gradual_cuts[-1] = round(
                (grouped_gradual_cuts[-1] + candidate) / 2
            )
        else:
            grouped_gradual_cuts.append(candidate)

    cuts = sorted(set(hard_cuts + grouped_gradual_cuts))
    boundaries = [0, *cuts, index]
    return [
        Shot(
            start_frame=start,
            end_frame=end - 1,
            start_s=frame_times[start],
            end_s=frame_times[end - 1],
        )
        for start, end in zip(boundaries, boundaries[1:])
        if start < end
    ]
