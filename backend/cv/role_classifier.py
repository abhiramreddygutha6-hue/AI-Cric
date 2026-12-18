from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass
from math import hypot, isfinite
from typing import Mapping

from cv.player_tracker import PersonDetection


@dataclass(frozen=True)
class RoleClassifierConfig:
    """Normalized end-on broadcast zones and motion thresholds."""

    pitch_x_min: float = 0.38
    pitch_x_max: float = 0.62
    striker_x_range: tuple[float, float] = (0.32, 0.68)
    striker_y_range: tuple[float, float] = (0.70, 0.94)
    non_striker_y_range: tuple[float, float] = (0.34, 0.53)
    non_striker_min_lateral_offset: float = 0.04
    non_striker_max_lateral_offset: float = 0.18
    umpire_x_range: tuple[float, float] = (0.46, 0.54)
    umpire_y_range: tuple[float, float] = (0.15, 0.34)
    bowler_speed_px_s: float = 160.0
    stationary_speed_px_s: float = 24.0
    bowler_motion_window: int = 5
    bowler_sustained_frames: int = 3
    smoothing_window: int = 7
    trajectory_window: int = 20
    max_track_gap_frames: int = 120


DEFAULT_ROLE_CONFIG: dict[str, object] = asdict(RoleClassifierConfig())


@dataclass(frozen=True)
class ClassifiedPlayer:
    track_id: int
    bbox: tuple[float, float, float, float]
    confidence: float
    foot_point: tuple[float, float]
    speed_px_s: float
    role: str
    team: str | None = None
    team_color: tuple[int, int, int] | None = None
    field_position: str | None = None

    def to_dict(self) -> dict[str, object]:
        player = {
            "track_id": self.track_id,
            "bbox": list(self.bbox),
            "confidence": self.confidence,
            "foot_point": list(self.foot_point),
            "speed_px_s": self.speed_px_s,
            "role": self.role,
        }
        if self.team is not None:
            player["team"] = self.team
        if self.team_color is not None:
            player["team_color"] = list(self.team_color)
        if self.field_position is not None:
            player["field_position"] = self.field_position
        return player


class RoleClassifier:
    """Infer cricket roles from foot-point trajectories and smooth labels over time."""

    def __init__(
        self,
        fps: float,
        width: int,
        height: int,
        config: RoleClassifierConfig | Mapping[str, object] | None = None,
    ) -> None:
        if not isfinite(fps) or fps <= 0:
            raise ValueError("fps must be a positive finite value")
        if width <= 0 or height <= 0:
            raise ValueError("frame dimensions must be positive")
        if config is None:
            self.config = RoleClassifierConfig()
        elif isinstance(config, RoleClassifierConfig):
            self.config = config
        else:
            values = {**DEFAULT_ROLE_CONFIG, **dict(config)}
            self.config = RoleClassifierConfig(**values)
        self.fps = fps
        self.width = width
        self.height = height
        self._trajectories: dict[int, deque[tuple[int, float, float]]] = defaultdict(
            lambda: deque(maxlen=self.config.trajectory_window)
        )
        self._role_history: dict[int, deque[str]] = defaultdict(
            lambda: deque(maxlen=self.config.smoothing_window)
        )
        self._last_seen: dict[int, int] = {}

    def update(
        self,
        detections: list[PersonDetection],
        frame_index: int,
    ) -> list[ClassifiedPlayer]:
        """Update motion histories and return role-smoothed current detections."""
        classified = []
        for detection in detections:
            track_id = detection.track_id
            x, y = detection.foot_point
            history = self._trajectories[track_id]
            history.append((frame_index, x, y))
            speed = self._speed(history)
            normalized_x = x / self.width
            normalized_y = y / self.height
            candidate = self._candidate_role(
                history,
                normalized_x,
                normalized_y,
                speed,
            )
            role_history = self._role_history[track_id]
            previous = role_history[-1] if role_history else candidate
            role_history.append(candidate)
            role = self._majority_role(role_history, previous)
            classified.append(
                ClassifiedPlayer(
                    track_id=track_id,
                    bbox=detection.bbox,
                    confidence=detection.confidence,
                    foot_point=detection.foot_point,
                    speed_px_s=speed,
                    role=role,
                )
            )
            self._last_seen[track_id] = frame_index

        expired = [
            track_id
            for track_id, last_seen in self._last_seen.items()
            if frame_index - last_seen > self.config.max_track_gap_frames
        ]
        for track_id in expired:
            self._last_seen.pop(track_id, None)
            self._trajectories.pop(track_id, None)
            self._role_history.pop(track_id, None)
        return classified

    def _speed(self, history: deque[tuple[int, float, float]]) -> float:
        points = list(history)
        if len(points) < 2:
            return 0.0
        elapsed_frames = points[-1][0] - points[0][0]
        if elapsed_frames <= 0:
            return 0.0
        distance = sum(
            hypot(current[1] - previous[1], current[2] - previous[2])
            for previous, current in zip(points, points[1:])
        )
        return distance * self.fps / elapsed_frames

    def _candidate_role(
        self,
        history: deque[tuple[int, float, float]],
        x: float,
        y: float,
        speed: float,
    ) -> str:
        config = self.config
        center_x = (config.pitch_x_min + config.pitch_x_max) / 2
        inside_pitch = config.pitch_x_min <= x <= config.pitch_x_max
        points = list(history)[-config.bowler_motion_window :]
        moving_steps = [
            hypot(current[1] - previous[1], current[2] - previous[2])
            * self.fps
            / max(1, current[0] - previous[0])
            for previous, current in zip(points, points[1:])
        ]
        sustained_motion = (
            len(moving_steps) >= config.bowler_sustained_frames
            and sum(step >= config.bowler_speed_px_s for step in moving_steps)
            >= config.bowler_sustained_frames
        )
        toward_pitch = (
            len(points) < 2
            or abs(x - center_x) <= abs(points[0][1] / self.width - center_x) + 0.01
        )
        if sustained_motion and (inside_pitch or toward_pitch):
            return "bowler"

        stationary = speed <= config.stationary_speed_px_s
        if (
            stationary
            and config.umpire_x_range[0] <= x <= config.umpire_x_range[1]
            and config.umpire_y_range[0] <= y <= config.umpire_y_range[1]
        ):
            return "umpire"
        if (
            stationary
            and config.striker_x_range[0] <= x <= config.striker_x_range[1]
            and config.striker_y_range[0] <= y <= config.striker_y_range[1]
        ):
            return "striker"
        center_offset = abs(x - center_x)
        if (
            stationary
            and config.non_striker_y_range[0] <= y <= config.non_striker_y_range[1]
            and config.non_striker_min_lateral_offset
            <= center_offset
            <= config.non_striker_max_lateral_offset
        ):
            return "non_striker"
        return "fielder"

    @staticmethod
    def _majority_role(history: deque[str], previous: str) -> str:
        counts = Counter(history)
        highest = max(counts.values())
        winners = {role for role, count in counts.items() if count == highest}
        if previous in winners:
            return previous
        for role in reversed(history):
            if role in winners:
                return role
        return previous

    def zone_config(self) -> dict[str, object]:
        """Return the effective normalized zone and motion configuration."""
        return asdict(self.config)

    def summarize_tracks(
        self,
        frame_records: list[dict[str, object]],
        min_frames: int = 5,
    ) -> tuple[list[dict[str, object]], dict[str, object]]:
        """Aggregate frame labels into stable per-track roles and a summary."""
        grouped: dict[int, list[dict[str, object]]] = defaultdict(list)
        for record in frame_records:
            for player in record.get("players", []):
                if isinstance(player, dict):
                    grouped[int(player["track_id"])].append(player)

        candidates: list[dict[str, object]] = []
        for track_id, players in grouped.items():
            frames_seen = len(players)
            if frames_seen < min_frames:
                continue
            counts = Counter(str(player.get("role", "fielder")) for player in players)
            total = max(1, frames_seen)
            bowler_fraction = counts["bowler"] / total
            batter_fraction = (counts["striker"] + counts["non_striker"]) / total
            wicketkeeper_fraction = counts["umpire"] / total
            confidence_sum = sum(float(player.get("confidence", 0.0)) for player in players)
            detection_confidence = confidence_sum / total

            role_scores = {
                "bowler": bowler_fraction,
                "batter": batter_fraction,
                "wicketkeeper": wicketkeeper_fraction,
                "fielder": counts["fielder"] / total,
            }
            role = max(role_scores, key=role_scores.get)
            role_confidence = min(
                1.0,
                max(0.0, role_scores[role] * 0.75 + detection_confidence * 0.25),
            )
            if role == "bowler":
                minimum = float(getattr(self.config, "bowler_role_min_fraction", 0.35))
                reason = f"moving with sustained pitch motion in {bowler_fraction:.0%} of frames"
            elif role == "batter":
                minimum = 0.35
                reason = f"stationary in batter-zone positions for {batter_fraction:.0%} of frames"
            elif role == "wicketkeeper":
                minimum = 0.25
                reason = f"stationary near wicketkeeper/umpire zone in {wicketkeeper_fraction:.0%} of frames"
            else:
                minimum = 0.0
                reason = f"did not qualify for bowler or batter zones; classified as fielder in {role_scores['fielder']:.0%} of frames"

            if role_scores[role] < minimum:
                role = "fielder"
                role_confidence = min(role_confidence, 0.49)
                reason = "low confidence for specialized role; position and motion match fielder"

            confidences = [float(player.get("confidence", 0.0)) for player in players]
            candidates.append(
                {
                    "track_id": track_id,
                    "role": role,
                    "role_confidence": round(role_confidence, 3),
                    "reason": reason,
                    "frames_seen": frames_seen,
                    "first_frame": min(int(record["frame_index"]) for record in frame_records for player in record.get("players", []) if isinstance(player, dict) and int(player["track_id"]) == track_id),
                    "last_frame": max(int(record["frame_index"]) for record in frame_records for player in record.get("players", []) if isinstance(player, dict) and int(player["track_id"]) == track_id),
                    "avg_confidence": round(sum(confidences) / max(1, len(confidences)), 3),
                    "role_source": "heuristic",
                }
            )

        batter_candidates = sorted(
            (track for track in candidates if track["role"] == "batter"),
            key=lambda track: (-float(track["role_confidence"]), -int(track["frames_seen"])),
        )
        bowler_candidates = sorted(
            (track for track in candidates if track["role"] == "bowler"),
            key=lambda track: (-float(track["role_confidence"]), -int(track["frames_seen"])),
        )
        batter_id = None
        bowler_id = None
        warnings: list[str] = []

        if batter_candidates and float(batter_candidates[0]["role_confidence"]) >= 0.35:
            batter_id = int(batter_candidates[0]["track_id"])
        else:
            for track in candidates:
                if track["role"] == "batter":
                    track["role"] = "fielder"
                    track["reason"] = "batter candidate below confidence threshold; reclassified as fielder"
                    track["role_confidence"] = 0.49
            warnings.append("No batter detected with reasonable confidence.")

        if bowler_candidates and float(bowler_candidates[0]["role_confidence"]) >= 0.35:
            bowler_id = int(bowler_candidates[0]["track_id"])
        else:
            for track in candidates:
                if track["role"] == "bowler":
                    track["role"] = "fielder"
                    track["reason"] = "bowler candidate below confidence threshold; reclassified as fielder"
                    track["role_confidence"] = 0.49
            warnings.append("No bowler detected with reasonable confidence.")

        from collections import Counter as CounterClass
        per_role = CounterClass(str(track["role"]) for track in candidates)
        summary = {
            "count": len(candidates),
            "per_role_counts": dict(per_role),
            "batter_id": batter_id,
            "bowler_id": bowler_id,
            "warnings": warnings,
            "min_track_frames": min_frames,
        }
        return candidates, summary
