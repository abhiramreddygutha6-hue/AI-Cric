from __future__ import annotations

from dataclasses import dataclass
from math import hypot, isfinite


@dataclass(frozen=True)
class BallDetection:
    bbox: tuple[float, float, float, float]
    confidence: float

    @property
    def center_px(self) -> tuple[float, float]:
        x1, y1, x2, y2 = self.bbox
        return (x1 + x2) / 2.0, (y1 + y2) / 2.0


@dataclass(frozen=True)
class BallObservation:
    track_id: int
    frame_index: int
    center_px: tuple[float, float]
    bbox: tuple[float, float, float, float]
    confidence: float
    speed_px_s: float

    def to_dict(self) -> dict[str, object]:
        return {
            "track_id": self.track_id,
            "frame_index": self.frame_index,
            "center_px": list(self.center_px),
            "bbox": list(self.bbox),
            "confidence": round(self.confidence, 4),
            "speed_px_s": round(self.speed_px_s, 2),
        }


class BallTrajectoryTracker:
    """Associate visible sports-ball detections into short pixel-space tracks."""

    def __init__(
        self,
        fps: float,
        frame_width: int,
        frame_height: int,
        max_gap_frames: int = 8,
    ) -> None:
        if not isfinite(fps) or fps <= 0 or frame_width <= 0 or frame_height <= 0:
            raise ValueError("fps and frame dimensions must be positive")
        if max_gap_frames < 0:
            raise ValueError("max_gap_frames cannot be negative")
        self.fps = fps
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.max_gap_frames = max_gap_frames
        self._next_track_id = 1
        self._last: dict[int, BallObservation] = {}
        self.observations: list[BallObservation] = []

    def start_new_segment(self) -> None:
        """Prevent detections from associating across a cut to another shot."""
        self._last.clear()

    def update(
        self,
        detections: list[BallDetection],
        frame_index: int,
    ) -> list[BallObservation]:
        if frame_index < 0:
            raise ValueError("frame_index cannot be negative")

        candidates = sorted(detections, key=lambda item: item.confidence, reverse=True)
        used_tracks: set[int] = set()
        current: list[BallObservation] = []
        max_step = max(self.frame_width, self.frame_height) * 0.15

        for detection in candidates:
            center = detection.center_px
            matches = []
            for track_id, previous in self._last.items():
                gap = frame_index - previous.frame_index
                if track_id in used_tracks or gap <= 0 or gap > self.max_gap_frames:
                    continue
                distance = hypot(
                    center[0] - previous.center_px[0],
                    center[1] - previous.center_px[1],
                )
                if distance <= max(24.0, max_step * gap):
                    matches.append((distance, track_id, gap))

            if matches:
                distance, track_id, gap = min(matches)
                speed = distance * self.fps / gap
                used_tracks.add(track_id)
            else:
                track_id = self._next_track_id
                self._next_track_id += 1
                speed = 0.0

            observation = BallObservation(
                track_id=track_id,
                frame_index=frame_index,
                center_px=center,
                bbox=detection.bbox,
                confidence=detection.confidence,
                speed_px_s=speed,
            )
            self._last[track_id] = observation
            self.observations.append(observation)
            current.append(observation)

        self._last = {
            track_id: observation
            for track_id, observation in self._last.items()
            if frame_index - observation.frame_index <= self.max_gap_frames
        }
        return current
