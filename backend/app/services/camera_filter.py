from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from app.services.shots import Shot


@dataclass(frozen=True)
class CameraFilterSettings:
    """Configurable thresholds for explainable fixed-camera heuristics.

    Flow and texture limits use the resized image. Pitch ratios measure the
    lower frame and centered strip; replay thresholds apply to dHash matches
    and adjacent near-identical frames.
    """

    sample_count: int = 12
    max_mean_flow: float = 1.6
    max_flow_variance: float = 1.2
    min_ground_ratio: float = 0.25
    min_pitch_strip_ratio: float = 0.035
    min_pitch_row_coverage: float = 0.55
    crowd_min_edge_density: float = 0.04
    crowd_min_color_variance: float = 0.05
    crowd_max_ground_ratio: float = 0.45
    close_up_skin_ratio: float = 0.30
    border_overlay_threshold: float = 0.12
    graphic_max_entropy: float = 0.30
    graphic_max_edge_density: float = 0.12
    replay_hash_distance: int = 35
    replay_match_ratio: float = 0.80
    replay_min_unique_hashes: int = 3
    slow_motion_duplicate_ratio: float = 0.55
    slow_motion_change_threshold: float = 0.06
    slow_motion_min_changes: int = 3
    duplicate_pixel_difference: float = 0.05


@dataclass
class ShotClassification:
    shot: Shot
    label: str
    reason: str | None
    scores: dict[str, float]

    @property
    def classification(self) -> str:
        return "MAIN_CAMERA" if self.label == "main_camera" else "REJECT"

    def to_dict(self) -> dict:
        return {
            "start_frame": self.shot.start_frame,
            "end_frame": self.shot.end_frame,
            "start_s": self.shot.start_s,
            "end_s": self.shot.end_s,
            "label": self.label,
            "classification": self.classification,
            "reason": self.reason,
            "scores": self.scores,
        }


@dataclass
class _ShotFeatures:
    scores: dict[str, float]
    hashes: list[int]
    unique_hash_count: int


def _dhash(frame: np.ndarray) -> int:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (33, 32), interpolation=cv2.INTER_AREA)
    bits = small[:, 1:] > small[:, :-1]
    value = 0
    for bit in bits.flat:
        value = (value << 1) | int(bit)
    return value


def _hash_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def _frame_masks(frame: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    hue, saturation, value = cv2.split(hsv)
    green = (hue >= 30) & (hue <= 100) & (saturation >= 35) & (value >= 25)
    tan = (
        (hue >= 5)
        & (hue <= 30)
        & (saturation >= 35)
        & (value >= 45)
    )
    skin = (
        (hue <= 25)
        & (saturation >= 25)
        & (saturation <= 190)
        & (value >= 55)
    )
    return green, tan, skin


def _border_contrast(gray: np.ndarray) -> float:
    height, width = gray.shape
    band_y = max(2, height // 10)
    band_x = max(2, width // 10)
    profiles = [
        (gray[:band_y].mean(axis=1), gray[band_y : 2 * band_y].mean(axis=1)),
        (gray[-band_y:].mean(axis=1), gray[-2 * band_y : -band_y].mean(axis=1)),
        (gray[:, :band_x].mean(axis=0), gray[:, band_x : 2 * band_x].mean(axis=0)),
        (gray[:, -band_x:].mean(axis=0), gray[:, -2 * band_x : -band_x].mean(axis=0)),
    ]
    return float(
        max(np.mean(np.abs(border - inner)) / 255.0 for border, inner in profiles)
    )


def _normalized_entropy(gray: np.ndarray) -> float:
    histogram = cv2.calcHist([gray], [0], None, [32], [0, 256]).ravel()
    probabilities = histogram[histogram > 0] / gray.size
    entropy = -float(np.sum(probabilities * np.log2(probabilities)))
    return entropy / 5.0


def _read_features(
    cap: cv2.VideoCapture,
    shot: Shot,
    settings: CameraFilterSettings,
) -> _ShotFeatures:
    length = shot.end_frame - shot.start_frame + 1
    if length <= 0:
        raise ValueError("Shot frame range is invalid")

    positions = np.unique(
        np.linspace(
            shot.start_frame,
            shot.end_frame,
            min(settings.sample_count, length),
            dtype=int,
        )
    )
    sampled_frames: list[np.ndarray] = []
    for position in positions:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(position))
        ok, frame = cap.read()
        if ok:
            sampled_frames.append(cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA))
    if not sampled_frames:
        raise ValueError(f"Could not read frames for shot {shot.start_frame}-{shot.end_frame}")

    ground_ratios: list[float] = []
    pitch_ratios: list[float] = []
    pitch_row_coverages: list[float] = []
    skin_ratios: list[float] = []
    edge_densities: list[float] = []
    color_variances: list[float] = []
    border_contrasts: list[float] = []
    entropies: list[float] = []
    hashes = [_dhash(frame) for frame in sampled_frames]

    for frame in sampled_frames:
        height, width = frame.shape[:2]
        green, tan, skin = _frame_masks(frame)
        lower = slice(height // 4, height)
        center = slice(width * 3 // 10, width * 7 // 10)
        ground_ratios.append(float(np.mean((green | tan)[lower, :])))
        pitch_ratios.append(float(np.mean(tan[lower, center])))
        row_tan_ratio = np.mean(tan[lower, center], axis=1)
        pitch_row_coverages.append(float(np.mean(row_tan_ratio >= 0.25)))
        skin_ratios.append(float(np.mean(skin)))

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        edge_densities.append(float(np.mean(edges > 0)))
        color_variances.append(float(np.std(frame.astype(np.float32) / 255.0)))
        border_contrasts.append(_border_contrast(gray))
        entropies.append(_normalized_entropy(gray))

    flow_means: list[float] = []
    for previous, current, previous_position, current_position in zip(
        sampled_frames, sampled_frames[1:], positions, positions[1:]
    ):
        previous_gray = cv2.cvtColor(previous, cv2.COLOR_BGR2GRAY)
        current_gray = cv2.cvtColor(current, cv2.COLOR_BGR2GRAY)
        flow = cv2.calcOpticalFlowFarneback(
            previous_gray,
            current_gray,
            None,
            0.5,
            3,
            15,
            3,
            5,
            1.2,
            0,
        )
        frame_gap = max(1, int(current_position - previous_position))
        flow_means.append(float(np.linalg.norm(flow, axis=2).mean() / frame_gap))

    duplicate_count = 0
    compared_count = 0
    distinct_change_count = 0
    cap.set(cv2.CAP_PROP_POS_FRAMES, shot.start_frame)
    previous_small: np.ndarray | None = None
    for _ in range(length):
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(
            cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
            (80, 45),
            interpolation=cv2.INTER_AREA,
        )
        if previous_small is not None:
            compared_count += 1
            difference = float(cv2.absdiff(previous_small, small).mean())
            if difference <= settings.duplicate_pixel_difference:
                duplicate_count += 1
            if difference >= settings.slow_motion_change_threshold:
                distinct_change_count += 1
        previous_small = small

    scores = {
        "mean_optical_flow": float(np.mean(flow_means)) if flow_means else 0.0,
        "flow_variance": float(np.var(flow_means)) if flow_means else 0.0,
        "ground_ratio": float(np.mean(ground_ratios)),
        "pitch_strip_ratio": float(np.mean(pitch_ratios)),
        "pitch_row_coverage": float(np.mean(pitch_row_coverages)),
        "skin_ratio": float(np.mean(skin_ratios)),
        "edge_density": float(np.mean(edge_densities)),
        "color_variance": float(np.mean(color_variances)),
        "border_overlay_score": float(np.mean(border_contrasts)),
        "normalized_entropy": float(np.mean(entropies)),
        "duplicate_frame_ratio": duplicate_count / compared_count if compared_count else 0.0,
        "distinct_frame_changes": float(distinct_change_count),
    }
    return _ShotFeatures(
        scores=scores,
        hashes=hashes,
        unique_hash_count=len(set(hashes)),
    )


def classify_shots(
    path: Path,
    shots: list[Shot],
    settings: CameraFilterSettings | None = None,
) -> list[ShotClassification]:
    """Classify each shot using stability, pitch, texture, overlay, and replay heuristics."""
    config = settings or CameraFilterSettings()
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        cap.release()
        raise ValueError("OpenCV could not open this video")

    classified: list[ShotClassification] = []
    earlier_hashes: list[list[int]] = []
    try:
        for shot in shots:
            features = _read_features(cap, shot, config)
            scores = features.scores
            pitch_present = (
                scores["ground_ratio"] >= config.min_ground_ratio
                and scores["pitch_strip_ratio"] >= config.min_pitch_strip_ratio
                and scores["pitch_row_coverage"] >= config.min_pitch_row_coverage
            )
            stable = (
                scores["mean_optical_flow"] <= config.max_mean_flow
                and scores["flow_variance"] <= config.max_flow_variance
            )
            replay_similarity = 0.0
            if features.unique_hash_count >= config.replay_min_unique_hashes:
                for previous_hashes in earlier_hashes:
                    if not previous_hashes:
                        continue
                    pair_count = min(len(previous_hashes), len(features.hashes))
                    matches = sum(
                        _hash_distance(
                            previous_hashes[
                                round(i * (len(previous_hashes) - 1) / max(1, pair_count - 1))
                            ],
                            features.hashes[
                                round(i * (len(features.hashes) - 1) / max(1, pair_count - 1))
                            ],
                        )
                        <= config.replay_hash_distance
                        for i in range(pair_count)
                    )
                    replay_similarity = max(replay_similarity, matches / pair_count)
            scores["stability_score"] = max(
                0.0,
                1.0 - scores["mean_optical_flow"] / max(config.max_mean_flow, 1e-6),
            )
            scores["replay_similarity"] = replay_similarity

            repeated_content = replay_similarity >= config.replay_match_ratio
            slow_motion = (
                scores["duplicate_frame_ratio"] >= config.slow_motion_duplicate_ratio
                and features.unique_hash_count >= config.replay_min_unique_hashes
                and scores["distinct_frame_changes"] >= config.slow_motion_min_changes
            )
            if repeated_content or slow_motion:
                label, reason = "replay", "replay"
            elif scores["skin_ratio"] >= config.close_up_skin_ratio:
                label, reason = "close_up", "close_up"
            elif (
                scores["border_overlay_score"] >= config.border_overlay_threshold
                or (
                    not pitch_present
                    and scores["normalized_entropy"] <= config.graphic_max_entropy
                    and scores["edge_density"] <= config.graphic_max_edge_density
                )
            ):
                label, reason = "graphic", "graphic_overlay"
            elif (
                scores["edge_density"] >= config.crowd_min_edge_density
                and scores["color_variance"] >= config.crowd_min_color_variance
                and scores["ground_ratio"] <= config.crowd_max_ground_ratio
            ):
                label, reason = "crowd", "crowd"
            elif not stable:
                label, reason = "moving_camera", "moving_camera"
            elif pitch_present:
                label, reason = "main_camera", None
            elif scores["ground_ratio"] >= config.min_ground_ratio:
                if scores["skin_ratio"] >= config.close_up_skin_ratio * 0.4:
                    label, reason = "batter_view", "batter_view"
                else:
                    label, reason = "wide_field", "wide_field"
            else:
                label, reason = "other", "other"

            classified.append(
                ShotClassification(
                    shot=shot,
                    label=label,
                    reason=reason,
                    scores=scores,
                )
            )
            earlier_hashes.append(features.hashes)
    finally:
        cap.release()

    return classified


def settings_to_dict(settings: CameraFilterSettings | None = None) -> dict:
    return asdict(settings or CameraFilterSettings())
