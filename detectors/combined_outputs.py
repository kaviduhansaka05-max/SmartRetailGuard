"""SmartRetailGuard web inference module adapted from the supplied detector."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import queue
import re
import subprocess
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

# Works even though this .py is INSIDE the COMBINED OUTPUTS folder.
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "processed_videos"
from model_paths import HAND_OBJECT_SOURCE, CHECKPOINT, weights as find_weights
VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".m4v", ".wmv"}
SKELETON = ((5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
            (5, 11), (6, 12), (11, 12), (11, 13), (13, 15),
            (12, 14), (14, 16))
# OpenCV BGR colours
GREEN = (35, 230, 60)      # tracked people
CYAN = (255, 230, 50)      # pose limbs
MAGENTA = (220, 40, 230)  # hip landmarks
ORANGE = (0, 180, 255)    # wrist landmarks
RED = (0, 0, 255)         # 100DOH hands
YELLOW = (0, 255, 255)    # 100DOH object candidates
WHITE = (255, 255, 255)

# An object prediction with near-identical geometry to a person prediction
# is likely the "human detected as object" error observed in testing.
# IMPORTANT: ordinary small objects inside a person box should NOT be removed.
PERSON_DUPLICATE_IOU = 0.45  # Experimental, not a learned object classifier.


def verify_100doh() -> None:
    if not HAND_OBJECT_SOURCE.is_file():
        raise FileNotFoundError(f"Missing 100DOH source:\n{HAND_OBJECT_SOURCE}")
    if not CHECKPOINT.is_file():
        raise FileNotFoundError(f"Missing 100DOH checkpoint:\n{CHECKPOINT}")
    code = HAND_OBJECT_SOURCE.read_text(encoding="utf-8-sig")
    if re.search(r"return\s+hand_dets\s*,\s*hand_dets\b", code):
        raise RuntimeError("100DOH still returns hands twice. In " +
                           str(HAND_OBJECT_SOURCE) +
                           ", change the final detect() return to: return hand_dets, obj_dets")


def overlaps(a, b) -> float:
    x1, y1 = max(float(a[0]), float(b[0])), max(float(a[1]), float(b[1]))
    x2, y2 = min(float(a[2]), float(b[2])), min(float(a[3]), float(b[3]))
    inter = max(0., x2 - x1) * max(0., y2 - y1)
    aa = max(0., float(a[2] - a[0])) * max(0., float(a[3] - a[1]))
    bb = max(0., float(b[2] - b[0])) * max(0., float(b[3] - b[1]))
    return inter / (aa + bb - inter + 1e-9)


def reject_person_lookalikes(objects, person_boxes, iou_threshold=PERSON_DUPLICATE_IOU):
    """Discard 100DOH object candidates that substantially duplicate a person.

    This compares *whole bounding boxes* using Intersection over Union (IoU).
    It deliberately does NOT reject every object contained in a person box:
    real products carried by someone will often lie inside their person box.
    This heuristic may still make mistakes, so keep the CSV filter counts.
    """
    retained = []
    rejected = 0
    for obj in objects:
        if any(overlaps(obj["xyxy"], person_box) >= iou_threshold
               for person_box in person_boxes):
            rejected += 1
        else:
            retained.append(obj)
    return retained, rejected


def pair_poses(person_boxes, pose_boxes, threshold: float = 0.20):
    """One-to-one IoU matching of pose results to tracked person boxes."""
    pairs = sorted(((overlaps(a, b), i, j)
                    for i, a in enumerate(person_boxes)
                    for j, b in enumerate(pose_boxes)), reverse=True)
    matched, people_used, poses_used = {}, set(), set()
    for score, i, j in pairs:
        if score < threshold:
            break
        if i not in people_used and j not in poses_used:
            matched[i] = (j, score)
            people_used.add(i)
            poses_used.add(j)
    return matched


def valid_point(xy, conf, i, threshold):
    return (i < len(xy) and i < len(conf)
            and np.isfinite(xy[i]).all() and np.isfinite(float(conf[i]))
            and float(conf[i]) >= threshold
            and float(xy[i][0]) > 1 and float(xy[i][1]) > 1)


def draw_skeleton(frame, xy, conf, threshold):
    for a, b in SKELETON:
        if valid_point(xy, conf, a, threshold) and valid_point(xy, conf, b, threshold):
            cv2.line(frame, tuple(xy[a].astype(int)), tuple(xy[b].astype(int)),
                     CYAN, 2, cv2.LINE_AA)
    for i in range(min(17, len(xy))):
        if valid_point(xy, conf, i, threshold):
            colour = ORANGE if i in (9, 10) else MAGENTA if i in (11, 12) else WHITE
            radius = 5 if i in (9, 10, 11, 12) else 3
            cv2.circle(frame, tuple(xy[i].astype(int)), radius, colour, -1, cv2.LINE_AA)


def detect_arrays(result, torch):
    if not isinstance(result, (tuple, list)) or len(result) < 2:
        raise RuntimeError("100DOH detect() must return (hand_dets, obj_dets)")
    arrays = []
    for name, value in (("hands", result[0]), ("objects", result[1])):
        if value is None:
            arr = np.empty((0, 10), dtype=np.float32)
        else:
            if isinstance(value, torch.Tensor):
                value = value.detach().cpu().numpy()
            arr = np.asarray(value)
            if not arr.size:
                arr = np.empty((0, 10), dtype=np.float32)
            elif arr.ndim == 1:
                arr = arr[None, :]
            if arr.ndim != 2 or arr.shape[1] < 5:
                raise ValueError(f"Unexpected 100DOH {name} shape: {arr.shape}")
        arrays.append(arr)
    if arrays[0].size and arrays[1].size and arrays[0].shape == arrays[1].shape:
        if np.array_equal(arrays[0], arrays[1]):
            raise RuntimeError("100DOH returned identical hand and object arrays. "
                               "Check detect() return hand_dets, obj_dets.")
    return arrays


def usable_boxes(array, w, h, conf, max_object_area=None):
    boxes, rejected = [], 0
    for row in array:
        try:
            x1, y1, x2, y2, score = map(float, row[:5])
        except (TypeError, ValueError):
            continue
        if not all(map(math.isfinite, (x1, y1, x2, y2, score))) or score < conf:
            continue
        if x2 <= x1 or y2 <= y1:
            continue
        x1, x2 = int(np.clip(round(x1), 0, w - 1)), int(np.clip(round(x2), 0, w - 1))
        y1, y2 = int(np.clip(round(y1), 0, h - 1)), int(np.clip(round(y2), 0, h - 1))
        if x2 <= x1 or y2 <= y1:
            continue
        area_ratio = (x2 - x1) * (y2 - y1) / float(w * h)
        if max_object_area is not None and area_ratio > max_object_area:
            rejected += 1
            continue
        boxes.append({"xyxy": (x1, y1, x2, y2), "score": score,
                      "area_ratio": area_ratio})
    return boxes, rejected


def draw_doh(frame, detections, label, colour):
    for candidate in detections:
        x1, y1, x2, y2 = candidate["xyxy"]
        cv2.rectangle(frame, (x1, y1), (x2, y2), colour, 2)
        cv2.putText(frame, f"{label} {candidate['score']:.2f}",
                    (x1, max(44, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, colour, 2, cv2.LINE_AA)


def mp4_writer(path, fps, w, h):
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"),
                             float(fps), (int(w), int(h)))
    if not writer.isOpened():
        raise RuntimeError(f"Cannot create MP4: {path}")
    return writer


