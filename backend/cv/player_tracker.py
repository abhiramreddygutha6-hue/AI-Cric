from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from cv.ball_tracker import BallDetection


@dataclass(frozen=True)
class PersonDetection:
    track_id: int
    bbox: tuple[float, float, float, float]
    confidence: float
    foot_point: tuple[float, float]


class PlayerTracker:
    """Track person detections with Ultralytics ByteTrack."""

    def __init__(
        self,
        model: Any | None = None,
        weights: Sequence[str] | None = None,
        tracker_config: Path | None = None,
    ) -> None:
        default_weights = Path(os.getenv(
            "YOLO_MODEL_PATH",
            str(Path(__file__).resolve().parents[1] / "models" / "yolov8n.pt"),
        ))
        self.tracker_config = tracker_config or (
            Path(__file__).resolve().parents[1]
            / "configs"
            / "bytetrack_cricket.yaml"
        )
        if not self.tracker_config.is_file():
            raise FileNotFoundError(f"ByteTrack configuration not found: {self.tracker_config}")
        self.weights_path = default_weights
        self.confidence = float(os.getenv("YOLO_CONF", "0.35"))
        self.imgsz = int(os.getenv("YOLO_IMGSZ", "960"))
        self.device = os.getenv("YOLO_DEVICE", "cpu" if not os.getenv("YOLO_DEVICE") else os.getenv("YOLO_DEVICE"))
        self.model = model if model is not None else self._load_model(
            weights or (str(default_weights),)
        )

    @staticmethod
    def _load_model(weights: Sequence[str]) -> Any:
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise RuntimeError(
                "Ultralytics is required for tracking. Install backend/requirements.txt."
            ) from exc

        failures: list[str] = []
        for weight in weights:
            try:
                weight_path = Path(weight)
                if weight_path.is_absolute() and not weight_path.is_file():
                    model = YOLO("yolov8n.pt")
                else:
                    model = YOLO(weight)
                if not Path(weight).is_file():
                    ckpt = getattr(model, "ckpt_path", None)
                    if ckpt:
                        default_path = Path(__file__).resolve().parents[1] / "models" / "yolov8n.pt"
                        default_path.parent.mkdir(parents=True, exist_ok=True)
                        if Path(ckpt).resolve() != default_path.resolve():
                            import shutil
                            shutil.copy2(str(ckpt), str(default_path))
                return model
            except Exception as exc:  # model files may be absent or unavailable offline
                failures.append(f"{weight}: {exc}")
        details = "; ".join(failures)
        raise RuntimeError(f"Could not load any configured YOLO model ({details})")

    @staticmethod
    def _to_numpy(value: Any) -> np.ndarray:
        if hasattr(value, "detach"):
            value = value.detach()
        if hasattr(value, "cpu"):
            value = value.cpu()
        if hasattr(value, "numpy"):
            value = value.numpy()
        return np.asarray(value)

    def _track_frame(
        self,
        frame: np.ndarray,
        classes: list[int],
        detect_balls: bool,
    ) -> tuple[list[PersonDetection], list[BallDetection]]:
        """Return person tracks and optional COCO sports-ball detections."""
        if frame is None or frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("track_frame expects a non-empty BGR image")

        height, width = frame.shape[:2]
        scale = min(1.0, max(float(self.imgsz) / max(height, width), 1.0))
        inference_width = max(1, int(round(width * scale)))
        inference_height = max(1, int(round(height * scale)))
        if inference_width != width or inference_height != height:
            inference_frame = np.ascontiguousarray(
                __import__("cv2").resize(
                    frame,
                    (inference_width, inference_height),
                    interpolation=__import__("cv2").INTER_AREA,
                )
            )
        else:
            inference_frame = frame

        results = self.model.track(
            inference_frame,
            classes=classes,
            imgsz=self.imgsz,
            conf=min(self.confidence, 0.1) if detect_balls else self.confidence,
            device=self.device,
            tracker=str(self.tracker_config),
            persist=True,
            verbose=False,
        )
        if not results:
            return []

        boxes = results[0].boxes
        if boxes is None:
            return [], []
        xyxy = self._to_numpy(boxes.xyxy).reshape(-1, 4)
        if len(xyxy) == 0:
            return [], []
        classes_found = (
            self._to_numpy(boxes.cls).reshape(-1)
            if getattr(boxes, "cls", None) is not None
            else np.zeros(len(xyxy), dtype=np.int64)
        )
        track_ids = (
            self._to_numpy(boxes.id).reshape(-1)
            if getattr(boxes, "id", None) is not None
            else np.full(len(xyxy), -1)
        )
        confidences = self._to_numpy(boxes.conf).reshape(-1)
        if (
            len(classes_found) != len(xyxy)
            or len(track_ids) != len(xyxy)
            or len(confidences) != len(xyxy)
        ):
            raise RuntimeError("Detector returned inconsistent box, class, ID, and confidence counts")

        detections: list[PersonDetection] = []
        ball_detections: list[BallDetection] = []
        scale_x = width / inference_width
        scale_y = height / inference_height
        for box, class_id, track_id, confidence in zip(
            xyxy, classes_found, track_ids, confidences
        ):
            x1, y1, x2, y2 = (float(value) for value in box)
            x1, x2 = x1 * scale_x, x2 * scale_x
            y1, y2 = y1 * scale_y, y2 * scale_y
            if int(class_id) == 32:
                if detect_balls and float(confidence) >= 0.1:
                    ball_detections.append(
                        BallDetection(
                            bbox=(x1, y1, x2, y2),
                            confidence=float(confidence),
                        )
                    )
            elif int(class_id) == 0:
                if int(track_id) < 0:
                    raise RuntimeError(
                        "Ultralytics returned person boxes without tracker IDs; "
                        "cannot produce persistent tracks."
                    )
                if float(confidence) >= self.confidence:
                    detections.append(
                        PersonDetection(
                            track_id=int(track_id),
                            bbox=(x1, y1, x2, y2),
                            confidence=float(confidence),
                            foot_point=((x1 + x2) / 2.0, y2),
                        )
                    )
        return detections, ball_detections

    def track_frame(self, frame: np.ndarray) -> list[PersonDetection]:
        """Return person boxes and persistent tracker IDs for one BGR frame."""
        people, _ = self._track_frame(frame, classes=[0], detect_balls=False)
        return people

    def track_frame_with_balls(
        self,
        frame: np.ndarray,
    ) -> tuple[list[PersonDetection], list[BallDetection]]:
        """Detect players and COCO sports balls in one model inference."""
        return self._track_frame(frame, classes=[0, 32], detect_balls=True)

    def reset_tracker(self) -> None:
        """Start a new ByteTrack state instead of carrying IDs across a shot cut."""
        try:
            setattr(self.model, "predictor", None)
        except (AttributeError, TypeError):
            pass
        predictor = getattr(self.model, "predictor", None)
        if predictor is not None:
            for attr in ("trackers", "tracker"):
                if hasattr(predictor, attr):
                    try:
                        setattr(predictor, attr, None)
                    except (AttributeError, TypeError):
                        pass
