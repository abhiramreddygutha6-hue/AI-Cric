"""Pure role assignment for video tracks and scorecard-derived player roles."""

from collections import Counter, defaultdict, deque
from math import hypot

import numpy as np


VIDEO_ROLES = {"bowler", "batter", "wicketkeeper", "fielder", "umpire", "other"}
ROLE_WINDOW = 30


def _point_in_polygon(point, polygon):
    x, y = point
    inside = False
    for index, (x1, y1) in enumerate(polygon):
        x2, y2 = polygon[(index + 1) % len(polygon)]
        if (y1 > y) != (y2 > y):
            crossing_x = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < crossing_x:
                inside = not inside
    return inside


def _pitch_transform(pitch_corners, homography):
    if homography is not None:
        matrix = np.asarray(homography, dtype=float).reshape(3, 3)
        if not np.isfinite(matrix).all():
            raise ValueError("homography must contain finite values")
        return matrix
    if pitch_corners is None:
        return None
    if len(pitch_corners) != 4:
        raise ValueError("pitch_corners must contain four points")
    # Corner order: bowler-left, bowler-right, striker-right, striker-left.
    source = np.asarray(pitch_corners, dtype=float)
    if source.shape != (4, 2) or not np.isfinite(source).all():
        raise ValueError("pitch_corners must be four finite 2D points")
    target = ((0, 0), (1, 0), (1, 1), (0, 1))
    equations = []
    values = []
    for (x, y), (u, v) in zip(source, target):
        equations.extend(
            ((x, y, 1, 0, 0, 0, -u * x, -u * y),
             (0, 0, 0, x, y, 1, -v * x, -v * y))
        )
        values.extend((u, v))
    coefficients = np.linalg.solve(np.asarray(equations), np.asarray(values))
    return np.append(coefficients, 1.0).reshape(3, 3)


def _project(point, matrix):
    if matrix is None:
        return float(point[0]), float(point[1])
    projected = matrix @ np.asarray((point[0], point[1], 1.0))
    if abs(projected[2]) < 1e-12:
        raise ValueError("homography maps a player point to infinity")
    return float(projected[0] / projected[2]), float(projected[1] / projected[2])


def _histogram_feature(histogram):
    feature = np.asarray(histogram, dtype=float).reshape(-1)
    if feature.size == 0 or not np.isfinite(feature).all():
        return None
    total = float(feature.sum())
    return feature / total if total > 0 else None


def _is_neutral_clothing(histogram):
    values = _histogram_feature(histogram)
    if values is None or values.size != 8 * 4 * 4:
        return False
    hsv = values.reshape(8, 4, 4)
    near_black = hsv[:, :, 0].sum()
    near_white = hsv[:, :2, 3].sum()
    return float(near_black + near_white) >= 0.62


def _two_means(features):
    """Deterministic k-means (k=2) for normalized per-track HSV histograms."""
    if len(features) < 2:
        return {}
    ids = sorted(features)
    first = ids[0]
    second = max(ids[1:], key=lambda key: float(np.linalg.norm(features[first] - features[key])))
    if np.allclose(features[first], features[second]):
        return {}
    centers = np.stack((features[first], features[second]))
    labels = {}
    for _ in range(20):
        updated = {
            track_id: int(np.argmin(np.linalg.norm(centers - features[track_id], axis=1)))
            for track_id in ids
        }
        new_centers = np.stack(
            [
                np.mean([features[track_id] for track_id in ids if updated[track_id] == cluster], axis=0)
                if any(updated[track_id] == cluster for track_id in ids)
                else centers[cluster]
                for cluster in range(2)
            ]
        )
        if labels == updated and np.allclose(centers, new_centers):
            labels = updated
            break
        labels, centers = updated, new_centers
    return labels


def _distance(left, right):
    return hypot(left[0] - right[0], left[1] - right[1])


def _majority(history, previous):
    counts = Counter(history)
    top = max(counts.values())
    winners = {role for role, count in counts.items() if count == top}
    if previous in winners:
        return previous
    return next(role for role in reversed(history) if role in winners)


def _fielder_position(point, center, pitch_length):
    distance = _distance(point, center) / max(pitch_length, 1e-9)
    if distance <= 0.18:
        return "close"
    if distance <= 0.35:
        return "inner"
    if distance <= 0.55:
        return "mid"
    return "deep"


def assign_video_roles(
    frames,
    *,
    pitch_corners=None,
    homography=None,
    playing_area=None,
    striker_end=None,
    bowler_end=None,
    image_size=None,
    window_size=ROLE_WINDOW,
    role_overrides=None,
):
    """Assign stable cricket roles to frame records without accessing video or a database.

    Each player record may contain an ``hsv_histogram`` (8x4x4 torso histogram),
    ``team_color`` (BGR mean), ``foot_point``, and ``speed_px_s``. Positions are
    transformed to pitch coordinates when calibration is provided; otherwise pixel
    coordinates are used and the summary explicitly reports reduced reliability.
    """
    if window_size < 1:
        raise ValueError("window_size must be at least one")
    transform = _pitch_transform(pitch_corners, homography)
    records = [
        {
            **frame,
            "players": [dict(player) for player in frame.get("players", [])],
        }
        for frame in frames
    ]

    features_by_track = defaultdict(list)
    color_by_track = defaultdict(list)
    neutral_by_track = defaultdict(list)
    for frame in records:
        for player in frame["players"]:
            track_id = int(player["track_id"])
            point = player.get("foot_point")
            if point is None or len(point) != 2:
                raise ValueError(f"track {track_id} is missing a 2D foot_point")
            player["_role_point"] = _project(point, transform)
            histogram = player.get("hsv_histogram")
            feature = _histogram_feature(histogram) if histogram is not None else None
            if feature is not None:
                features_by_track[track_id].append(feature)
            if player.get("team_color") is not None:
                color_by_track[track_id].append(tuple(player["team_color"]))
            neutral_by_track[track_id].append(
                _is_neutral_clothing(histogram) if histogram is not None else False
            )

    neutral_tracks = {
        track_id
        for track_id, values in neutral_by_track.items()
        if values and sum(values) / len(values) >= 0.5
    }
    mean_features = {
        track_id: np.mean(samples, axis=0)
        for track_id, samples in features_by_track.items()
        if samples and track_id not in neutral_tracks
    }
    team_ids = _two_means(mean_features)
    track_colors = {
        track_id: [int(round(value)) for value in np.mean(samples, axis=0)]
        for track_id, samples in color_by_track.items()
        if samples
    }

    all_points = [
        player["_role_point"]
        for frame in records
        for player in frame["players"]
    ]
    if not all_points:
        return {
            "frames": records,
            "tracks": [],
            "summary": {
                "count": 0,
                "per_role_counts": {},
                "warnings": ["No tracked players were available for role assignment."],
                "coordinate_space": "pitch" if transform is not None else "image",
            },
        }
    if transform is None:
        if image_size is not None:
            width, height = (float(value) for value in image_size)
            if width <= 0 or height <= 0:
                raise ValueError("image_size dimensions must be positive")
            default_bowler_end = (width / 2, 0.0)
            default_striker_end = (width / 2, height)
        else:
            min_x = min(point[0] for point in all_points)
            max_x = max(point[0] for point in all_points)
            min_y = min(point[1] for point in all_points)
            max_y = max(point[1] for point in all_points)
            width, height = max(max_x - min_x, 1.0), max(max_y - min_y, 1.0)
            default_bowler_end = (min_x + width / 2, min_y)
            default_striker_end = (min_x + width / 2, max_y)
    else:
        default_bowler_end, default_striker_end = (0.5, 0.0), (0.5, 1.0)
    striker = tuple(striker_end) if striker_end is not None else default_striker_end
    bowler = tuple(bowler_end) if bowler_end is not None else default_bowler_end
    pitch_center = (
        (striker[0] + bowler[0]) / 2,
        (striker[1] + bowler[1]) / 2,
    )
    direction = (striker[0] - bowler[0], striker[1] - bowler[1])
    direction_length = max(hypot(*direction), 1e-9)
    end_separation = _distance(striker, bowler)
    behind_stumps = (
        striker[0] + direction[0] / direction_length * end_separation * 0.08,
        striker[1] + direction[1] / direction_length * end_separation * 0.08,
    )
    corridor_half_width = (
        0.12
        if transform is not None
        else (float(image_size[0]) * 0.04 if image_size is not None else max(width * 0.12, 1.0))
    )
    projected_playing_area = (
        [_project(point, transform) for point in playing_area]
        if playing_area is not None
        else None
    )
    # Infer the batting team's color from tracks consistently nearest the striker's crease.
    batting_votes = Counter()
    for frame in records:
        eligible = [
            player for player in frame["players"]
            if int(player["track_id"]) in team_ids
            and int(player["track_id"]) not in neutral_tracks
        ]
        if eligible:
            nearest = min(eligible, key=lambda player: _distance(player["_role_point"], striker))
            batting_votes[team_ids[int(nearest["track_id"])]] += 1
    batting_team = batting_votes.most_common(1)[0][0] if batting_votes else None
    fielding_team = 1 - batting_team if batting_team is not None else None

    histories = defaultdict(lambda: deque(maxlen=window_size))
    motion_history = defaultdict(lambda: deque(maxlen=4))
    previous_roles = {}
    assignments = defaultdict(list)
    override_map = dict(role_overrides or {})
    invalid_overrides = {
        track_id: role for track_id, role in override_map.items() if role not in VIDEO_ROLES
    }
    if invalid_overrides:
        raise ValueError(f"Unsupported role overrides: {invalid_overrides}")

    for frame in records:
        players = frame["players"]
        by_track = {int(player["track_id"]): player for player in players}
        current_frame_index = int(frame.get("frame_index", 0))
        for track_id, player in by_track.items():
            motion_history[track_id].append((current_frame_index, player["_role_point"]))
        ineligible_umpires = set()
        for track_id, player in by_track.items():
            point = player["_role_point"]
            neutral = track_id in neutral_tracks
            inside_area = (
                _point_in_polygon(point, projected_playing_area)
                if projected_playing_area is not None
                else False
            )
            central_corridor = (
                min(bowler[1], striker[1]) - end_separation * 0.05
                <= point[1]
                <= max(bowler[1], striker[1]) + end_separation * 0.05
                and abs(point[0] - pitch_center[0]) <= corridor_half_width
            )
            if neutral and (not inside_area or central_corridor):
                ineligible_umpires.add(track_id)

        candidates = [
            player for track_id, player in by_track.items()
            if track_id not in ineligible_umpires and track_id in team_ids
        ]
        batting_players = [
            player for player in candidates
            if team_ids[int(player["track_id"])] == batting_team
        ]
        fielding_players = [
            player for player in candidates
            if team_ids[int(player["track_id"])] == fielding_team
        ]
        batter = min(
            batting_players,
            key=lambda player: _distance(player["_role_point"], striker),
            default=None,
        )
        bowler_candidates = fielding_players
        moving_bowlers = []
        for player in bowler_candidates:
            track_id = int(player["track_id"])
            trajectory = motion_history[track_id]
            if len(trajectory) < 3:
                continue
            if trajectory[-1][0] != current_frame_index or trajectory[-1][0] - trajectory[-2][0] > 2:
                continue
            prior = trajectory[-2][1]
            current = trajectory[-1][1]
            speed = float(player.get("speed_px_s", 0))
            movement = (current[0] - prior[0], current[1] - prior[1])
            toward_pitch = (
                movement[0] * (pitch_center[0] - prior[0])
                + movement[1] * (pitch_center[1] - prior[1])
            ) > 0
            if speed >= 12 and toward_pitch:
                moving_bowlers.append(player)
        if moving_bowlers:
            nearest_bowler_distance = min(
                _distance(player["_role_point"], bowler)
                for player in bowler_candidates
            )
            nearby_motion = [
                player for player in moving_bowlers
                if _distance(player["_role_point"], bowler)
                <= nearest_bowler_distance + end_separation * 0.2
            ]
            if nearby_motion:
                bowler_candidates = nearby_motion
        selected_bowler = min(
            bowler_candidates,
            key=lambda player: _distance(player["_role_point"], bowler),
            default=None,
        )
        keeper = min(
            fielding_players,
            key=lambda player: _distance(player["_role_point"], behind_stumps),
            default=None,
        )
        for track_id, player in by_track.items():
            role = "other"
            field_position = None
            if track_id in ineligible_umpires:
                role = "umpire"
            elif track_id in team_ids:
                team = team_ids[track_id]
                if player is batter:
                    role = "batter"
                elif player is selected_bowler:
                    role = "bowler"
                elif player is keeper:
                    role = "wicketkeeper"
                elif team == fielding_team:
                    role = "fielder"
                    field_position = _fielder_position(
                        player["_role_point"],
                        pitch_center,
                        end_separation,
                    )
            history = histories[track_id]
            previous = previous_roles.get(track_id, role)
            history.append(role)
            stable_role = _majority(history, previous)
            previous_roles[track_id] = stable_role
            player["role"] = override_map.get(track_id, stable_role)
            player["role_source"] = "manual" if track_id in override_map else "heuristic"
            if track_id in team_ids:
                player["team"] = f"team_{team_ids[track_id] + 1}"
                player["team_color"] = track_colors.get(track_id)
            else:
                player.pop("team", None)
                player.pop("team_color", None)
            if field_position is not None:
                player["field_position"] = field_position
            else:
                player.pop("field_position", None)
            player.pop("_role_point", None)
            assignments[track_id].append(player)

    track_summaries = []
    for track_id, observations in assignments.items():
        roles = Counter(str(player["role"]) for player in observations)
        positions = Counter(
            str(player["field_position"])
            for player in observations
            if player.get("field_position") is not None
        )
        role = roles.most_common(1)[0][0]
        if track_id in override_map:
            role = override_map[track_id]
        confidence = roles[role] / max(1, len(observations))
        track_summaries.append(
            {
                "track_id": track_id,
                "role": role,
                "role_confidence": round(confidence, 3),
                "reason": (
                    "Manually overridden"
                    if track_id in override_map
                    else f"Most frequent role in {len(observations)} observed frames"
                ),
                "frames_seen": len(observations),
                "first_frame": min(int(frame.get("frame_index", 0)) for frame in records
                                   if any(int(player["track_id"]) == track_id for player in frame["players"])),
                "last_frame": max(int(frame.get("frame_index", 0)) for frame in records
                                  if any(int(player["track_id"]) == track_id for player in frame["players"])),
                "role_source": "manual" if track_id in override_map else "heuristic",
                "team": f"team_{team_ids[track_id] + 1}" if track_id in team_ids else None,
                "team_color": track_colors.get(track_id) if track_id in team_ids else None,
                "field_position": positions.most_common(1)[0][0] if positions else None,
            }
        )
    role_counts = Counter(track["role"] for track in track_summaries)
    team_colors = {}
    for cluster in range(2):
        samples = [
            track_colors[track_id]
            for track_id, team_id in team_ids.items()
            if team_id == cluster and track_id in track_colors
        ]
        if samples:
            team_colors[f"team_{cluster + 1}"] = [
                int(round(value))
                for value in np.mean(samples, axis=0)
            ]
    warnings = []
    if transform is None:
        warnings.append(
            "Pitch calibration unavailable; role positions use image coordinates and are less reliable."
        )
    if not team_ids:
        warnings.append("Two distinct jersey-color teams could not be separated for this clip.")
    if not batting_votes:
        warnings.append("Batting and fielding sides could not be inferred from jersey colors.")
    summary = {
        "count": len(track_summaries),
        "per_role_counts": dict(role_counts),
        "batter_id": next((track["track_id"] for track in track_summaries if track["role"] == "batter"), None),
        "bowler_id": next((track["track_id"] for track in track_summaries if track["role"] == "bowler"), None),
        "warnings": warnings,
        "coordinate_space": "pitch" if transform is not None else "image",
        "team_colors": team_colors,
        "role_window_frames": window_size,
    }
    track_summaries.sort(key=lambda track: int(track["track_id"]))
    return {"frames": records, "tracks": track_summaries, "summary": summary}

MIN_FACED = 150     # balls faced for a player to count as a batter
MIN_BOWLED = 180    # balls bowled (30 overs) for a player to count as a bowler


def average_positions(rows):
    """rows: (match_id, innings, batter_id, non_striker_id) in ball order.
    A player's position is the order in which they first appear at the crease in an innings."""
    totals, cur, order = {}, None, []
    for match_id, innings, batter, non_striker in rows:
        if (match_id, innings) != cur:
            cur, order = (match_id, innings), []
        for pid in (batter, non_striker):
            if pid is not None and pid not in order:
                order.append(pid)
                t = totals.setdefault(pid, [0, 0])
                t[0] += len(order)
                t[1] += 1
    return {pid: s / n for pid, (s, n) in totals.items()}


def batting_role(avg_position):
    if avg_position is None:
        return None
    if avg_position <= 2.0:
        return "opener"
    if avg_position <= 4.0:
        return "top order"
    if avg_position <= 6.5:
        return "middle order"
    return "lower order"


def bowling_role(powerplay, middle, death):
    total = powerplay + middle + death
    if total <= 0:
        return None
    if death / total >= 0.30:
        return "death specialist"
    if powerplay / total >= 0.40:
        return "new-ball bowler"
    return "middle-overs bowler"


def classify(p):
    """p: balls_faced, balls_bowled, avg_position (or None), powerplay, middle, death (balls bowled)."""
    faced, bowled, pos = p["balls_faced"], p["balls_bowled"], p.get("avg_position")
    bat_ok, bowl_ok = faced >= MIN_FACED, bowled >= MIN_BOWLED
    bat_near = not bat_ok and faced >= MIN_FACED * 0.5
    bowl_near = not bowl_ok and bowled >= MIN_BOWLED * 0.5
    reasons = []
    if bat_ok and bowl_ok:
        kind = "all-rounder"
        label = "Batting all-rounder" if pos is not None and pos <= 5.5 else "Bowling all-rounder"
        if faced < MIN_FACED * 1.5:
            reasons.append(f"only {faced} balls faced")
        if bowled < MIN_BOWLED * 1.5:
            reasons.append(f"only {bowled} balls bowled")
    elif bat_ok:
        kind, label = "batter", "Batter"
        if bowl_near:
            reasons.append(f"also bowled {bowled} balls, close to the all-rounder threshold")
    elif bowl_ok:
        kind, label = "bowler", "Bowler"
        if bat_near:
            reasons.append(f"also faced {faced} balls, close to the all-rounder threshold")
    else:
        kind, label = "unclassified", "Not enough data"
    return {
        "type": kind, "label": label,
        "batting_role": batting_role(pos) if faced >= MIN_FACED * 0.5 else None,
        "bowling_role": bowling_role(p.get("powerplay", 0), p.get("middle", 0), p.get("death", 0)) if bowled >= MIN_BOWLED * 0.5 else None,
        "needs_review": bool(reasons), "reasons": reasons,
        "balls_faced": faced, "balls_bowled": bowled,
    }
