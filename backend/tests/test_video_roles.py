from app.services.roles import assign_video_roles


def _histogram(hue, saturation=3, value=3):
    histogram = [0.0] * (8 * 4 * 4)
    histogram[hue * 16 + saturation * 4 + value] = 1.0
    return histogram


def _player(track_id, point, jersey, *, neutral=False):
    return {
        "track_id": track_id,
        "bbox": [point[0] - 5, point[1] - 15, point[0] + 5, point[1]],
        "confidence": 0.9,
        "foot_point": list(point),
        "speed_px_s": 0.0,
        "hsv_histogram": _histogram(0, 0, 0) if neutral else _histogram(jersey),
        "team_color": [80, 80, 80] if neutral else ([0, 0, 220] if jersey == 0 else [220, 0, 0]),
    }


def _frames(frame_count=4, bad_batter_frame=None):
    frames = []
    for frame_index in range(frame_count):
        batter_point = (0.5, 0.94)
        if frame_index == bad_batter_frame:
            batter_point = (0.78, 0.66)
        players = [
            _player(1, batter_point, 0),
            _player(2, (0.5, 0.06), 4),
            _player(3, (0.5, 1.10), 4),
            _player(4, (0.82, 0.72), 4),
            _player(5, (0.5, 0.50), 0, neutral=True),
        ]
        if frame_index == bad_batter_frame:
            players.append(_player(6, (0.5, 0.94), 0))
        frames.append({"frame_index": frame_index, "players": players})
    return frames


def _assign(frames, **kwargs):
    result = assign_video_roles(
        frames,
        homography=[[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        window_size=3,
        **kwargs,
    )
    return result


def test_assigns_bowler_and_batter_at_opposite_ends_and_keeper_behind_stumps():
    result = _assign(_frames(4))
    roles = {track["track_id"]: track["role"] for track in result["tracks"]}

    assert roles[1] == "batter"
    assert roles[2] == "bowler"
    assert roles[3] == "wicketkeeper"
    assert roles[4] == "fielder"
    fielder = next(track for track in result["tracks"] if track["track_id"] == 4)
    assert fielder["team"]
    assert fielder["field_position"] == "mid"


def test_neutral_clothed_umpire_in_central_corridor_is_not_a_fielder():
    result = _assign(_frames(4))

    umpire = next(track for track in result["tracks"] if track["track_id"] == 5)
    assert umpire["role"] == "umpire"
    assert result["summary"]["per_role_counts"]["fielder"] == 1


def test_sliding_majority_prevents_one_bad_frame_from_changing_role():
    result = _assign(_frames(5, bad_batter_frame=2))
    frame = next(frame for frame in result["frames"] if frame["frame_index"] == 2)
    batter = next(player for player in frame["players"] if player["track_id"] == 1)

    assert batter["role"] == "batter"


def test_manual_role_override_is_applied_after_automatic_assignment():
    result = _assign(_frames(3), role_overrides={2: "other"})

    bowler = next(track for track in result["tracks"] if track["track_id"] == 2)
    assert bowler["role"] == "other"
    assert bowler["role_source"] == "manual"
    assert all(
        next(player for player in frame["players"] if player["track_id"] == 2)["role"] == "other"
        for frame in result["frames"]
    )


def test_missing_calibration_reports_image_coordinates_as_less_reliable():
    result = assign_video_roles(_frames(2))

    assert result["summary"]["coordinate_space"] == "image"
    assert any("less reliable" in warning for warning in result["summary"]["warnings"])


def test_pitch_corners_enable_pitch_coordinate_assignment():
    frames = _frames(3)
    for frame in frames:
        for player in frame["players"]:
            x, y = player["foot_point"]
            player["foot_point"] = [100 + 100 * x, 100 + 200 * y]
    result = assign_video_roles(
        frames,
        pitch_corners=[[100, 100], [200, 100], [200, 300], [100, 300]],
    )
    roles = {track["track_id"]: track["role"] for track in result["tracks"]}

    assert result["summary"]["coordinate_space"] == "pitch"
    assert roles[1] == "batter"
    assert roles[2] == "bowler"
    assert roles[3] == "wicketkeeper"
