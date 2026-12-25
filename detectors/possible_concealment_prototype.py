"""SmartRetailGuard web inference module adapted from the supplied detector."""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import queue
import re
import threading
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

# This module exists beside this new script in your working LOCAL FYP project.
# Its tested functionality remains untouched.
from . import combined_outputs as base

ROOT = base.ROOT
HERE = Path(__file__).resolve().parent
RESULTS = HERE / "possible_concealment_batch_results"

# BGR drawing colours
GREEN = (35, 230, 60)
RED = (0, 0, 255)
YELLOW = (0, 255, 255)
CYAN = (255, 255, 0)
PURPLE = (220, 75, 200)
ORANGE = (0, 165, 255)
WHITE = (255, 255, 255)

# ALL thresholds below are unvalidated engineering starting points.
# Tune on development videos, then evaluate on different held-out videos.
MIN_OBSERVATIONS = 3          # repeated real predictions before a review event is possible
MAX_TRACK_GAP_SECONDS = 1.00  # re-associate object boxes during short detection gaps
MISSING_BEFORE_REVIEW_SECONDS = 0.22
HAND_GUIDED_MAX_REVIEW_GAP_SECONDS = 2.75  # stop reusing stale hand/item evidence
PERSON_HAND_EVENT_COOLDOWN_SECONDS = 3.00  # deduplicate fractured item tracks
ENGINE_VERSION = "v6core_binary_counter_veto_v9"
ALERT_STATUS = "POSSIBLE_SHOPLIFTING"
CLEAR_STATUS = "NO_SHOPLIFTING_ALERT"
MIN_MOVEMENT_PERSON_HEIGHT = 0.045  # from first observed position
MAX_OBJECT_AREA = 0.10       # inherited experimental full-frame size filter
HAND_DISTANCE_PERSON_WIDTH = 0.16

# Pocket/clothing review uses a separate, weaker evidence pathway.
# These settings must NOT be adjusted using the held-out evaluation videos.
POCKET_NEAR_ZONE_PERSON_HEIGHT = 0.075  # permitted gap to pose-estimated clothing/waist region
POCKET_SINGLE_BOX_MIN_CONF = 0.50  # one-box cases require additional 100DOH hand corroboration
POCKET_WRIST_ENTRY_FRAMES = 2     # wrist must visit the estimated zone on >=2 frames
POCKET_MAX_ALERT_DELAY_SECONDS = 1.50  # expiry after item candidate last seen

# CONSERVATIVE NORMAL-HANDLING VETO (v9): NOT a second strict positive gate.
# Only explicit contradictory evidence blocks a v6 proposal; missing measurements
# never become a rejection. These figures are experimental, not calibrated.
NORMAL_MIN_REAL_SAMPLES = 4
NORMAL_SAMPLE_WINDOW_SECONDS = 1.25
NORMAL_STATIONARY_OBJECT_HEIGHT = 0.025
NORMAL_MOVING_WRIST_HEIGHT = 0.085
NORMAL_REQUIRES_SAMPLE_SPAN_SECONDS = 0.18
# A single detected item is too weak to distinguish a pocket event from a
# 100DOH false positive. All other v6 proposal pathways are retained.
NORMAL_REQUIRE_TWO_OBSERVATIONS = True


def center(box):
    return ((float(box[0]) + float(box[2])) / 2,
            (float(box[1]) + float(box[3])) / 2)


def length(box):
    return max(1., math.hypot(float(box[2]) - float(box[0]),
                              float(box[3]) - float(box[1])))


def distance(a, b):
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def distance_to_box(pt, box):
    x, y = pt
    return distance(pt, (min(max(x, box[0]), box[2]),
                         min(max(y, box[1]), box[3])))


def inside(pt, box):
    return box[0] <= pt[0] <= box[2] and box[1] <= pt[1] <= box[3]


def bounded_box(coords, w, h):
    x1, y1, x2, y2 = coords
    x1, x2 = max(0, int(x1)), min(w - 1, int(x2))
    y1, y2 = max(0, int(y1)), min(h - 1, int(y2))
    return (x1, y1, x2, y2)


def soft_person_contains(pt, box, margin=0.08):
    x1, y1, x2, y2 = map(float, box)
    pad_x = (x2 - x1) * margin
    pad_y = (y2 - y1) * margin
    return (x1 - pad_x <= pt[0] <= x2 + pad_x and
            y1 - pad_y <= pt[1] <= y2 + pad_y)


def body_regions(person_box, xy, conf, min_keypoint_conf):
    """Produce pose-derived *approximate* body regions, not detected pockets.

    Besides the original central waist zone, two asymmetric side-pocket zones
    are anchored at the corresponding hip landmark. Their purpose is to handle
    trousers-side concealment movements in oblique CCTV views. All proportions
    below are experimental and should be calibrated on development clips only.
    """
    x1, y1, x2, y2 = map(float, person_box)
    width, height = x2-x1, y2-y1
    if width <= 1 or height <= 1:
        return {}
    if not (base.valid_point(xy, conf, 11, min_keypoint_conf) and
            base.valid_point(xy, conf, 12, min_keypoint_conf)):
        return {}
    left_hip = np.asarray(xy[11], dtype=float)
    right_hip = np.asarray(xy[12], dtype=float)
    mid = (left_hip + right_hip) / 2
    # Central region remains for backwards compatibility and belt/pouch access.
    waist = (mid[0]-.39*width, mid[1]-.12*height,
             mid[0]+.39*width, mid[1]+.27*height)
    # Side-specific regions are wider on the OUTER side of each hip.
    # In most front-view poses COCO 11=left hip, 12=right hip. Use image x
    # ordering to find outer sides, as mirrored footage may reverse orientation.
    hip_points = sorted([left_hip, right_hip], key=lambda p: p[0])
    left_screen, right_screen = hip_points
    left_side = (left_screen[0]-.29*width, left_screen[1]-.14*height,
                 left_screen[0]+.12*width, left_screen[1]+.28*height)
    right_side = (right_screen[0]-.12*width, right_screen[1]-.14*height,
                  right_screen[0]+.29*width, right_screen[1]+.28*height)
    zones = {
        "left_side_pocket_region": tuple(map(float,left_side)),
        "right_side_pocket_region": tuple(map(float,right_side)),
        "waist_or_pocket_region": tuple(map(float,waist)),
    }
    if (base.valid_point(xy, conf, 5, min_keypoint_conf) and
            base.valid_point(xy, conf, 6, min_keypoint_conf)):
        shoulders = (np.asarray(xy[5]) + np.asarray(xy[6])) / 2.0
        torso = (min(shoulders[0],mid[0])-.23*width,
                 shoulders[1]+.10*height,
                 max(shoulders[0],mid[0])+.23*width,
                 mid[1]-.075*height)
        if torso[3]>torso[1]:
            zones["torso_clothing_region"] = tuple(map(float,torso))
    return zones


def bag_owners(persons, bag_boxes):
    """Associate a visibly detected COCO bag with a nearby person by geometry.

    This is NOT robust ownership recognition. A crowded scene may yield errors.
    Ultralytics COCO classes: backpack 24, handbag 26, suitcase 28.
    """
    for bag in bag_boxes:
        bc = center(bag["xyxy"])
        possible = [(distance(bc, center(p["box"])), pid)
                    for pid, p in persons.items()
                    if soft_person_contains(bc, p["box"], 0.35)]
        if possible:
            _, pid = min(possible)
            persons[pid]["zones"]["detected_bag_region"] = bag["xyxy"]
    return persons


def match_hand_object_candidates(objects, persons, hands):
    """Object candidates -> nearest plausible wrist/person (not proven contact).

    A 100DOH object must pass the person's approximate area and be close to a
    pose wrist and/or an actual 100DOH hand bounding box. The latter alone does
    not establish physical grip; the 'association' is explicitly tentative.
    """
    assigned = []
    for obj in objects:
        oc = center(obj["xyxy"])
        best = None
        for pid, person in persons.items():
            if not soft_person_contains(oc, person["box"], 0.09):
                continue
            pw = max(1., person["box"][2] - person["box"][0])
            limit = max(18., HAND_DISTANCE_PERSON_WIDTH * pw)
            for side, wrist in person["wrists"].items():
                d = distance_to_box(wrist, obj["xyxy"])
                if d > limit:
                    continue
                # Prefer agreement with a visible hand box where possible.
                hand_d = min((distance_to_box(wrist, h["xyxy"]) for h in hands), default=float("inf"))
                if hands and hand_d > 1.5 * limit:
                    continue
                if best is None or d < best[0]:
                    best = (d, pid, side)
        if best is not None:
            _, pid, side = best
            wrist = persons[pid]["wrists"][side]
            # A hand box independently predicted by 100DOH strengthens, but does
            # not prove, the hand-item association. Store it for the weaker rule.
            person_width = max(1., persons[pid]["box"][2] - persons[pid]["box"][0])
            support_limit = max(16., HAND_DISTANCE_PERSON_WIDTH * person_width)
            corroborated = any(distance_to_box(wrist, hand["xyxy"]) <= support_limit
                               and distance_to_box(center(hand["xyxy"]), obj["xyxy"]) <= support_limit
                               for hand in hands)
            assigned.append({"box": obj["xyxy"], "confidence": obj["score"],
                             "person_id": pid, "hand": side, "center": oc,
                             "hand_box_supported": bool(corroborated)})
    return assigned


@dataclass
class CandidateTrack:
    """Real (not synthetic) object observations and a separate wrist episode."""
    item_id: int
    person_id: int
    first_frame: int
    first_center: tuple
    last_frame: int
    last_center: tuple
    last_box: tuple
    last_hand: str = ""
    last_wrist: tuple | None = None
    observed_count: int = 1
    best_confidence: float = 0.0
    hand_box_supported: bool = False
    best_movement: float = 0.0
    last_zone: str = ""
    last_zone_frame: int = -1
    near_region: str = ""
    near_region_frame: int = -1
    observed_history: list = field(default_factory=list)
    zone_visits: dict = field(default_factory=dict)
    alert_emitted: bool = False
    last_reason: str = ""
    # Count all rejection reasons instead of overwriting the last reason.
    rejection_counts: dict = field(default_factory=dict)
    # REAL co-observations only. Never predict missing product locations.
    motion_samples: list = field(default_factory=list)


class ConcealmentReviewEngine:
    """Human-review rule engine. Does not classify theft or establish intent.

    Three explicit evidence levels:
    - MULTI_CUE_SEQUENCE: observed item movement into a region, disappearance,
      followed by a wrist withdrawal.
    - HAND_GUIDED_GAP: a real item was seen at this hand; the object detector
      then lost it, while the same wrist subsequently approached and left an
      estimated pocket/clothing/bag region. Object location in gap is UNKNOWN.
    - LIMITED_EVIDENCE_POCKET: item first appears in/near an estimated region,
      then detection ends and wrist withdraws; lower confidence in interaction.

    A one-frame candidate can seed a LOW-evidence interaction only with high
    score + independently predicted hand-box support. Never draws fake items.
    """
    PRIORITY = ("detected_bag_region", "left_side_pocket_region",
                "right_side_pocket_region", "waist_or_pocket_region",
                "torso_clothing_region")

    def __init__(self, fps):
        self.fps = max(1.,float(fps))
        self.max_gap = max(2,round(MAX_TRACK_GAP_SECONDS*self.fps))
        self.min_missing = max(3,round(MISSING_BEFORE_REVIEW_SECONDS*self.fps))
        self.max_review_gap = max(self.min_missing,round(HAND_GUIDED_MAX_REVIEW_GAP_SECONDS*self.fps))
        self.cooldown = max(2,round(PERSON_HAND_EVENT_COOLDOWN_SECONDS*self.fps))
        self.tracks = {}
        self.next_id = 1
        self.events = []
        self.last_review_by_hand = {}
        self.expired_diagnostics = []
        self.normal_vetoes = []
        self.counts={"normal_handling_vetoes":0,"started_tracks":0,"reassociated":0,
                     "hand_guided_events":0,"multi_cue_events":0,
                     "limited_pocket_events":0,"suppressed_duplicates":0}

    @classmethod
    def region_of(cls, point, person):
        for name in cls.PRIORITY:
            rect=person.get("zones",{}).get(name)
            if rect is not None and inside(point,rect):
                return name
        return ""

    @classmethod
    def near_region(cls, point, person):
        height=max(1.,person["box"][3]-person["box"][1])
        margin=max(9.,.055*height)
        for name in cls.PRIORITY:
            rect=person.get("zones",{}).get(name)
            if rect is not None and distance_to_box(point,rect)<=margin:
                return name
        return ""

    def _reason(self,t,reason):
        t.last_reason=reason
        t.rejection_counts[reason]=t.rejection_counts.get(reason,0)+1

    def _match(self,frame,candidates,persons):
        """Match *real* object detections with wrist-corrected associations."""
        options=[]
        for ci,c in enumerate(candidates):
            person=persons[c["person_id"]]
            height=max(1.,person["box"][3]-person["box"][1])
            for t in self.tracks.values():
                gap=frame-t.last_frame
                if (t.alert_emitted or c["person_id"]!=t.person_id or
                    c["hand"]!=t.last_hand or not 1<=gap<=self.max_gap):
                    continue
                ratio=length(c["box"])/length(t.last_box)
                if not .34<=ratio<=3.5:
                    continue
                raw_distance=distance(t.last_center,c["center"])
                wrist=person.get("wrists",{}).get(t.last_hand)
                adjusted_distance=raw_distance
                if wrist is not None and t.last_wrist is not None:
                    hypothetical=(t.last_center[0]+wrist[0]-t.last_wrist[0],
                                  t.last_center[1]+wrist[1]-t.last_wrist[1])
                    adjusted_distance=distance(hypothetical,c["center"])
                gate=max(30.,.10*height+3.*gap)
                best=min(raw_distance,adjusted_distance)
                if best>gate:
                    continue
                iou=base.overlaps(t.last_box,c["box"])
                score=1.-best/gate+.45*iou-.035*gap
                options.append((score,t.item_id,ci))
        matches,used_tracks,used_candidates={},set(),set()
        for score,tid,ci in sorted(options,reverse=True):
            if tid in used_tracks or ci in used_candidates:
                continue
            matches[ci]=tid
            used_tracks.add(tid);used_candidates.add(ci)
            self.counts["reassociated"]+=1
        return matches

    def _record_wrist_regions(self, frame, t, person):
        """Track real wrist visits and withdrawals in body-relative coordinates.

        Fixes v5: a wrist can depart from a hip while remaining inside an
        oversized moving waist rectangle. Anchor distances use the *current*
        pose-estimated hip/bag centres, not a frozen image coordinate. No wrist
        position is ever promoted to a product detection.
        """
        wrist = person.get("wrists", {}).get(t.last_hand)
        if wrist is None:
            self._reason(t, "pose_wrist_unavailable")
            return
        height = max(1., person["box"][3] - person["box"][1])
        enter_dist = max(10., .028 * height)
        exit_dist = max(22., .08 * height)
        # Anchor-relative retreat must be substantial for the visible person.
        retreat_distance = max(24., .075 * height)
        retreat_travel = max(24., .065 * height)
        for name, rect in person.get("zones", {}).items():
            anchor = person.get("anchors", {}).get(name, center(rect))
            d = distance_to_box(wrist, rect)
            anchor_d = distance(wrist, anchor)
            z = t.zone_visits.setdefault(name, {
                "near_streak": 0, "first_visit": -1, "last_visit": -1,
                "outside_before_visit": False, "withdrawal_frame": -1,
                "withdrawal_method": "", "first_distance": None,
                "min_distance": float("inf"), "nearest_anchor_distance": float("inf"),
                "nearest_anchor_frame": -1, "nearest_wrist": None,
                "wrist_travel_after_visit": 0.0,
            })
            z["min_distance"] = min(z["min_distance"], d)
            if z["first_distance"] is None:
                z["first_distance"] = d
            if d >= exit_dist and z["first_visit"] < 0:
                z["outside_before_visit"] = True

            # Pocket visits use either direct rectangle proximity or a hip-
            # anchored contact. For torso/bags keep rectangle proximity only.
            pocket = name in ("left_side_pocket_region", "right_side_pocket_region",
                              "waist_or_pocket_region")
            close_to_anchor = pocket and anchor_d <= max(24., .155 * height)
            contact = d <= enter_dist or close_to_anchor
            if contact:
                z["near_streak"] += 1
                if z["near_streak"] >= POCKET_WRIST_ENTRY_FRAMES:
                    if z["first_visit"] < 0:
                        z["first_visit"] = frame
                    z["last_visit"] = frame
                    if anchor_d < z["nearest_anchor_distance"]:
                        z["nearest_anchor_distance"] = anchor_d
                        z["nearest_anchor_frame"] = frame
                        z["nearest_wrist"] = tuple(wrist)
            elif d > enter_dist * 1.5 and not close_to_anchor:
                z["near_streak"] = 0

            if z["first_visit"] >= 0 and z["withdrawal_frame"] < 0:
                # Method 1: left the estimated rectangle with hysteresis.
                if d >= exit_dist and frame > z["last_visit"]:
                    z["withdrawal_frame"] = frame
                    z["withdrawal_method"] = "left_zone_rectangle"
                # Method 2: wrist retreats from hip anchor but remains within
                # the generous region; this was silently missed by v5.
                elif (pocket and z["nearest_wrist"] is not None
                      and frame >= z["nearest_anchor_frame"] + 2
                      and anchor_d - z["nearest_anchor_distance"] >= retreat_distance
                      and distance(wrist, z["nearest_wrist"]) >= retreat_travel):
                    z["withdrawal_frame"] = frame
                    z["withdrawal_method"] = "hip_relative_wrist_retreat"
                    z["wrist_travel_after_visit"] = round(
                        distance(wrist, z["nearest_wrist"]), 2)

    def _eligible(self,t):
        return (t.observed_count>=2 or
                (t.best_confidence>=.55 and t.hand_box_supported))

    def _select_event(self,frame,t,person):
        missing=frame-t.last_frame
        if missing<self.min_missing:
            self._reason(t,"waiting_for_object_gap")
            return None
        if missing>self.max_review_gap:
            self._reason(t,"object_evidence_expired")
            return None
        if not self._eligible(t):
            self._reason(t,"insufficient_object_observations")
            return None
        if not person.get("wrists") or not person.get("zones"):
            self._reason(t,"pose_or_body_region_missing")
            return None
        x1,y1,x2,y2=person["box"]
        fw,fh=person.get("frame_size",(0,0))
        wrist=person["wrists"].get(t.last_hand)
        if wrist is None:
            self._reason(t,"associated_wrist_missing")
            return None
        # v5 hard-rejected the *whole* person when any bounding-box edge was
        # near the camera border. CCTV often crops feet/head: the rule blocked
        # hundreds of decisions despite a visible wrist and pocket. Cropping
        # is now a diagnostic quality warning, not an automatic veto. Still
        # reject a wrist that is itself outside the actual captured image.
        if fw>0 and fh>0 and not (0 <= wrist[0] < fw and 0 <= wrist[1] < fh):
            self._reason(t,"associated_wrist_outside_frame")
            return None
        scale=max(1.,y2-y1)
        movement=t.best_movement>=max(12.,MIN_MOVEMENT_PERSON_HEIGHT*scale)
        events=[]
        for idx,name in enumerate(self.PRIORITY):
            # The last real object may have been observed in a bag. Don't let
            # an overlapping waist region masquerade as the observed bag.
            if t.last_zone=="detected_bag_region" and name!="detected_bag_region":
                continue
            z=t.zone_visits.get(name)
            if not z or z["first_visit"]<0 or z["withdrawal_frame"]<0:
                continue
            # Object has to have been observed before the wrist withdrawal.
            if z["withdrawal_frame"]<=t.last_frame:
                continue
            # The hand must have visited the region *after item evidence began*.
            if z["last_visit"]<t.first_frame:
                continue
            # A withdrawal may be either leaving the actual rectangle, or a
            # measured hip-relative wrist retreat while the moving rectangle
            # still contains the hand. A current, visible wrist is mandatory.
            method = z.get("withdrawal_method", "")
            rect=person["zones"].get(name)
            if rect is None or not method:
                continue
            if method == "left_zone_rectangle" and distance_to_box(wrist,rect)<max(22.,.08*scale):
                continue
            if method == "hip_relative_wrist_retreat" and not name.endswith("pocket_region") and name != "waist_or_pocket_region":
                continue
            # Avoid stale withdrawals lingering long after the interaction.
            if frame - z["withdrawal_frame"] > max(3, round(.65*self.fps)):
                continue
            item_observed_inside=(t.last_zone==name and
                                  t.last_zone_frame>=t.last_frame-max(2,round(.18*self.fps)))
            item_observed_near=(t.near_region==name and
                                t.near_region_frame>=t.last_frame-max(2,round(.20*self.fps)))
            if t.observed_count>=MIN_OBSERVATIONS and movement and item_observed_inside:
                level="MULTI_CUE_SEQUENCE"
                reason="multiple observed item boxes near region, then lost and wrist withdrew"
                rank=0
            elif z["outside_before_visit"] and z["last_visit"]>=t.first_frame:
                # During an object-detection gap, the wrist can approach a
                # pocket later than the last *real* visible item observation.
                level="HAND_GUIDED_GAP"
                reason="real item seen at hand before wrist entered, then left region during object gap"
                rank=1
            elif (item_observed_near and t.hand_box_supported and
                  name!="detected_bag_region"):
                level="LIMITED_EVIDENCE_POCKET"
                reason="item observed near clothing; detection stopped and wrist withdrew"
                rank=2
            else:
                continue
            # Torso/body interactions are easy to confuse with simply lowering
            # a held item from chest height toward a trouser pocket. Do NOT
            # trigger an early torso event if this wrist has merely STARTED
            # inside the chest zone and moved AWAY from it. For torso, a
            # credible entry from outside must precede withdrawal. Pocket/bag
            # logic remains separate, so the later pocket sequence can finish.
            if name=="torso_clothing_region":
                if not z["outside_before_visit"]:
                    continue
                if not (item_observed_near or item_observed_inside):
                    continue
                # If the hand has descended to the hip/pocket area, leaving
                # the upper torso is not yet evidence of concealment there.
                # Keep the episode alive for a genuine pocket withdrawal.
                hip = person.get("anchors", {}).get("waist_or_pocket_region")
                if hip is not None and wrist[1] >= hip[1] - .09 * scale:
                    continue
            # Prefer more spatially specific bag/side-pocket regions over a
            # broad torso region when both are ready in the same episode.
            events.append((idx,rank,name,level,reason))
        if not events:
            reason="no_stable_region_entry_and_wrist_withdrawal"
            if any(z.get("first_visit",-1)>=0 for z in t.zone_visits.values()):
                reason="region_visited_but_no_qualifying_withdrawal_or_trajectory"
            self._reason(t,reason)
            return None
        _,_,name,level,reason=min(events)
        return level,name,reason

    def _clear_normal_handling_veto(self, frame, t, person, region, level):
        """Only reject a v6 proposal on *positive evidence against* a held item.

        A 100DOH object may be a stationary product lying on a counter that
        happens to overlap a moving wrist. Four genuine model observations
        showing a stationary object while the wrist travels strongly support
        that interpretation. Crucially: lacking samples or an inconclusive
        trajectory DOES NOT veto a proposed concealment event, unlike v7/v8.

        This is a visual contradiction check, NOT a learned normal classifier.
        It cannot determine payment status, actual theft, or item ownership.
        """
        details = {"frame": int(frame), "person_id": t.person_id,
                   "item_candidate_id": t.item_id, "region": region,
                   "proposal": level, "observations": t.observed_count}
        if NORMAL_REQUIRE_TWO_OBSERVATIONS and t.observed_count < 2:
            details["reason"] = "only_one_unverified_object_prediction"
            return True, details

        if t.observed_count == 2 and t.best_confidence < .50:
            details["reason"] = "two_low_confidence_object_predictions"
            return True, details

        cutoff = t.last_frame - round(NORMAL_SAMPLE_WINDOW_SECONDS * self.fps)
        samples = [x for x in t.motion_samples if x["frame"] >= cutoff]
        if len(samples) < NORMAL_MIN_REAL_SAMPLES:
            return False, details
        span = (samples[-1]["frame"] - samples[0]["frame"]) / self.fps
        if span < NORMAL_REQUIRES_SAMPLE_SPAN_SECONDS:
            return False, details
        # Require a stable object across multiple observations, while the
        # associated wrist clearly moves. This catches the counter-handling
        # mismatch without imposing the previous v7/v8 co-motion gate on ALL
        # real concealment proposals.
        object_points = [x["object"] for x in samples]
        wrists = [x["wrist"] for x in samples if x["wrist"] is not None]
        if len(wrists) < NORMAL_MIN_REAL_SAMPLES:
            return False, details
        object_spread = max(distance(a, b) for a in object_points for b in object_points)
        wrist_spread = max(distance(a, b) for a in wrists for b in wrists)
        height = max(1., float(person["box"][3] - person["box"][1]))
        object_limit = max(9., NORMAL_STATIONARY_OBJECT_HEIGHT * height)
        wrist_limit = max(28., NORMAL_MOVING_WRIST_HEIGHT * height)
        details.update({"real_sample_count": len(samples),
                        "sample_span_seconds": round(span, 3),
                        "object_spread_pixels": round(object_spread, 2),
                        "wrist_spread_pixels": round(wrist_spread, 2),
                        "object_stationary_limit": round(object_limit, 2),
                        "wrist_motion_limit": round(wrist_limit, 2)})
        if object_spread <= object_limit and wrist_spread >= wrist_limit:
            details["reason"] = "object_stationary_while_wrist_moves_counter_like"
            return True, details
        return False, details

    def update(self,frame,persons,candidates):
        matched=self._match(frame,candidates,persons)
        annotated,events,observed=[],[],set()
        for ci,c in enumerate(candidates):
            pid=c["person_id"]
            person=persons[pid]
            zone=self.region_of(c["center"],person)
            near=zone or self.near_region(c["center"],person)
            tid=matched.get(ci)
            wrist=person.get("wrists",{}).get(c["hand"])
            if tid is None:
                tid=self.next_id;self.next_id+=1
                t=CandidateTrack(item_id=tid,person_id=pid,first_frame=frame,
                    first_center=c["center"],last_frame=frame,
                    last_center=c["center"],last_box=c["box"],
                    last_hand=c["hand"],last_wrist=wrist)
                self.tracks[tid]=t
                self.counts["started_tracks"]+=1
            else:
                t=self.tracks[tid]
                if frame-t.last_frame>max(2,self.min_missing):
                    # Detector reacquired the item: do not reuse an earlier
                    # wrist visit as evidence of a fresh disappearance.
                    t.zone_visits.clear()
                t.last_frame=frame
                t.last_center=c["center"]
                t.last_box=c["box"]
                t.last_wrist=wrist
                t.observed_count+=1
            observed.add(tid)
            t.best_confidence=max(t.best_confidence,float(c["confidence"]))
            t.hand_box_supported|=bool(c.get("hand_box_supported",False))
            t.best_movement=max(t.best_movement,distance(t.first_center,c["center"]))
            # These describe the LAST real observation, not an old zone from
            # a prior prediction. Otherwise stale 'detected_bag_region' could
            # prohibit all pocket paths for the remainder of a track.
            t.last_zone, t.last_zone_frame = zone, (frame if zone else -1)
            t.near_region, t.near_region_frame = near, (frame if near else -1)
            t.observed_history.append({"frame":frame,"box":list(map(int,c["box"])),
                                       "region":zone,"confidence":round(float(c["confidence"]),3)})
            t.observed_history=t.observed_history[-40:]
            # These coordinates are REAL predictions on the same source frame.
            t.motion_samples.append({"frame":frame,
                                     "object":tuple(c["center"]),
                                     "wrist":tuple(wrist) if wrist is not None else None})
            t.motion_samples=t.motion_samples[-90:]
            annotated.append({**c,"item_id":tid,"zone":zone,"near_region":near,
                              "confirmed_candidate":t.observed_count>=MIN_OBSERVATIONS})

        for t in list(self.tracks.values()):
            if t.alert_emitted:
                continue
            person=persons.get(t.person_id)
            if person is None:
                self._reason(t,"tracked_person_missing")
                continue
            self._record_wrist_regions(frame,t,person)
            if t.item_id in observed:
                self._reason(t,"object_still_observed")
                continue
            selected=self._select_event(frame,t,person)
            if selected is None:
                continue
            level,region,why=selected
            veto, veto_details = self._clear_normal_handling_veto(
                frame,t,person,region,level)
            if veto:
                # Count one veto per proposed track/region, rather than dozens
                # of repeated per-frame checks during its missing-item gap.
                token = (t.item_id,region,veto_details["reason"])
                if not any(x.get("token")==str(token) for x in self.normal_vetoes):
                    self.normal_vetoes.append({**veto_details,"token":str(token),
                                               "time_seconds":round(frame/self.fps,3)})
                    self.counts["normal_handling_vetoes"] += 1
                self._reason(t,"normal_veto_"+veto_details["reason"])
                continue
            key=(t.person_id,t.last_hand)
            prev=self.last_review_by_hand.get(key)
            if prev is not None and frame-prev[0]<=self.cooldown:
                self._reason(t,"duplicate_event_suppressed")
                t.alert_emitted=True
                self.counts["suppressed_duplicates"]+=1
                continue
            event={
                "event_type":("POSSIBLE_CONCEALMENT_REVIEW" if level=="MULTI_CUE_SEQUENCE"
                              else "HAND_GUIDED_REVIEW" if level=="HAND_GUIDED_GAP"
                              else "POCKET_INTERACTION_REVIEW"),
                "evidence_level":level,
                "interpretation":why+"; NO proof of item insertion or theft",
                "person_id":t.person_id,"item_candidate_id":t.item_id,
                "first_observed_frame":t.first_frame,
                "last_observed_frame":t.last_frame,
                "review_frame":frame,"region":region,
                "actual_observed_boxes":t.observed_count,
                "movement_pixels":round(t.best_movement,2),
                "missing_frames":frame-t.last_frame,
                "evidence":"100DOH real object candidates and hand, YOLO pose wrist region visit/withdrawal",
                "warnings":("review only; item identity and pocket insertion unverified"
                            + ("; person bounding box touches image edge" if
                               (person.get("frame_size",(0,0))[0] and
                                (person["box"][0]<=.015*person["frame_size"][0] or
                                 person["box"][2]>=.985*person["frame_size"][0] or
                                 person["box"][1]<=.015*person["frame_size"][1] or
                                 person["box"][3]>=.985*person["frame_size"][1])) else "")),
                "rule_version":ENGINE_VERSION,
            }
            events.append(event)
            self.events.append(event)
            self.last_review_by_hand[key]=(frame,region)
            t.alert_emitted=True
            t.last_reason="alert_"+level
            self.counts[{"MULTI_CUE_SEQUENCE":"multi_cue_events",
                         "HAND_GUIDED_GAP":"hand_guided_events",
                         "LIMITED_EVIDENCE_POCKET":"limited_pocket_events"}[level]]+=1
        ttl=max(round(3.1*self.fps),self.max_review_gap+self.min_missing)
        for tid,t in list(self.tracks.items()):
            if frame-t.last_frame>ttl:
                self.expired_diagnostics.append(self._diagnostic_record(t))
                del self.tracks[tid]
        return annotated,events

    @staticmethod
    def _diagnostic_record(t):
        """Factual track evidence and cumulative rejection counts per episode."""
        return {
            "person_id":t.person_id,"item_candidate_id":t.item_id,
            "first_observed_frame":t.first_frame,"last_observed_frame":t.last_frame,
            "real_object_observations":t.observed_count,
            "best_object_confidence":round(t.best_confidence,3),
            "hand_correlated":t.hand_box_supported,
            "last_reason":t.last_reason or "no_rule_satisfied",
            "review_generated":t.alert_emitted,
            "rejection_counts":json.dumps(t.rejection_counts,sort_keys=True),
            "visited_regions": "; ".join(sorted(n for n,z in t.zone_visits.items()
                                      if z.get("first_visit",-1)>=0)),
            "withdrawn_regions":"; ".join(sorted(n for n,z in t.zone_visits.items()
                                      if z.get("withdrawal_frame",-1)>=0)),
            "withdrawal_methods":"; ".join(sorted(n+":"+str(z.get("withdrawal_method",""))
                                      for n,z in t.zone_visits.items()
                                      if z.get("withdrawal_frame",-1)>=0)),
        }

    def diagnostics(self):
        return list(self.expired_diagnostics)+[
            self._diagnostic_record(t) for t in self.tracks.values()]


def unpack_yolo_predictions(tracked, posed, w, h, kp_conf):
    """Create IDs, keypoints and optional dynamic bag boxes from YOLO outputs."""
    p_boxes, p_ids, bag_boxes = [], [], []
    if tracked.boxes is not None and len(tracked.boxes):
        boxes = tracked.boxes.xyxy.cpu().numpy()
        labels = tracked.boxes.cls.int().cpu().tolist()
        ids = (tracked.boxes.id.int().cpu().tolist() if tracked.boxes.id is not None
               else [None] * len(boxes))
        for box, label, pid in zip(boxes, labels, ids):
            if label == 0:
                p_boxes.append(box)
                p_ids.append(pid)
            elif label in (24, 26, 28):
                bag_boxes.append({"xyxy": tuple(map(float, box)), "class_id": label})
    q_boxes, key_xy, key_conf = [], [], []
    if posed.boxes is not None and posed.keypoints is not None:
        q_boxes = posed.boxes.xyxy.cpu().numpy()
        key_xy = posed.keypoints.xy.cpu().numpy()
        key_conf = (posed.keypoints.conf.cpu().numpy() if posed.keypoints.conf is not None
                    else np.ones(key_xy.shape[:2], dtype=float))
    paired = base.pair_poses(p_boxes, q_boxes)
    persons = {}
    pose_rows = []
    for i, (pbox, pid) in enumerate(zip(p_boxes, p_ids)):
        if pid is None:
            continue   # cannot safely maintain ownership without person track ID
        pid = int(pid)
        p = {"box": tuple(map(float, pbox)), "wrists": {}, "zones": {},
             "anchors": {}, "frame_size": (w, h), "pose": None}
        match = paired.get(i)
        if match:
            j, score = match
            xy, conf = key_xy[j], key_conf[j]
            p["pose"] = (xy, conf)
            for side, k in (("left", 9), ("right", 10)):
                if base.valid_point(xy, conf, k, kp_conf):
                    p["wrists"][side] = tuple(map(float, xy[k]))
            p["zones"] = body_regions(pbox, xy, conf, kp_conf)
            if (base.valid_point(xy, conf, 11, kp_conf) and
                    base.valid_point(xy, conf, 12, kp_conf)):
                left_hip, right_hip = sorted((tuple(map(float, xy[11])),
                                             tuple(map(float, xy[12]))),
                                            key=lambda pt: pt[0])
                mid_hip = ((left_hip[0] + right_hip[0]) / 2,
                           (left_hip[1] + right_hip[1]) / 2)
                p["anchors"].update({
                    "left_side_pocket_region": left_hip,
                    "right_side_pocket_region": right_hip,
                    "waist_or_pocket_region": mid_hip,
                })
                if (base.valid_point(xy, conf, 5, kp_conf) and
                        base.valid_point(xy, conf, 6, kp_conf)):
                    shoulder_c = ((float(xy[5][0]) + float(xy[6][0])) / 2,
                                  (float(xy[5][1]) + float(xy[6][1])) / 2)
                    p["anchors"]["torso_clothing_region"] = (
                        (mid_hip[0] + shoulder_c[0]) / 2,
                        (mid_hip[1] + shoulder_c[1]) / 2)
            for region, box in p["zones"].items():
                p["anchors"].setdefault(region, center(box))
        persons[pid] = p
        pose_rows.append({"person_id": pid, "pose_matched": bool(match),
                          "wrists": {s: list(xy) for s, xy in p["wrists"].items()},
                          "body_zones": list(p["zones"].keys())})
    bag_owners(persons, bag_boxes)
    return persons, bag_boxes, pose_rows


