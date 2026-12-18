from __future__ import annotations

from collections import defaultdict, deque

import cv2
import numpy as np

from cv.ball_tracker import BallObservation
from cv.role_classifier import ClassifiedPlayer, RoleClassifierConfig


ROLE_COLORS: dict[str, tuple[int, int, int]] = {
    "bowler": (0, 0, 255),
    "batter": (255, 120, 0),
    "striker": (255, 120, 0),
    "non_striker": (255, 120, 0),
    "wicketkeeper": (255, 0, 255),
    "umpire": (160, 160, 160),
    "umpire_or_unknown": (160, 160, 160),
    "umpire": (160, 160, 160),
    "other": (120, 120, 120),
    "fielder": (0, 200, 0),
}


class VideoAnnotator:
    """Draw role-colored boxes, labels, optional calibration ROI, and bowler trails."""

    def __init__(
        self,
        width: int,
        height: int,
        role_config: RoleClassifierConfig | None = None,
        trail_length: int = 15,
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("frame dimensions must be positive")
        self.width = width
        self.height = height
        self.role_config = role_config or RoleClassifierConfig()
        self._trails: dict[int, deque[tuple[int, int]]] = defaultdict(
            lambda: deque(maxlen=trail_length)
        )
        self._ball_trails: dict[int, deque[tuple[int, int]]] = defaultdict(
            lambda: deque(maxlen=trail_length * 2)
        )

    def annotate(
        self,
        frame: np.ndarray,
        players: list[ClassifiedPlayer],
        show_roi: bool = False,
        balls: list[BallObservation] | None = None,
    ) -> np.ndarray:
        if frame is None or frame.shape[:2] != (self.height, self.width):
            raise ValueError("Frame dimensions do not match the annotator")
        output = frame.copy()
        if show_roi:
            self._draw_roi(output)
        self._draw_legend(output)
        active_balls = {ball.track_id for ball in balls or []}
        for ball in balls or []:
            x, y = (int(round(value)) for value in ball.center_px)
            radius = max(
                3,
                int(
                    round(
                        max(
                            ball.bbox[2] - ball.bbox[0],
                            ball.bbox[3] - ball.bbox[1],
                        )
                        / 2
                    )
                ),
            )
            trail = self._ball_trails[ball.track_id]
            trail.append((x, y))
            if len(trail) > 1:
                cv2.polylines(
                    output,
                    [np.asarray(trail, dtype=np.int32)],
                    False,
                    (0, 255, 255),
                    2,
                    cv2.LINE_AA,
                )
            cv2.circle(output, (x, y), radius, (0, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(
                output,
                f"ball {ball.speed_px_s:.0f}px/s",
                (min(self.width - 1, x + radius + 3), max(14, y - radius)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.42,
                (0, 255, 255),
                1,
                cv2.LINE_AA,
            )
        for track_id in list(self._ball_trails):
            if track_id not in active_balls:
                self._ball_trails.pop(track_id, None)

        active_bowlers = {player.track_id for player in players if player.role == "bowler"}
        for player in players:
            color = ROLE_COLORS.get(player.role, ROLE_COLORS["fielder"])
            x1, y1, x2, y2 = (int(round(value)) for value in player.bbox)
            x1, x2 = max(0, x1), min(self.width - 1, x2)
            y1, y2 = max(0, y1), min(self.height - 1, y2)
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)

            team_color = getattr(player, "team_color", None)
            team = getattr(player, "team", None)
            position = getattr(player, "field_position", None)
            label = f"#{player.track_id} | {player.role}"
            if position:
                label += f" | {position}"
            if team:
                label += f" | {team}"
            (text_width, text_height), baseline = cv2.getTextSize(
                label,
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                1,
            )
            pill_top = max(0, y1 - text_height - baseline - 8)
            pill_bottom = max(text_height + baseline + 8, y1)
            cv2.rectangle(
                output,
                (x1, pill_top),
                (min(self.width - 1, x1 + text_width + 10), pill_bottom),
                color,
                -1,
            )
            cv2.putText(
                output,
                label,
                (x1 + 5, max(text_height + 2, pill_bottom - baseline - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
            if team_color is not None:
                swatch = tuple(int(value) for value in team_color)
                cv2.rectangle(
                    output,
                    (max(0, x2 - 14), max(0, y1 + 4)),
                    (max(0, x2 - 4), max(0, y1 + 14)),
                    swatch,
                    -1,
                )

            if player.role == "bowler":
                point = tuple(int(round(value)) for value in player.foot_point)
                self._trails[player.track_id].append(point)
                trail = list(self._trails[player.track_id])
                if len(trail) > 1:
                    cv2.polylines(
                        output,
                        [np.asarray(trail, dtype=np.int32)],
                        False,
                        color,
                        2,
                        cv2.LINE_AA,
                    )

        for track_id in list(self._trails):
            if track_id not in active_bowlers:
                self._trails.pop(track_id, None)
        return output

    def _draw_legend(self, frame: np.ndarray) -> None:
        labels = (
            ("bowler", "Bowler"),
            ("batter", "Batter"),
            ("wicketkeeper", "Wicketkeeper"),
            ("fielder", "Fielder"),
            ("umpire", "Umpire"),
            ("other", "Other"),
        )
        x = 12
        y = 22
        for role, label in labels:
            color = ROLE_COLORS.get(role, ROLE_COLORS["fielder"])
            cv2.rectangle(frame, (x, y - 12), (x + 14, y + 2), color, -1)
            cv2.putText(
                frame,
                label,
                (x + 20, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.42,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
            x += 115

    def _draw_roi(self, frame: np.ndarray) -> None:
        config = self.role_config
        overlay = frame.copy()

        def rectangle(x_range: tuple[float, float], y_range: tuple[float, float], color):
            top_left = (int(x_range[0] * self.width), int(y_range[0] * self.height))
            bottom_right = (int(x_range[1] * self.width), int(y_range[1] * self.height))
            cv2.rectangle(overlay, top_left, bottom_right, color, 2)

        rectangle((config.pitch_x_min, config.pitch_x_max), (0.0, 1.0), (255, 255, 0))
        rectangle(config.striker_x_range, config.striker_y_range, (255, 120, 0))
        rectangle(
            (
                config.pitch_x_min - config.non_striker_min_lateral_offset,
                config.pitch_x_max + config.non_striker_min_lateral_offset,
            ),
            config.non_striker_y_range,
            (255, 120, 0),
        )
        rectangle(config.umpire_x_range, config.umpire_y_range, (160, 160, 160))
        cv2.addWeighted(overlay, 0.25, frame, 0.75, 0, frame)
