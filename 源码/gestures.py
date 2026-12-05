"""Webcam capture and local inference. Only the latest sample is published."""

import contextlib
import logging
import math
import threading
import time
from dataclasses import dataclass

from storage import ASSETS


GESTURES = {
    "Closed_Fist": "tree",
    "Open_Palm": "burst",
    "Pinch": "focus",
    "Thumb_Up": "spark",
}


@dataclass(frozen=True)
class Reading:
    gesture: str = ""
    landmarks: tuple = ()
    stamp: float = 0.


def recognized(result, pinched=False, aspect=4/3):
    if not result.hand_landmarks:
        return Reading()
    landmarks = tuple((p.x, p.y) for p in result.hand_landmarks[0])

    def length(i, j):
        return math.hypot((landmarks[i][0] - landmarks[j][0]) * aspect, landmarks[i][1] - landmarks[j][1])

    size = max(length(0, 9), length(5, 17), .009)
    pinch_ratio = length(4, 8) / size
    # Index tip must reach outside the folded palm, so a fist stays a fist.
    pinch = pinch_ratio < (.32 if pinched else .22) and length(8, 0) > size * 1.08 and length(8, 9) > size * .51
    choices = result.gestures[0] if result.gestures else ()
    gesture = choices[0].category_name if choices and choices[0].score >= .59 else ""
    return Reading("Pinch" if pinch else gesture, landmarks, time.monotonic())


def recognizer(video=True):
    import mediapipe as mp
    api = mp.tasks.vision
    return api.GestureRecognizer.create_from_options(api.GestureRecognizerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_buffer=(ASSETS / "gesture_recognizer.task").read_bytes()),
        running_mode=api.RunningMode.VIDEO if video else api.RunningMode.IMAGE,
        num_hands=1, min_hand_detection_confidence=.52, min_hand_presence_confidence=.54,
        min_tracking_confidence=.52,
    ))


class GestureGate:
    def __init__(self):
        self.rearm()

    def rearm(self):
        self.candidate = ""
        self.started = 0.
        self.last_stamp = -1.
        self.count = 0
        self.latched = ""
        self.last_command = -5.

    def update(self, sample, now):
        if now - sample.stamp > .33:
            self.candidate = self.latched = ""
            self.count = 0
            return None
        if sample.stamp <= self.last_stamp:
            return None
        self.last_stamp = sample.stamp
        gesture = sample.gesture if sample.gesture in GESTURES else ""
        if gesture != self.candidate:
            self.started, self.count = now, 1
            self.candidate = gesture
            return None
        self.count += 1
        if self.count < 3 or now - self.started < .135:
            return None
        if gesture != self.latched and now - self.last_command >= .35:
            self.latched = gesture
            if gesture:
                self.last_command = now
                return GESTURES[gesture]
        return None


class Camera:
    def __init__(self):
        self.thread = None
        self.stop_event = threading.Event()
        self.reading = Reading()
        self.status = "off"

    def start(self, index):
        if self.thread and self.thread.is_alive():
            return False
        self.reading = Reading()
        self.status = "starting"
        stop = threading.Event()
        self.stop_event = stop
        self.thread = threading.Thread(target=self.run, args=(index, stop), daemon=True, name="camera")
        self.thread.start()
        return True

    def stop(self):
        self.stop_event.set()
        self.status, self.reading = "off", Reading()

    def run(self, index, stop):
        video = None
        try:
            import cv2
            import mediapipe as mp
            backends = (cv2.CAP_DSHOW, cv2.CAP_MSMF) if hasattr(cv2, "CAP_DSHOW") else (cv2.CAP_ANY,)
            with recognizer() as detector:
                frame = None
                for backend in backends:
                    if stop.is_set():
                        return
                    video = cv2.VideoCapture(index, backend)
                    if video.isOpened():
                        video.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        video.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        ok, first = video.read()
                        if ok:
                            frame = first
                            break
                    video.release()
                    video = None
                if frame is None:
                    if not stop.is_set():
                        self.status = "unavailable"
                    return
                last_ms, failures, pinched = -1, 0, False
                while not stop.is_set():
                    began = time.monotonic()
                    if frame is None:
                        ok, frame = video.read()
                        if not ok:
                            failures += 1
                            frame = None
                            if failures >= 14:
                                raise OSError("Repeated camera read failure")
                            stop.wait(.045)
                            continue
                    failures = 0
                    if frame.shape[1] > 640:
                        factor = 640 / frame.shape[1]
                        frame = cv2.resize(frame, (640, round(frame.shape[0] * factor)), interpolation=cv2.INTER_AREA)
                    rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
                    frame = None
                    capture_time = max(last_ms + 1, round(began * 1000))
                    last_ms = capture_time
                    result = detector.recognize_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), capture_time)
                    width, height = rgb.shape[1], rgb.shape[0]
                    sample = recognized(result, pinched, width/height)
                    pinched = sample.gesture == "Pinch"
                    if not stop.is_set():
                        self.status = "ready"
                        self.reading = Reading(sample.gesture, sample.landmarks, began)
                    stop.wait(max(0., .045 - (time.monotonic() - began)))
        except Exception:
            logging.exception("Camera pipeline")
            if not stop.is_set():
                self.status, self.reading = "unavailable", Reading()
        finally:
            if video is not None:
                with contextlib.suppress(Exception):
                    video.release()
