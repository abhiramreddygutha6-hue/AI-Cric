<img src="frontend/public/aicric-logo.png" alt="AiCric logo" width="96" align="left">

# AiCric

Cricket analytics system: bowling, batting and fielding analysis from scorecard data and match video, with an AI assistant that suggests plans for upcoming matches and tournaments.

## Structure
- `backend/`: FastAPI, SQLAlchemy models, routes, services
- `frontend/`: React dashboard and chat UI (from Week 5)
- `ai_engine/`: video processing, detection, tracking, batting/bowling/fielding analysis, prediction
- `chatbot/`: knowledge base, retrieval, assistant
- `data/`, `storage/`: Cricsheet data and uploaded videos (git-ignored)
- `docs/`: features, API draft, schema notes

## Run (Week 1)
```bash
cp .env.example .env        # set a real POSTGRES_PASSWORD, and use it in DATABASE_URL too
docker compose up --build
# open http://localhost:8000/health  and  http://localhost:8000/docs
```
Tables are created automatically on startup.

Video jobs use FastAPI `BackgroundTasks`; interrupted `processing` jobs are marked failed on startup. A durable queue is needed if deployments require automatic retries, restart-surviving jobs, or multiple worker processes.

### Video preprocessing thresholds

`ShotDetectionSettings` and `CameraFilterSettings` are immutable dataclasses; pass an instance to the corresponding service to override defaults. Cut distances are normalized to 0–1 and use a rolling median + 4×MAD adaptive limit, with hard-cut floors of 0.38 (Bhattacharyya histogram) and 0.22 (mean grayscale difference). Gradual transitions inspect an 8-frame window and require cumulative histogram difference 0.28 and image difference 0.10. Invalid FPS falls back to 25.

Camera thresholds use 12 sampled frames per shot. A main view requires mean optical flow ≤1.6 pixels/frame, flow variance ≤1.2, ground ratio ≥0.25, centered tan-strip ratio ≥0.035, and strip coverage ≥0.55. Crowd rejection uses edge density ≥0.04, color variance ≥0.05, and ground ratio ≤0.45. Other defaults: close-up skin ratio 0.30; border-overlay score 0.12; low-entropy graphic limit 0.30; replay dHash distance ≤35 bits and match ratio ≥0.80 (at least 3 unique hashes); slow-motion duplicate-frame ratio ≥0.55 and per-shot mean-change threshold 0.06 across at least 3 frame pairs; near-duplicate pixel-difference limit 0.05. These are explainable heuristics, not a trained broadcast-camera model.

Run `python scripts/validate_clips.py <folder>` to print the clip quality table and write `clip_validation.csv` in that folder. `PASS` checks the configured heuristics only; manually verify that files show real cricket delivery footage. Pytest creates synthetic scenario clips under temporary directories; those fixtures are for algorithm tests, not Week 8 footage.

## Week 8: player detection and tracking

From the repository root, install the detector/tracker dependencies and run the CLI on a Week 7-preprocessed main-camera clip:

```powershell
& .\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
& .\backend\.venv\Scripts\python.exe .\scripts\run_week8.py --input .\path\to\delivery.mp4 --output-dir .\backend\storage\week8 --show-roi --save-json
```

The first run downloads `yolo11m.pt` (and falls back to `yolov8m.pt` if that model cannot be loaded). Outputs are `<clip>_annotated.mp4` and `<clip>_tracks.json`. For a folder, the CLI processes each supported video. Video roles are assigned by the pure `app.services.roles.assign_video_roles` function: per-clip k-means on torso HSV histograms separates jersey colors, then crease proximity and motion identify batter, bowler and wicketkeeper; other fielding-side players get a distance band from pitch center. A 30-frame majority window stabilizes labels. The annotated video draws each detection box, role, team color and fielder band. This remains a visual heuristic and should be checked against real clips.

Tracking metadata can include Week 9 calibration in `metadata.json`, either at the root or under `calibration` / `role_assignment`. `homography` is a 3x3 image-to-pitch transform; if only `pitch_corners` are supplied, order them as bowler-left, bowler-right, striker-right, striker-left. The resulting pitch coordinates use the bowler end at y=0 and striker end at y=1. Optional `playing_area`, `striker_end`, and `bowler_end` values further guide umpire exclusion and role assignment. Without calibration, roles fall back to image coordinates and the tracking summary warns that they are less reliable.

Manual role corrections are stored in `role_overrides` by `(video_id, track_id)` and applied after automatic assignment on subsequent tracking runs. The table is added automatically at startup; edit a role with `PATCH /api/videos/{video_id}/tracks/{track_id}/role`.

### Week 8 runtime and configuration

- Install pinned CPU-compatible packages with `& .\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt`.
- NumPy is pinned below 2.0 and OpenCV below 4.12 because Ultralytics 8.4, Torch/torchvision, LapX and NumPy 1.26/ OpenCV 4.11 are compatible in this Windows environment.
- The default model is `backend\models\yolov8n.pt`. Override it with `YOLO_MODEL_PATH`. If the file is absent, Ultralytics downloads `yolov8n.pt` on the first real run.
- Detection controls: `YOLO_CONF` (default `0.35`), `YOLO_IMGSZ` (default `960`), `YOLO_DEVICE` (default `auto`, use `cpu` or `cuda:0`), `YOLO_FRAME_STRIDE` (default `1`), `TRACK_OUTPUT_WIDTH` (default `1280`), and `TRACK_MIN_FRAMES` (default `5`).
- ByteTrack configuration is `backend/configs/bytetrack_cricket.yaml`. The player tracker creates one Ultralytics tracker per selected frame range, namespacing IDs as `{range_index}-{local_track_id}`. No ID is carried across a shot cut.
- Roles are whole-track heuristics, not learned player recognition. They work best with fixed, end-on or behind-the-bowler views. They can confuse moving fielders with bowlers, batters with similar stationary fielders, and wicketkeepers with non-strikers. Fast side-on cameras and crowd/replay/zoomed shots are unreliable.

For uploaded videos, call `POST /api/videos/{video_id}/track` after preprocessing reports `completed`; it queues tracking only over classified `MAIN_CAMERA` frame ranges. `GET /api/videos/{video_id}` exposes `tracking.status`, `tracking.error`, and the relative annotated-video/JSON paths. Tracking uses process-local FastAPI `BackgroundTasks`; the startup recovery marks interrupted tracking jobs failed so they can be started again. Use a durable queue when deployments require restart-surviving jobs, automatic retries, or multiple worker processes.

The tracking pipeline also detects COCO class 32 (`sports ball`) and associates visible detections into short pixel-space trajectories. The video details response includes `delivery_analytics` with continuous-trajectory candidates and cautious release/contact/fielding-event heuristics. These are not cricket-trained predictions: they do not establish legal deliveries, shot types, runs, wickets, pitch coordinates, or calibrated km/h. Treat them as review aids; camera calibration and a cricket-specific ball/action model are required for those outputs.

## Explore data
Download JSON from https://cricsheet.org/downloads/ into `data/cricsheet/`, then:
```bash
python scripts/explore_cricsheet.py data/cricsheet
```

## Tests
```bash
pip install -r backend/requirements.txt
pytest tests
```

On Windows PowerShell, run the focused Week 8 role and tracking tests from the repository root with:
```powershell
& .\backend\.venv\Scripts\python.exe -m pytest .\backend\tests\test_video_roles.py .\backend\tests\test_week8.py .\backend\tests\test_video_status.py -q
```

## Schedule
See the 18-week plan. Week 1 = setup, design, schema, data exploration.

## Week 2: import data and use the API
Cricsheet files go in `data/cricsheet/`. Reset the DB once if you ran Week 1 (a column was added):
```bash
docker compose down -v && docker compose up --build -d
docker compose exec backend python -m app.cli_import /data/cricsheet --limit 200   # drop --limit for everything
```
Then open http://localhost:8000/docs and try `GET /matches`, `GET /matches/{id}`, `GET /players?search=kohli`, `GET /teams`.

Upload your own match: `POST /import/scorecard` with a CSV (see `docs/sample_scorecard.csv`; `over` starts at 1) plus team1, team2 and match_date.

## Week 3: stats endpoints
- `GET /stats/bowlers/{player_id}`: balls, overs, runs, wickets, economy, average, strike rate, dot-ball %, boundary %, plus a `by_phase` split.
- `GET /stats/batters/{player_id}`: innings, runs, average, strike rate, dot-ball %, boundary %, 4s/6s, highest score, 50s/100s, dismissals by kind, plus `by_phase`.
- Optional filters on both: `phase` (powerplay/middle/death), `tournament`, `season` (year).
- Find a player id with `GET /players?search=bumrah`.
- Scoring rules are documented at the top of `backend/app/services/stats.py`.

## Week 4: rankings and matchups
- `GET /rankings/bowlers` and `GET /rankings/batters`: efficiency score (0-100) with per-metric components. Options: `min_balls` (default 120), `limit`, `phase`, `tournament`, `season`.
  - Bowler score: economy 35%, strike rate 25%, dot-ball % 25%, boundary % 15%.
  - Batter score: strike rate 30%, average 30%, boundary % 20%, dot-ball % 20% (lower is better).
  - Each metric is a percentile rank among qualified players, so a score is relative to the pool the filters create.
- `GET /matchups?bowler_id=&batter_id=`: head-to-head, overall and by phase.
- `GET /matchups/bowler/{id}` and `GET /matchups/batter/{id}`: how each opponent has fared (`min_balls`, `sort`, `limit`).
- Rankings are cached for 30 minutes and cleared after a scorecard upload. After using the CLI importer, restart the server.

## Week 5: dashboard (React)
Needs Node.js 20 or newer. With the backend running on port 8000:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. Pages: Dashboard, Rankings (filters: bowlers/batters, phase, season, min balls), Players (search), player detail (stats, phase charts, matchups), Matches and match detail, Upload (scorecard CSV).
The dev server forwards `/api/...` to the backend, so there is no CORS setup. The AI chat panel is added in Week 6.

## Week 6: AI assistant
- Backend: `POST /chat` uses Gemini first (then Anthropic if configured) with tools for imported player stats, matchups and rankings. It can also answer general cricket questions; replies distinguish imported AiCric data from Gemini's general knowledge.
- Frontend: the "Ask AiCric" button on every page opens the chat panel.
- Setup: `python -m pip install anthropic`, then in the terminal that runs the backend, before starting it:
  `$env:ANTHROPIC_API_KEY = "your-key"` (get a key at console.anthropic.com). Optional: `$env:ANTHROPIC_MODEL` to pick another model.
- Never commit your key. Keep it out of files in the repo.

### Free mode (no API key)
Without `ANTHROPIC_API_KEY` the assistant still works: it understands top bowlers/batters (by phase and season), a player's stats, and batter-vs-bowler records, and answers from your database. Set a key to unlock open-ended questions.

### Gemini
Get a key at https://aistudio.google.com (new accounts start on the free tier, with model-specific limits). In the terminal that runs the backend, before starting it:
`$env:GEMINI_API_KEY = "your-key"`. Optional: `$env:GEMINI_MODEL = "model-name"` (see the model list in AI Studio; default `gemini-flash-latest`).
Order of use: Gemini key, then Anthropic key, then free mode. If Gemini returns an error (for example the free-tier limit), the answer comes from free mode with a note.

## Stage C: usability and speed
- Global search in the header (players and teams), a Theme button (system, light, dark), and filters that are kept in the web address so a view can be shared.
- Export CSV buttons on Rankings, Roles and Matches. Metric names show a definition on hover. Pages show loading placeholders and fit small screens.
- Speed: the heavy rankings are calculated in the background when the backend starts and cached for 30 minutes. For larger data, add indexes once with `python -m app.cli_optimize` (run from the backend folder). Set `AICRIC_WARM=0` to turn the startup warm-up off.
