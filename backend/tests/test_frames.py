from pathlib import Path

import cv2
import numpy as np

from app.services import frames as frames_module
from app.services.frames import extract_frames, probe


def make_clip(path: Path, seconds: int = 2, fps: int = 10, size=(640, 360)):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for i in range(seconds * fps):
        writer.write(np.full((size[1], size[0], 3), i % 255, dtype=np.uint8))
    writer.release()


def test_probe_and_extract(tmp_path):
    clip = tmp_path / "clip.mp4"
    make_clip(clip)
    info = probe(clip)
    assert info.width == 640 and info.height == 360
    assert round(info.duration_s) == 2
    written = extract_frames(clip, tmp_path / "frames", every_n_seconds=0.5)
    assert written == 4


def test_wide_video_is_downscaled(tmp_path):
    clip = tmp_path / "wide.mp4"
    make_clip(clip, size=(1920, 1080))
    extract_frames(clip, tmp_path / "frames", every_n_seconds=1.0, max_width=1280)
    sample = cv2.imread(str(next((tmp_path / "frames").glob("*.jpg"))))
    assert sample.shape[1] == 1280


def test_extract_frames_limits_output_to_inclusive_ranges(tmp_path):
    clip = tmp_path / "ranged.mp4"
    make_clip(clip, seconds=3, fps=10)

    written = extract_frames(
        clip,
        tmp_path / "frames",
        every_n_seconds=0.5,
        frame_ranges=[(10, 19)],
    )

    names = sorted(path.name for path in (tmp_path / "frames").glob("*.jpg"))
    assert written == 2
    assert names == ["0000010.jpg", "0000015.jpg"]


def test_extract_frames_samples_using_frame_timestamps(tmp_path, monkeypatch):
    class TimestampCapture:
        def __init__(self):
            self.read_count = 0

        def isOpened(self):
            return True

        def get(self, property_id):
            if property_id == cv2.CAP_PROP_FPS:
                return 10.0
            if property_id == cv2.CAP_PROP_POS_MSEC:
                return [0.0, 100.0, 600.0, 700.0][self.read_count - 1]
            return 0.0

        def read(self):
            if self.read_count == 4:
                return False, None
            frame = np.full((32, 32, 3), self.read_count, dtype=np.uint8)
            self.read_count += 1
            return True, frame

        def release(self):
            pass

    with monkeypatch.context() as patch:
        patch.setattr(
            frames_module.cv2,
            "VideoCapture",
            lambda _: TimestampCapture(),
        )
        written = extract_frames(
            tmp_path / "vfr.mp4",
            tmp_path / "frames",
            every_n_seconds=0.5,
        )

    names = sorted(path.name for path in (tmp_path / "frames").glob("*.jpg"))
    assert written == 2
    assert names == ["0000000.jpg", "0000002.jpg"]
