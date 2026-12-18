from __future__ import annotations

import json
import os
import statistics
import subprocess
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

import cv2
import numpy as np
import imageio_ffmpeg

from cv.annotator import VideoAnnotator
from cv.ball_tracker import BallObservation, BallTrajectoryTracker
from cv.delivery_analytics import analyze_deliveries
from cv.player_tracker import PersonDetection, PlayerTracker
from cv.role_classifier import ClassifiedPlayer, RoleClassifier, RoleClassifierConfig
from app.services.roles import assign_video_roles


@dataclass(frozen=True)
class TrackingResult:
    annotated_video: Path
    json_path: Path | None
    frames_processed: int
    fps: float
    width: int
    height: int
    unique_tracks: int
    summary: dict[str, object] | None = None
    warning: str | None = None


def _encode_h264(temp_video: Path, output_video: Path) -> tuple[bool, str | None]:
    try:
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        command = [
            ffmpeg,
            "-y",
            "-i",
            str(temp_video),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-crf",
            "23",
            str(output_video),
        ]
        completed = subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=False,
        )
        if completed.returncode == 0 and output_video.is_file():
            temp_video.unlink(missing_ok=True)
            return True, None
        detail = completed.stderr.decode("utf-8", errors="replace")[-500:]
        return False, detail
    except Exception as exc:
        return False, str(exc)


def _torso_features(frame: np.ndarray, bbox: tuple[float, float, float, float]):
    x1, y1, x2, y2 = bbox
    height, width = frame.shape[:2]
    left = max(0, min(width, int(round(x1 + (x2 - x1) * 0.2))))
    right = max(left + 1, min(width, int(round(x1 + (x2 - x1) * 0.8))))
    top = max(0, min(height, int(round(y1 + (y2 - y1) * 0.2))))
    bottom = max(top + 1, min(height, int(round(y1 + (y2 - y1) * 0.65))))
    torso = frame[top:bottom, left:right]
    if torso.size == 0:
        return None, None
    hsv = cv2.cvtColor(torso, cv2.COLOR_BGR2HSV)
    histogram = cv2.calcHist([hsv], [0, 1, 2], None, [8, 4, 4], [0, 180, 0, 256, 0, 256])
    total = float(histogram.sum())
    if total:
        histogram /= total
    mean_color = np.mean(torso.reshape(-1, 3), axis=0)
    return histogram.reshape(-1).astype(float).tolist(), mean_color.tolist()


def run_tracking(
    input_path: Path,
    output_dir: Path,
    show_roi: bool = False,
    save_json: bool = False,
    frame_ranges: Sequence[tuple[int, int]] | None = None,
    tracker: PlayerTracker | None = None,
    role_config: RoleClassifierConfig | Mapping[str, object] | None = None,
    role_overrides: Mapping[int, str] | None = None,
    pitch_corners: Sequence[Sequence[float]] | None = None,
    homography: Sequence[Sequence[float]] | Sequence[float] | None = None,
    playing_area: Sequence[Sequence[float]] | None = None,
    striker_end: Sequence[float] | None = None,
    bowler_end: Sequence[float] | None = None,
) -> TrackingResult:
    """Track and annotate a clip, optionally restricting processing to source frame ranges."""
    input_path = Path(input_path)
    if not input_path.is_file():
        raise FileNotFoundError(f"Input video does not exist: {input_path}")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    ranges = sorted(frame_ranges or [])
    if any(start < 0 or end < start for start, end in ranges):
        raise ValueError("frame_ranges must contain non-negative inclusive ranges")
    if frame_ranges is not None and not ranges:
        raise ValueError("No frame ranges were selected for tracking")

    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        capture.release()
        raise ValueError(f"OpenCV could not open input video: {input_path}")

    fps = float(capture.get(cv2.CAP_PROP_FPS))
    if not np.isfinite(fps) or fps <= 0:
        fps = 25.0
    output_video = output_dir / "annotated.mp4"
    video_temp = output_dir / "annotated.temp.mp4"
    mp4v_temp = output_dir / "annotated.mp4v.mp4"
    output_json = output_dir / f"{input_path.stem}_tracks.json" if save_json else None
    json_temp = output_json.with_suffix(output_json.suffix + ".tmp") if output_json else None
    writer: cv2.VideoWriter | None = None
    json_stream = None
    success = False
    frame_index = 0
    processed = 0
    range_index = 0
    seen_track_ids: set[int] = set()
    player_tracker = tracker or PlayerTracker()
    classifier: RoleClassifier | None = None
    annotator: VideoAnnotator | None = None
    width = 0
    height = 0
    output_width = int(os.getenv("TRACK_OUTPUT_WIDTH", "1280"))
    frame_stride = int(os.getenv("YOLO_FRAME_STRIDE", "1"))
    min_track_frames = int(os.getenv("TRACK_MIN_FRAMES", "5"))
    frame_records: list[dict[str, object]] = []
    ball_observations: list[BallObservation] = []
    ball_tracker: BallTrajectoryTracker | None = None
    total_detections = 0
    stage_timings: dict[str, float] = {}
    encoding_warning: str | None = None
    started = time.monotonic()
    active_range = -1

    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if frame_ranges is not None:
                while range_index < len(ranges) and frame_index > ranges[range_index][1]:
                    range_index += 1
                if (
                    range_index >= len(ranges)
                    or frame_index < ranges[range_index][0]
                ):
                    frame_index += 1
                    continue
                if active_range != range_index:
                    active_range = range_index
                    reset = getattr(player_tracker, "reset_tracker", None)
                    if callable(reset):
                        reset()
                    if ball_tracker is not None:
                        ball_tracker.start_new_segment()

            height, width = frame.shape[:2]
            if output_width > 0 and width > output_width:
                scale = output_width / width
                frame_out = cv2.resize(
                    frame,
                    (output_width, max(1, int(round(height * scale)))),
                    interpolation=cv2.INTER_AREA,
                )
            else:
                frame_out = frame
            output_height = frame_out.shape[0]
            if classifier is None:
                classifier = RoleClassifier(fps, width, height, role_config)
                config = (
                    role_config
                    if isinstance(role_config, RoleClassifierConfig)
                    else RoleClassifierConfig(**dict(role_config or {}))
                )
                annotator = VideoAnnotator(output_width if output_width > 0 and width > output_width else width, output_height, config)
                if writer is None:
                    writer = cv2.VideoWriter(
                        str(mp4v_temp),
                        cv2.VideoWriter_fourcc(*"mp4v"),
                        fps,
                        (frame_out.shape[1], frame_out.shape[0]),
                    )
                    if not writer.isOpened():
                        raise RuntimeError(f"Could not create output video: {output_video}")
            frame_balls: list[BallObservation] = []
            if frame_stride <= 1 or processed % frame_stride == 0:
                detect_players_and_balls = getattr(
                    player_tracker, "track_frame_with_balls", None
                )
                if callable(detect_players_and_balls):
                    detections, ball_detections = detect_players_and_balls(frame)
                else:
                    detections = player_tracker.track_frame(frame)
                    ball_detections = []
                if ball_tracker is None:
                    ball_tracker = BallTrajectoryTracker(
                        fps,
                        width,
                        height,
                    )
                frame_balls = ball_tracker.update(ball_detections, frame_index)
                ball_observations.extend(frame_balls)
            else:
                detections = []
            namespaced_detections = []
            for detection in detections:
                track_id = detection.track_id
                if range_index > 0:
                    track_id = range_index * 1_000_000 + track_id
                namespaced_detections.append(
                    PersonDetection(
                        track_id=track_id,
                        bbox=detection.bbox,
                        confidence=detection.confidence,
                        foot_point=detection.foot_point,
                    )
                )
            players = classifier.update(namespaced_detections, frame_index)
            total_detections += len(players)
            frame_players = []
            for player in players:
                hsv_histogram, team_color = _torso_features(frame, player.bbox)
                frame_player = player.to_dict()
                frame_player["hsv_histogram"] = hsv_histogram
                frame_player["team_color"] = team_color
                frame_players.append(frame_player)
            frame_records.append({"frame_index": frame_index, "players": frame_players})
            for player in players:
                seen_track_ids.add(player.track_id)
            writer.write(frame_out)
            processed += 1
            frame_index += 1

        if processed == 0 or writer is None:
            raise ValueError("No frames were available in the selected tracking range")
        success = True
    finally:
        capture.release()
        if writer is not None:
            writer.release()
        if json_stream is not None:
            json_stream.close()
        if success:
            role_result = assign_video_roles(
                frame_records,
                pitch_corners=pitch_corners,
                homography=homography,
                playing_area=playing_area,
                striker_end=striker_end,
                bowler_end=bowler_end,
                image_size=(width, height),
                role_overrides=role_overrides,
            )
            frame_records = role_result["frames"]
            frame_players_by_index = {
                int(record["frame_index"]): record["players"]
                for record in role_result["frames"]
            }
            raw_capture = cv2.VideoCapture(str(mp4v_temp))
            annotated_writer = cv2.VideoWriter(
                str(video_temp),
                cv2.VideoWriter_fourcc(*"mp4v"),
                fps,
                (frame_out.shape[1], frame_out.shape[0]),
            )
            if not raw_capture.isOpened() or not annotated_writer.isOpened():
                raw_capture.release()
                annotated_writer.release()
                raise RuntimeError("Could not reopen tracking frames for role annotation")
            output_index = 0
            try:
                while True:
                    ok, raw_frame = raw_capture.read()
                    if not ok:
                        break
                    source_index = int(frame_records[output_index]["frame_index"])
                    output_players = []
                    for item in frame_players_by_index.get(source_index, []):
                        scale_x = raw_frame.shape[1] / width
                        scale_y = raw_frame.shape[0] / height
                        bbox = item["bbox"]
                        foot_point = item["foot_point"]
                        output_players.append(
                            ClassifiedPlayer(
                                track_id=int(item["track_id"]),
                                bbox=tuple(
                                    value * scale_x if index % 2 == 0 else value * scale_y
                                    for index, value in enumerate(bbox)
                                ),
                                confidence=float(item["confidence"]),
                                foot_point=(foot_point[0] * scale_x, foot_point[1] * scale_y),
                                speed_px_s=float(item.get("speed_px_s", 0)),
                                role=str(item["role"]),
                                team=item.get("team"),
                                team_color=tuple(item["team_color"]) if item.get("team_color") else None,
                                field_position=item.get("field_position"),
                            )
                        )
                    source_balls = [
                        ball for ball in ball_observations
                        if int(ball.frame_index) == source_index
                    ]
                    output_balls = [
                        BallObservation(
                            track_id=ball.track_id,
                            frame_index=ball.frame_index,
                            center_px=(ball.center_px[0] * raw_frame.shape[1] / width,
                                       ball.center_px[1] * raw_frame.shape[0] / height),
                            bbox=(ball.bbox[0] * raw_frame.shape[1] / width,
                                  ball.bbox[1] * raw_frame.shape[0] / height,
                                  ball.bbox[2] * raw_frame.shape[1] / width,
                                  ball.bbox[3] * raw_frame.shape[0] / height),
                            confidence=ball.confidence,
                            speed_px_s=ball.speed_px_s,
                        )
                        for ball in source_balls
                    ]
                    annotated_writer.write(
                        annotator.annotate(
                            raw_frame,
                            output_players,
                            show_roi=show_roi,
                            balls=output_balls,
                        )
                    )
                    output_index += 1
            finally:
                raw_capture.release()
                annotated_writer.release()
            if output_index != len(frame_records):
                raise RuntimeError("Role annotation frame count did not match tracking output")
            os.replace(video_temp, mp4v_temp)
            for record in frame_records:
                for player in record["players"]:
                    player.pop("hsv_histogram", None)
            h264_ok, h264_error = _encode_h264(mp4v_temp, output_video)
            if h264_ok:
                encoding = "h264"
            else:
                encoding = "mp4v"
                if mp4v_temp.exists():
                    os.replace(mp4v_temp, output_video)
                encoding_warning = (
                    "H.264 encoding failed; fallback mp4v video may not play in every browser. "
                    f"{h264_error or ''}".strip()
                )

            track_ids = set()
            frame_counts: dict[int, list[dict[str, object]]] = {}
            confidences: dict[int, list[float]] = {}
            last_by_id: dict[int, dict[str, object]] = {}
            for record in frame_records:
                for player in record["players"]:
                    track_id = int(player["track_id"])
                    track_ids.add(track_id)
                    frame_counts.setdefault(track_id, []).append(record)
                    confidences.setdefault(track_id, []).append(float(player["confidence"]))
                    last_by_id[track_id] = player

            track_stats = []
            for track_id in sorted(track_ids):
                records = frame_counts[track_id]
                frames_seen = len(records)
                if frames_seen < min_track_frames:
                    continue
                track_stats.append(
                    {
                        "track_id": track_id,
                        "first_frame": min(int(record["frame_index"]) for record in records),
                        "last_frame": max(int(record["frame_index"]) for record in records),
                        "frames_seen": frames_seen,
                        "avg_confidence": round(
                            sum(confidences[track_id]) / len(confidences[track_id]),
                            3,
                        ),
                    }
                )

            counts = [int(track["frames_seen"]) for track in track_stats]
            mean_frames = round(statistics.fmean(counts), 2) if counts else 0.0
            median_frames = round(statistics.median(counts), 2) if counts else 0.0
            tracks_under_5 = sum(1 for track_id, records in frame_counts.items() if len(records) < 5)

            id_switches = 0
            track_endpoints: dict[int, tuple[int, tuple[float, float]]] = {}
            for record in frame_records:
                frame_number = int(record["frame_index"])
                present = set()
                for player in record["players"]:
                    track_id = int(player["track_id"])
                    present.add(track_id)
                    point = (
                        float(player["foot_point"][0]),
                        float(player["foot_point"][1]),
                    )
                    track_endpoints[track_id] = (frame_number, point)

            ids_by_frame: dict[int, list[tuple[int, tuple[float, float]]]] = {}
            for record in frame_records:
                ids_by_frame[int(record["frame_index"])] = [
                    (int(player["track_id"]), (float(player["foot_point"][0]), float(player["foot_point"][1])))
                    for player in record["players"]
                ]
            for frame_number in sorted(ids_by_frame):
                current = ids_by_frame[frame_number]
                prior = ids_by_frame.get(frame_number - 1, [])
                prior_ids = {track_id for track_id, _ in prior}
                for current_id, current_point in current:
                    if current_id in prior_ids:
                        continue
                    if any(
                        __import__("math").hypot(current_point[0] - old_point[0], current_point[1] - old_point[1]) <= 10.0
                        for old_id, old_point in prior
                        if old_id not in present
                    ):
                        id_switches += 1

            tracks = [
                track for track in role_result["tracks"]
                if int(track["frames_seen"]) >= min_track_frames
            ]
            role_summary = role_result["summary"]
            role_summary["count"] = len(tracks)
            role_summary["per_role_counts"] = dict(
                Counter(str(track["role"]) for track in tracks)
            )
            role_summary["batter_id"] = next(
                (int(track["track_id"]) for track in tracks if track["role"] == "batter"),
                None,
            )
            role_summary["bowler_id"] = next(
                (int(track["track_id"]) for track in tracks if track["role"] == "bowler"),
                None,
            )
            if not role_summary["batter_id"]:
                role_summary["warnings"].append("No batter detected with reasonable confidence.")
            if not role_summary["bowler_id"]:
                role_summary["warnings"].append("No bowler detected with reasonable confidence.")
            delivery_analytics = analyze_deliveries(
                ball_observations,
                frame_records,
                tracks,
                fps,
                width,
                height,
            )
            if tracks_under_5:
                role_summary["warnings"].append(
                    f"{tracks_under_5} short tracks with fewer than 5 frames were filtered."
                )
            role_summary.update(
                {
                    "unique_track_ids": len(track_stats),
                    "mean_frames_per_track": mean_frames,
                    "median_frames_per_track": median_frames,
                    "tracks_shorter_than_5": tracks_under_5,
                    "id_switch_estimate": id_switches,
                }
            )
            summary = {
                "count": role_summary["count"],
                "unique_track_ids": len(track_stats),
                "mean_frames_per_track": mean_frames,
                "median_frames_per_track": median_frames,
                "tracks_shorter_than_5": tracks_under_5,
                "id_switch_estimate": id_switches,
                "per_role_counts": role_summary["per_role_counts"],
                "batter_id": role_summary["batter_id"],
                "bowler_id": role_summary["bowler_id"],
                "warnings": role_summary["warnings"],
                "coordinate_space": role_summary["coordinate_space"],
                "team_colors": role_summary["team_colors"],
                "role_window_frames": role_summary["role_window_frames"],
            }
            stage_timings["tracking_seconds"] = round(time.monotonic() - started, 3)
            stage_timings["encoding_seconds"] = round(time.monotonic() - started - stage_timings["tracking_seconds"], 3)
            payload = {
                "source": input_path.name,
                "fps": fps,
                "resolution": {"width": frame_out.shape[1], "height": frame_out.shape[0]},
                "source_resolution": {"width": width, "height": height},
                "frames_processed": processed,
                "frames": [
                    record
                    for record in frame_records
                    if any(
                        int(player["track_id"]) in {int(track["track_id"]) for track in tracks}
                        for player in record["players"]
                    )
                ],
                "tracks": tracks,
                "track_stats": track_stats,
                "summary": summary,
                "ball_observations": [
                    observation.to_dict() for observation in ball_observations
                ],
                "delivery_analytics": delivery_analytics,
                "detection": {
                    "model": str(player_tracker.weights_path),
                    "confidence": float(getattr(player_tracker, "confidence", 0.35)),
                    "imgsz": int(getattr(player_tracker, "imgsz", 960)),
                    "device": str(getattr(player_tracker, "device", "cpu")),
                    "frame_stride": frame_stride,
                    "avg_persons_per_frame": round(
                        total_detections / max(1, processed),
                        3,
                    ),
                },
                "encoding": {"codec": encoding, "warning": encoding_warning},
                "stage_timings": stage_timings,
            }
            if output_json is not None:
                output_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        elif mp4v_temp.exists():
            mp4v_temp.unlink()
        elif video_temp.exists():
            video_temp.unlink()

    return TrackingResult(
        annotated_video=output_video,
        json_path=output_json,
        frames_processed=processed,
        fps=fps,
        width=frame_out.shape[1] if success else width,
        height=frame_out.shape[0] if success else height,
        unique_tracks=len(track_ids),
        summary=summary if success else None,
        warning=encoding_warning,
    )
