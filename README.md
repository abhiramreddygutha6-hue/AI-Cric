# AiCric

Cricket analytics with scorecard data, player rankings, an AI assistant, and video preprocessing/tracking.

## Local development

Start the backend from the `backend` directory:

```powershell
Push-Location .\backend
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

In another terminal, start the root React frontend:

```powershell
Push-Location .\frontend
npm run dev
```

Open <http://localhost:5173>. The Vite proxy forwards API requests to the backend on port 8000. The backend's active video router is `backend/app/videos.py`, registered by `backend/app/main.py`; `backend/app/routes/videos.py` is an unregistered legacy copy.

## Video filter tuning

Shot classification runs by default. For local development only, set
`STRICT_CAMERA_FILTER=false` before starting the backend to make the default
`auto` mode keep all detected shots. Shot classification still runs so frames
retain their labels; results are marked `filter_bypassed`. Do not use them to
judge camera quality or count clips as clean. The settings below are the
defaults in `ShotDetectionSettings` and `CameraFilterSettings`.

| Setting (default) | Raising it does | Lowering it does |
|---|---|---|
| `histogram_threshold` (0.38) | Requires a larger HSV histogram change for a hard cut; fewer cuts | Detects smaller histogram changes; more cuts |
| `frame_difference_threshold` (0.22) | Requires a larger pixel change for a hard cut; fewer cuts | Detects smaller pixel changes; more cuts |
| `histogram_frame_difference_floor` (0.07) | Requires more pixel change alongside a histogram cut | Allows histogram-only cuts with less pixel change |
| `adaptive_window` (15) | Uses a longer history; steadier but slower to adapt | Adapts faster but is more affected by local motion/noise |
| `mad_multiplier` (4.0) | Raises the adaptive cut limit; fewer detections | Lowers the limit; more sensitive cut detection |
| `gradual_window` (8) | Detects slower/longer transitions, with more risk of merging nearby changes | Detects only shorter transitions |
| `gradual_histogram_threshold` (0.28) | Requires stronger color-distribution change; fewer dissolve detections | Detects weaker color changes; more detections |
| `gradual_difference_threshold` (0.10) | Requires stronger image change across the transition | Detects weaker image changes |
| `fallback_fps` (25.0) | Makes estimated duration shorter when input FPS is invalid | Makes estimated duration longer when input FPS is invalid |
| `sample_count` (12) | Samples more of each shot (more robust, slower classification) | Samples fewer frames (faster, less representative) |
| `max_mean_flow` (1.6) | Allows more camera motion to pass as stable | Rejects more motion; stricter fixed-camera requirement |
| `max_flow_variance` (1.2) | Allows more inconsistent motion | Rejects more inconsistent motion |
| `min_ground_ratio` (0.25) | Requires more green/tan ground; fewer shots pass | Allows less visible ground; more shots pass |
| `min_pitch_strip_ratio` (0.035) | Requires a more visible centered pitch strip | Allows a weaker/narrower strip |
| `min_pitch_row_coverage` (0.55) | Requires the strip across more rows | Allows the strip across fewer rows |
| `crowd_min_edge_density` (0.04) | Makes crowd rejection less sensitive to edges | Rejects more edge-dense shots as crowd |
| `crowd_min_color_variance` (0.05) | Makes crowd rejection less sensitive to texture/color variation | Rejects more varied shots as crowd |
| `crowd_max_ground_ratio` (0.45) | Allows crowd rejection even when more ground is present | Restricts crowd rejection to shots with less ground |
| `close_up_skin_ratio` (0.30) | Requires more skin-colored area to flag a close-up | Flags close-ups with less skin-colored area |
| `border_overlay_threshold` (0.12) | Requires stronger border contrast to flag an overlay | Flags weaker border contrast as an overlay |
| `graphic_max_entropy` (0.30) | Allows busier low-entropy frames to be flagged as graphics | Flags only flatter/lower-entropy graphics |
| `graphic_max_edge_density` (0.12) | Allows more edges in a frame flagged as a graphic | Requires flatter graphics with fewer edges |
| `replay_hash_distance` (35) | Allows less-similar dHashes to match; more replay matches, with more false-positive risk | Requires closer perceptual matches |
| `replay_match_ratio` (0.80) | Requires more matched hashes; fewer replay flags | Flags replay with a lower match ratio |
| `replay_min_unique_hashes` (3) | Requires more distinct hashes before replay checks run | Runs replay checks on shorter/more static shots |
| `slow_motion_duplicate_ratio` (0.55) | Requires more near-duplicate frames; fewer slow-motion flags | Flags lower duplicate ratios |
| `slow_motion_change_threshold` (0.06) | Requires larger frame changes to count as distinct motion; fewer slow-motion flags | Counts smaller changes; more flags |
| `slow_motion_min_changes` (3) | Requires more distinct frame changes; fewer slow-motion flags | Allows fewer changes before flagging |
| `duplicate_pixel_difference` (0.05) | Counts more near-identical frame pairs as duplicates | Requires closer pixel matches |

## Project pages

- `/` — dashboard
- `/matches`, `/players`, `/rankings`, `/roles`, `/teams`, `/compare` — cricket analytics
- `/upload` — scorecard upload
- `/videos` — video upload and list
- `/videos/{id}` — preprocessing results, shot timeline, kept frames, and player-tracking status
- `/progress` — Weeks 1–8 project progress

Video uploads accept `strict` (main-camera shots only), `auto` (exclude crowd,
graphics, and replays), or `all` (keep every shot); `auto` is the default.
Deleting a video while its status is `processing` returns HTTP 409. Wait for
processing to finish before retrying deletion.

Weeks 1–6 statuses are editable in the root `progress.json`. Week 7 and Week 8 are checked from backend code and stored clips. The Week 8 quality heuristics cannot prove footage is genuine: after manually reviewing clips, add their SHA-256 values to `verified_real_clip_sha256` in `progress.json`. The current stored videos are synthetic duplicates and do not count as verified real delivery clips.

See [backend/README.md](./backend/README.md) for API, preprocessing, tracker, and test details.

