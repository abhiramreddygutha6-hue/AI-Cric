from __future__ import annotations

from collections import Counter, defaultdict
from math import acos, degrees, hypot

from cv.ball_tracker import BallObservation


def _distance_to_box(
    point: tuple[float, float],
    box: list[float],
) -> float:
    x, y = point
    x1, y1, x2, y2 = box
    dx = max(x1 - x, 0.0, x - x2)
    dy = max(y1 - y, 0.0, y - y2)
    return hypot(dx, dy)


def _nearest_role_player(
    players: list[dict],
    roles: dict[int, str],
    point: tuple[float, float],
    accepted_roles: set[str],
) -> tuple[int, float] | None:
    nearest = None
    for player in players:
        try:
            track_id = int(player["track_id"])
            box = [float(value) for value in player["bbox"]]
        except (KeyError, TypeError, ValueError):
            continue
        if len(box) != 4:
            continue
        role = roles.get(track_id, str(player.get("role", "")))
        if role not in accepted_roles:
            continue
        distance = _distance_to_box(point, box)
        if nearest is None or distance < nearest[1]:
            nearest = (track_id, distance)
    return nearest


def _turn_angle(
    first: BallObservation,
    middle: BallObservation,
    last: BallObservation,
) -> float:
    incoming = (
        middle.center_px[0] - first.center_px[0],
        middle.center_px[1] - first.center_px[1],
    )
    outgoing = (
        last.center_px[0] - middle.center_px[0],
        last.center_px[1] - middle.center_px[1],
    )
    first_length = hypot(*incoming)
    second_length = hypot(*outgoing)
    if first_length == 0 or second_length == 0:
        return 0.0
    cosine = (
        incoming[0] * outgoing[0] + incoming[1] * outgoing[1]
    ) / (first_length * second_length)
    return degrees(acos(max(-1.0, min(1.0, cosine))))


def analyze_deliveries(
    observations: list[BallObservation],
    frame_records: list[dict],
    tracks: list[dict],
    fps: float,
    frame_width: int,
    frame_height: int,
    max_gap_frames: int = 8,
) -> dict[str, object]:
    """Derive cautious event candidates from visible ball and person trajectories."""
    roles = {
        int(track["track_id"]): str(track.get("role", ""))
        for track in tracks
        if isinstance(track, dict) and track.get("track_id") is not None
    }
    players_by_frame = {
        int(record["frame_index"]): record.get("players", [])
        for record in frame_records
        if isinstance(record, dict) and record.get("frame_index") is not None
    }
    grouped: dict[int, list[BallObservation]] = defaultdict(list)
    for observation in observations:
        grouped[observation.track_id].append(observation)

    diagonal = hypot(frame_width, frame_height)
    deliveries = []
    for track_id, track_observations in sorted(grouped.items()):
        track_observations.sort(key=lambda item: item.frame_index)
        segments: list[list[BallObservation]] = []
        for observation in track_observations:
            if (
                not segments
                or observation.frame_index - segments[-1][-1].frame_index > max_gap_frames
            ):
                segments.append([])
            segments[-1].append(observation)

        for segment in segments:
            if len(segment) < 3:
                continue
            first, last = segment[0], segment[-1]
            speeds = [item.speed_px_s for item in segment[1:]]
            mean_confidence = sum(item.confidence for item in segment) / len(segment)
            events: list[dict[str, object]] = []

            nearest_bowler = _nearest_role_player(
                players_by_frame.get(first.frame_index, []),
                roles,
                first.center_px,
                {"bowler"},
            )
            if nearest_bowler is not None and nearest_bowler[1] <= diagonal * 0.12:
                events.append(
                    {
                        "type": "release_window_candidate",
                        "category": "bowling",
                        "frame_index": first.frame_index,
                        "time_s": round(first.frame_index / fps, 3),
                        "player_track_id": nearest_bowler[0],
                        "confidence": round(min(0.65, mean_confidence), 3),
                        "basis": "ball first became visible near the bowler track",
                    }
                )

            for index in range(1, len(segment) - 1):
                previous, current, following = segment[index - 1:index + 2]
                angle = _turn_angle(previous, current, following)
                if angle < 55.0:
                    continue
                nearest_batter = _nearest_role_player(
                    players_by_frame.get(current.frame_index, []),
                    roles,
                    current.center_px,
                    {"batter"},
                )
                if nearest_batter is not None and nearest_batter[1] <= diagonal * 0.08:
                    events.append(
                        {
                            "type": "possible_bat_contact",
                            "category": "batting",
                            "frame_index": current.frame_index,
                            "time_s": round(current.frame_index / fps, 3),
                            "player_track_id": nearest_batter[0],
                            "confidence": round(min(0.6, mean_confidence), 3),
                            "basis": "sharp ball-direction change near a batter track",
                            "direction_change_deg": round(angle, 1),
                        }
                    )
                    break

            for index in range(1, len(segment)):
                previous, current = segment[index - 1:index + 1]
                previous_dy = current.center_px[1] - previous.center_px[1]
                if index + 1 < len(segment):
                    next_dy = segment[index + 1].center_px[1] - current.center_px[1]
                    if previous_dy * next_dy < 0 and abs(previous_dy - next_dy) >= 12:
                        events.append(
                            {
                                "type": "vertical_direction_reversal_candidate",
                                "category": "bowling",
                                "frame_index": current.frame_index,
                                "time_s": round(current.frame_index / fps, 3),
                                "confidence": round(min(0.5, mean_confidence), 3),
                                "basis": "vertical screen-coordinate direction changed",
                            }
                        )
                        break

                if previous.speed_px_s > 0 and current.speed_px_s <= previous.speed_px_s * 0.4:
                    nearest_fielder = _nearest_role_player(
                        players_by_frame.get(current.frame_index, []),
                        roles,
                        current.center_px,
                        {"fielder", "wicketkeeper"},
                    )
                    if nearest_fielder is not None and nearest_fielder[1] <= diagonal * 0.08:
                        events.append(
                            {
                                "type": "possible_fielding_interaction",
                                "category": "fielding",
                                "frame_index": current.frame_index,
                                "time_s": round(current.frame_index / fps, 3),
                                "player_track_id": nearest_fielder[0],
                                "confidence": round(min(0.55, mean_confidence), 3),
                                "basis": "ball slowed near a fielder or wicketkeeper track",
                            }
                        )
                        break

            deliveries.append(
                {
                    "index": len(deliveries) + 1,
                    "ball_track_id": track_id,
                    "start_frame": first.frame_index,
                    "end_frame": last.frame_index,
                    "start_s": round(first.frame_index / fps, 3),
                    "end_s": round(last.frame_index / fps, 3),
                    "observations": len(segment),
                    "mean_detection_confidence": round(mean_confidence, 3),
                    "peak_speed_px_s": round(max(speeds, default=0.0), 2),
                    "trajectory": [
                        {
                            "frame_index": item.frame_index,
                            "time_s": round(item.frame_index / fps, 3),
                            "x_px": round(item.center_px[0], 2),
                            "y_px": round(item.center_px[1], 2),
                            "confidence": round(item.confidence, 3),
                            "speed_px_s": round(item.speed_px_s, 2),
                        }
                        for item in segment
                    ],
                    "events": events,
                }
            )

    warnings = [
        "Ball detection uses the general COCO sports-ball class, not a cricket-trained model.",
        "Event labels are uncalibrated visual heuristics and require human review.",
        "A continuous visible ball track is not proof of a legal delivery.",
        "Pixel speed is not calibrated to km/h; runs, wickets, shot types, and pitch coordinates are not inferred.",
    ]
    return {
        "status": "completed" if deliveries else "insufficient_ball_detections",
        "units": {"speed": "pixels/second"},
        "delivery_count": len(deliveries),
        "event_counts": dict(
            Counter(
                str(event["category"])
                for delivery in deliveries
                for event in delivery["events"]
            )
        ),
        "deliveries": deliveries,
        "warnings": warnings,
    }
