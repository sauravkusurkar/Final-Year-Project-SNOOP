"""
Snoop AI Monitor — Gaze Detection
=================================

MediaPipe Face Mesh based:
- Gaze direction detection
- Head-pose detection
- Blink detection
- Talking detection
- Prolonged gaze-away detection

Returns:
    frame, direction, events

Direction values:
    looking_at_screen
    looking_left
    looking_right
    looking_down
    no_face
"""

import time

import cv2  # type: ignore
import mediapipe as mp  # type: ignore
import numpy as np  # type: ignore

from config import (
    GAZE_AWAY_DURATION_THRESHOLD,
    GAZE_LEFT_THRESHOLD,
    GAZE_RIGHT_THRESHOLD,
    GAZE_DOWN_THRESHOLD,
    HEAD_YAW_LEFT,
    HEAD_YAW_RIGHT,
    HEAD_PITCH_DOWN,
    BLINK_RATIO_THRESHOLD,
    MAX_BLINK_DURATION,
    COLOR_GAZE_TEXT,
)


mp_face_mesh = mp.solutions.face_mesh


class GazeDetector:
    """
    Detect gaze direction, head pose, blinking and talking.

    The detector is designed to be safe during shutdown.
    """

    def __init__(self):
        self.face_mesh = mp_face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.50,
            min_tracking_confidence=0.50,
        )

        # Gaze smoothing
        self._history = []
        self._history_size = 5

        # Blink / mouth smoothing
        self.blink_history = []
        self.mouth_history = []

        # Timers
        self._away_start = None
        self._blink_start = None
        self._mouth_start = None

        # Debug counter
        self._debug_counter = 0

        # Shutdown state
        self._closed = False

        print("[GAZE] GazeDetector initialized.", flush=True)

    # ============================================================
    # MAIN DETECTION
    # ============================================================

    def detect(self, frame):
        """
        Analyze one BGR OpenCV frame.

        Returns:
            annotated_frame, direction, events
        """

        if frame is None or frame.size == 0:
            return frame, "no_face", []

        if self._closed or self.face_mesh is None:
            print("[GAZE] Detector is closed.", flush=True)
            return frame, "no_face", []

        h, w = frame.shape[:2]

        results = None

        try:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            results = self.face_mesh.process(rgb)

            # Print debug information every 10 processed frames.
            self._debug_counter += 1

            if self._debug_counter % 10 == 0:
                face_found = bool(
                    results is not None
                    and results.multi_face_landmarks
                )

                print(
                    f"[GAZE DEBUG] MediaPipe processed frame | "
                    f"face_detected={face_found}",
                    flush=True,
                )

        except Exception as e:
            print(
                f"[GAZE] MediaPipe error: {e}",
                flush=True,
            )

            # During shutdown MediaPipe can report:
            # "_graph is None in SolutionBase"
            if "_graph is None" in str(e):
                return frame, "no_face", []

            return frame, "no_face", []

        events = []

        face_detected = bool(
            results is not None
            and results.multi_face_landmarks
        )

        direction = "no_face"
        blinking = False
        talking = False

        # ========================================================
        # FACE FOUND
        # ========================================================

        if face_detected:

            landmarks = results.multi_face_landmarks[0].landmark

            # Determine gaze
            direction = self._classify_gaze(
                landmarks,
                w,
                h,
            )

            # Blink
            blinking = self._check_blink(
                landmarks,
                w,
                h,
            )

            # Talking
            talking = self._check_mouth(
                landmarks,
                w,
                h,
            )

            # ----------------------------------------------------
            # GAZE SMOOTHING
            # ----------------------------------------------------

            self._history.append(direction)

            if len(self._history) > self._history_size:
                self._history.pop(0)

            if self._history:
                direction = max(
                    set(self._history),
                    key=self._history.count,
                )

        else:
            direction = "no_face"

        # ========================================================
        # BLINK SMOOTHING
        # ========================================================

        self.blink_history.append(blinking)

        if len(self.blink_history) > 5:
            self.blink_history.pop(0)

        blinking = sum(self.blink_history) >= 3

        # ========================================================
        # MOUTH SMOOTHING
        # ========================================================

        self.mouth_history.append(talking)

        if len(self.mouth_history) > 5:
            self.mouth_history.pop(0)

        talking = sum(self.mouth_history) >= 3

        # ========================================================
        # GAZE-AWAY TIMER
        # ========================================================

        if direction in (
            "looking_left",
            "looking_right",
            "looking_down",
        ):

            if self._away_start is None:
                self._away_start = time.time()

            elif (
                time.time() - self._away_start
                >= GAZE_AWAY_DURATION_THRESHOLD
            ):

                events.append(
                    {
                        "event_type": f"gaze_{direction}",
                        "confidence": 1.0,
                        "severity": "medium",
                    }
                )

                # Reset timer so we do not generate
                # an event on every frame.
                self._away_start = time.time()

        else:
            self._away_start = None

        # ========================================================
        # BLINK TIMER
        # ========================================================

        if blinking:

            if self._blink_start is None:
                self._blink_start = time.time()

            elif (
                time.time() - self._blink_start
                >= MAX_BLINK_DURATION
            ):

                events.append(
                    {
                        "event_type": "eyes_closed_long",
                        "confidence": 1.0,
                        "severity": "low",
                    }
                )

                self._blink_start = time.time()

        else:
            self._blink_start = None

        # ========================================================
        # TALKING TIMER
        # ========================================================

        if talking:

            if self._mouth_start is None:
                self._mouth_start = time.time()

            elif (
                time.time() - self._mouth_start
                >= 2.0
            ):

                events.append(
                    {
                        "event_type": "talking_detected",
                        "confidence": 1.0,
                        "severity": "medium",
                    }
                )

                self._mouth_start = time.time()

        else:
            self._mouth_start = None

        # ========================================================
        # DISPLAY GAZE STATUS
        # ========================================================

        if direction == "no_face":
            label = "No Face Detected"
        else:
            label = direction.replace(
                "_",
                " ",
            ).title()

        if blinking:
            label += " | Eyes Closed"

        if talking:
            label += " | Talking"

        cv2.putText(
            frame,
            f"Gaze: {label}",
            (15, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            COLOR_GAZE_TEXT,
            2,
        )

        return frame, direction, events

    # ============================================================
    # GAZE CLASSIFICATION
    # ============================================================

    def _classify_gaze(self, lm, w, h):
        """
        Determine gaze using iris position first,
        with head pose as additional support.
        """

        # --------------------------------------------------------
        # Iris horizontal positions
        # --------------------------------------------------------

        left_ratio = self._iris_horizontal_ratio(
            lm,
            [33, 133],
            [468, 469, 470, 471, 472],
        )

        right_ratio = self._iris_horizontal_ratio(
            lm,
            [362, 263],
            [473, 474, 475, 476, 477],
        )

        iris_x = (
            left_ratio + right_ratio
        ) / 2.0

        # --------------------------------------------------------
        # Iris vertical position
        # --------------------------------------------------------

        left_vertical = self._iris_vertical_ratio(
            lm,
            [159, 145],
            [468, 469, 470, 471, 472],
        )

        right_vertical = self._iris_vertical_ratio(
            lm,
            [386, 374],
            [473, 474, 475, 476, 477],
        )

        iris_y = (
            left_vertical + right_vertical
        ) / 2.0

        # --------------------------------------------------------
        # Head pose
        # --------------------------------------------------------

        pitch, yaw = self._head_pose(
            lm,
            w,
            h,
        )

        # --------------------------------------------------------
        # DEBUG
        # --------------------------------------------------------

        if self._debug_counter % 10 == 0:

            print(
                "[GAZE DEBUG] "
                f"iris_x={iris_x:.3f} | "
                f"iris_y={iris_y:.3f} | "
                f"yaw={yaw:.2f} | "
                f"pitch={pitch:.2f}",
                flush=True,
            )

        # ========================================================
        # HORIZONTAL GAZE
        # ========================================================

        if iris_x < GAZE_LEFT_THRESHOLD:
            return "looking_left"

        if iris_x > GAZE_RIGHT_THRESHOLD:
            return "looking_right"

        # ========================================================
        # DOWNWARD GAZE
        # ========================================================

        if iris_y > GAZE_DOWN_THRESHOLD:
            return "looking_down"

        # ========================================================
        # HEAD POSE SUPPORT
        # ========================================================

        if yaw < HEAD_YAW_LEFT:
            return "looking_left"

        if yaw > HEAD_YAW_RIGHT:
            return "looking_right"

        if pitch > HEAD_PITCH_DOWN:
            return "looking_down"

        return "looking_at_screen"

    # ============================================================
    # IRIS HORIZONTAL RATIO
    # ============================================================

    def _iris_horizontal_ratio(
        self,
        lm,
        eye_idx,
        iris_idx,
    ):
        """
        Return iris horizontal position normalized
        between 0 and 1.
        """

        try:

            eye_a = lm[eye_idx[0]].x
            eye_b = lm[eye_idx[1]].x

            iris_x = np.mean(
                [
                    lm[i].x
                    for i in iris_idx
                ]
            )

            denominator = eye_b - eye_a

            if abs(denominator) < 1e-6:
                return 0.5

            ratio = (
                iris_x - eye_a
            ) / denominator

            return float(
                np.clip(
                    ratio,
                    0.0,
                    1.0,
                )
            )

        except Exception:
            return 0.5

    # ============================================================
    # IRIS VERTICAL RATIO
    # ============================================================

    def _iris_vertical_ratio(
        self,
        lm,
        eye_idx,
        iris_idx,
    ):
        """
        Return iris vertical position normalized
        between 0 and 1.

        Smaller value = iris is higher.
        Larger value = iris is lower.
        """

        try:

            eye_top = lm[eye_idx[0]].y
            eye_bottom = lm[eye_idx[1]].y

            iris_y = np.mean(
                [
                    lm[i].y
                    for i in iris_idx
                ]
            )

            denominator = (
                eye_bottom - eye_top
            )

            if abs(denominator) < 1e-6:
                return 0.5

            ratio = (
                iris_y - eye_top
            ) / denominator

            return float(
                np.clip(
                    ratio,
                    0.0,
                    1.0,
                )
            )

        except Exception:
            return 0.5

    # ============================================================
    # BLINK DETECTION
    # ============================================================

    def _check_blink(self, lm, w, h):
        """
        Detect blinking using eye aspect ratio.
        """

        try:

            left_ear = self._eye_aspect_ratio(
                lm,
                [33, 160, 158, 133, 153, 144],
            )

            right_ear = self._eye_aspect_ratio(
                lm,
                [362, 385, 387, 263, 373, 380],
            )

            ear = (
                left_ear + right_ear
            ) / 2.0

            return ear < BLINK_RATIO_THRESHOLD

        except Exception:
            return False

    # ============================================================
    # EYE ASPECT RATIO
    # ============================================================

    def _eye_aspect_ratio(self, lm, points):
        """
        Calculate Eye Aspect Ratio (EAR).
        """

        try:

            p1 = np.array(
                [
                    lm[points[0]].x,
                    lm[points[0]].y,
                ]
            )

            p2 = np.array(
                [
                    lm[points[1]].x,
                    lm[points[1]].y,
                ]
            )

            p3 = np.array(
                [
                    lm[points[2]].x,
                    lm[points[2]].y,
                ]
            )

            p4 = np.array(
                [
                    lm[points[3]].x,
                    lm[points[3]].y,
                ]
            )

            p5 = np.array(
                [
                    lm[points[4]].x,
                    lm[points[4]].y,
                ]
            )

            p6 = np.array(
                [
                    lm[points[5]].x,
                    lm[points[5]].y,
                ]
            )

            vertical_1 = np.linalg.norm(
                p2 - p6
            )

            vertical_2 = np.linalg.norm(
                p3 - p5
            )

            horizontal = np.linalg.norm(
                p1 - p4
            )

            if horizontal < 1e-6:
                return 0.3

            return (
                vertical_1 + vertical_2
            ) / (
                2.0 * horizontal
            )

        except Exception:
            return 0.3

    # ============================================================
    # MOUTH / TALKING DETECTION
    # ============================================================

    def _check_mouth(self, lm, w, h):
        """
        Detect whether mouth is significantly open.
        """

        try:

            upper = np.array(
                [
                    lm[13].x,
                    lm[13].y,
                ]
            )

            lower = np.array(
                [
                    lm[14].x,
                    lm[14].y,
                ]
            )

            left = np.array(
                [
                    lm[61].x,
                    lm[61].y,
                ]
            )

            right = np.array(
                [
                    lm[291].x,
                    lm[291].y,
                ]
            )

            mouth_height = np.linalg.norm(
                lower - upper
            )

            mouth_width = np.linalg.norm(
                right - left
            )

            if mouth_width < 1e-6:
                return False

            ratio = (
                mouth_height /
                mouth_width
            )

            return ratio > 0.35

        except Exception:
            return False

    # ============================================================
    # HEAD POSE
    # ============================================================

    def _head_pose(self, lm, w, h):
        """
        Estimate head pitch and yaw using solvePnP.

        Returns:
            pitch, yaw
        """

        try:

            image_points = np.array(
                [
                    (
                        lm[1].x * w,
                        lm[1].y * h,
                    ),      # Nose
                    (
                        lm[152].x * w,
                        lm[152].y * h,
                    ),      # Chin
                    (
                        lm[33].x * w,
                        lm[33].y * h,
                    ),      # Left eye
                    (
                        lm[263].x * w,
                        lm[263].y * h,
                    ),      # Right eye
                    (
                        lm[61].x * w,
                        lm[61].y * h,
                    ),      # Left mouth
                    (
                        lm[291].x * w,
                        lm[291].y * h,
                    ),      # Right mouth
                ],
                dtype=np.float64,
            )

            model_points = np.array(
                [
                    (0.0, 0.0, 0.0),
                    (0.0, -63.6, -12.5),
                    (-43.3, 32.7, -26.0),
                    (43.3, 32.7, -26.0),
                    (-28.9, -28.9, -24.1),
                    (28.9, -28.9, -24.1),
                ],
                dtype=np.float64,
            )

            focal_length = w

            camera_matrix = np.array(
                [
                    [
                        focal_length,
                        0,
                        w / 2,
                    ],
                    [
                        0,
                        focal_length,
                        h / 2,
                    ],
                    [
                        0,
                        0,
                        1,
                    ],
                ],
                dtype=np.float64,
            )

            dist_coeffs = np.zeros(
                (4, 1),
                dtype=np.float64,
            )

            success, rotation_vector, translation_vector = (
                cv2.solvePnP(
                    model_points,
                    image_points,
                    camera_matrix,
                    dist_coeffs,
                    flags=cv2.SOLVEPNP_ITERATIVE,
                )
            )

            if not success:
                return 0.0, 0.0

            rotation_matrix, _ = cv2.Rodrigues(
                rotation_vector
            )

            angles = cv2.RQDecomp3x3(
                rotation_matrix
            )

            pitch = float(
                angles[0][0]
            )

            yaw = float(
                angles[0][1]
            )

            return pitch, yaw

        except Exception:
            return 0.0, 0.0

    # ============================================================
    # SAFE SHUTDOWN
    # ============================================================

    def close(self):
        """
        Safely release MediaPipe resources.

        Can be called multiple times without crashing.
        """

        if self._closed:
            return

        self._closed = True

        try:

            if self.face_mesh is not None:
                self.face_mesh.close()

        except Exception as e:

            print(
                f"[GAZE] Close error: {e}",
                flush=True,
            )

        finally:

            self.face_mesh = None

            self._history.clear()
            self.blink_history.clear()
            self.mouth_history.clear()

            self._away_start = None
            self._blink_start = None
            self._mouth_start = None

            print(
                "[GAZE] FaceMesh closed.",
                flush=True,
            )

    # ============================================================
    # DESTRUCTOR
    # ============================================================

    def __del__(self):
        """
        Best-effort cleanup.
        """

        try:
            self.close()
        except Exception:
            pass