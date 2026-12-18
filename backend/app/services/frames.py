from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np


@dataclass
class VideoInfo:
    fps: float
    frame_count: int
    width: int
    height: int

    @property
    def duration_s(self) -> float:
        return self.frame_count / self.fps if self.fps else 0.0


def probe(path: Path) -> VideoInfo:
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            raise ValueError("OpenCV could not open this video")
        return VideoInfo(
            fps=cap.get(cv2.CAP_PROP_FPS) or 0.0,
            frame_count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
            width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        )
    finally:
        cap.release()


def extract_frames(
    path: Path,
    out_dir: Path,
    every_n_seconds: float = 0.5,
    max_width: int = 1280,
    frame_ranges: Sequence[tuple[int, int]] | None = None,
) -> int:
    """Write sampled JPEGs, optionally limited to inclusive source-frame ranges."""
    if every_n_seconds <= 0:
        raise ValueError("every_n_seconds must be greater than zero")
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ValueError("OpenCV could not open this video")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not np.isfinite(fps) or fps <= 0:
            fps = 25.0
        ranges = sorted(frame_ranges or [])
        if any(start < 0 or end < start for start, end in ranges):
            raise ValueError("frame_ranges must contain non-negative inclusive ranges")
        range_index = 0
        active_range = -1
        previous_timestamp = -1.0
        next_sample_time = 0.0
        index, written = 0, 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            while range_index < len(ranges) and index > ranges[range_index][1]:
                range_index += 1
            if frame_ranges is not None:
                if range_index >= len(ranges) or index < ranges[range_index][0]:
                    index += 1
                    continue
                current_range = range_index
            else:
                current_range = 0

            position_s = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            if (
                np.isfinite(position_s)
                and position_s >= 0
                and (index == 0 or position_s > previous_timestamp)
            ):
                timestamp_s = position_s
            else:
                timestamp_s = index / fps
                if timestamp_s <= previous_timestamp:
                    timestamp_s = previous_timestamp + 1.0 / fps
            previous_timestamp = timestamp_s

            if current_range != active_range:
                active_range = current_range
                next_sample_time = timestamp_s

            if timestamp_s + 1e-9 >= next_sample_time:
                h, w = frame.shape[:2]
                if w > max_width:
                    frame = cv2.resize(frame, (max_width, round(h * max_width / w)))
                output_path = out_dir / f"{index:07d}.jpg"
                if not cv2.imwrite(
                    str(output_path),
                    frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 85],
                ):
                    raise ValueError(f"Could not write extracted frame {index}")
                written += 1
                next_sample_time = timestamp_s + every_n_seconds
            index += 1
        return written
    finally:
        cap.release()
