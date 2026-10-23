import sys
import os
import base64
import traceback
import time
from datetime import datetime
from threading import Lock

import cv2
import numpy as np
import requests
from PIL import Image as PILImage
from io import BytesIO
from flask import request

# Make sure this folder is importable.
sys.path.insert(
    0,
    os.path.dirname(
        os.path.abspath(__file__)
    )
)

from object_detection import ObjectDetector
from face_detection import FaceDetector
from gaze_detection import GazeDetector
from audio_monitor import AudioMonitor
from cheat_score_calculator import CheatScoreCalculator
from face_verification import FaceVerifier


class MonitoringSessionManager:
    """
    Central manager for Snoop AI monitoring sessions.

    Features:
        - Object detection
        - Face detection
        - Face identity verification
        - FaceNet verification
        - Gaze / head-pose detection
        - Blink detection
        - Talking detection
        - Audio monitoring
        - Browser behavioral data
        - Cheat-score calculation
    """

    def __init__(self):

        self._sessions = {}

        self._lock = Lock()

        # Shared stateless detectors.
        self._object_detector = ObjectDetector()

        self._face_detector = FaceDetector()

        self._audio_monitor = AudioMonitor()

        # FaceNet cosine-similarity threshold.
        self._face_verifier_threshold = 0.70

    # ============================================================
    # START SESSION
    # ============================================================

    def start_session(
        self,
        session_id,
        test_id,
        student_email,
        reference_photo_url=None,
    ):
        """
        Create a new monitoring session.

        A valid student profile photo is required
        for FaceNet identity verification.
        """

        face_verifier = FaceVerifier(
            threshold=self._face_verifier_threshold
        )

        reference_registered = False

        # --------------------------------------------------------
        # REGISTER REFERENCE FACE
        # --------------------------------------------------------

        try:

            if not reference_photo_url:

                raise ValueError(
                    "No student profile photo URL/path was provided."
                )

            print(
                "[FACE VERIFICATION] Loading reference photo:"
            )

            print(
                reference_photo_url
            )

            image = self._load_reference_image(
                reference_photo_url
            )

            print(
                "[FACE VERIFICATION] Reference image loaded."
            )

            print(
                "[FACE VERIFICATION] Image size:",
                image.size
            )

            reference_registered = (
                face_verifier.register_reference(
                    image
                )
            )

            print(
                "[FACE VERIFICATION] Reference registered:",
                reference_registered
            )

        except Exception as exc:

            print(
                "[FACE VERIFICATION] Reference image error:",
                exc
            )

            traceback.print_exc()

        # --------------------------------------------------------
        # DO NOT START SESSION WITHOUT REFERENCE FACE
        # --------------------------------------------------------

        if not reference_registered:

            return {
                "status": "error",

                "message": (
                    "Student profile photo could not be "
                    "used for face verification."
                ),
            }

        # --------------------------------------------------------
        # CREATE SESSION
        # --------------------------------------------------------

        with self._lock:

            self._sessions[
                session_id
            ] = {

                "test_id":
                    test_id,

                "student_email":
                    student_email,

                "start_time":
                    datetime.now().isoformat(),

                "anomalies":
                    [],

                "behavioral_data":
                    {},

                "frame_count":
                    0,

                "active":
                    True,

                # Face verification
                "face_verifier":
                    face_verifier,

                "last_face_verification":
                    0.0,

                "last_identity_mismatch":
                    0.0,

                "identity_status":
                    "identity_verified",

                # Gaze detector is per session
                "gaze_detector":
                    GazeDetector(),

                # Gaze statistics
                "gaze_statistics":
                    {
                        "total_frames":
                            0,

                        "looking_at_screen":
                            0,

                        "looking_left":
                            0,

                        "looking_right":
                            0,

                        "looking_down":
                            0,

                        "no_face":
                            0,
                    },

                "last_gaze_direction":
                    "unknown",
            }

        # Start audio monitoring.
        try:

            self._audio_monitor.start()

        except Exception as exc:

            print(
                "[AUDIO] Failed to start audio monitor:",
                exc
            )

        return {

            "status":
                "success",

            "session_id":
                session_id,

            "face_verification":
                {
                    "enabled":
                        True,

                    "threshold":
                        self._face_verifier_threshold,
                },

            "gaze_tracking":
                {
                    "enabled":
                        True,
                },
        }

    # ============================================================
    # LOAD REFERENCE IMAGE
    # ============================================================

    def _load_reference_image(
        self,
        photo_url
    ):
        """
        Load a student profile image from:

            - local Windows/Linux path
            - /uploads/... path
            - http:// URL
            - https:// URL

        Pillow is imported as PILImage intentionally to avoid
        conflicts with other objects named Image.
        """

        if not photo_url:

            raise ValueError(
                "No reference photo URL/path provided"
            )

        # --------------------------------------------------------
        # LOCAL FILE
        # --------------------------------------------------------

        if os.path.isfile(photo_url):

            print(
                "[FACE VERIFICATION] Loading local file:",
                photo_url
            )

            return PILImage.open(
                photo_url
            ).convert("RGB")

        # --------------------------------------------------------
        # LOCAL EXPRESS URL
        # --------------------------------------------------------

        if photo_url.startswith("/"):

            photo_url = (
                "http://127.0.0.1:5000"
                + photo_url
            )

        # --------------------------------------------------------
        # REMOTE URL
        # --------------------------------------------------------

        if photo_url.startswith(
            (
                "http://",
                "https://"
            )
        ):

            response = requests.get(
                photo_url,
                timeout=15
            )

            response.raise_for_status()

            content_type = (
                response.headers.get(
                    "content-type",
                    ""
                )
            )

            print(
                "[FACE VERIFICATION] HTTP:",
                response.status_code
            )

            print(
                "[FACE VERIFICATION] Content-Type:",
                content_type
            )

            if not response.content:

                raise ValueError(
                    "Reference photo response was empty."
                )

            return PILImage.open(
                BytesIO(
                    response.content
                )
            ).convert("RGB")

        # --------------------------------------------------------
        # UNSUPPORTED PATH
        # --------------------------------------------------------

        raise ValueError(
            "Unsupported reference photo path/URL: "
            + str(photo_url)
        )

    # ============================================================
    # ANALYZE FRAME
    # ============================================================

    def analyze_frame(
        self,
        session_id,
        frame_data_base64,
    ):

        # --------------------------------------------------------
        # SESSION CHECK
        # --------------------------------------------------------

        if session_id not in self._sessions:

            return {

                "status":
                    "error",

                "message":
                    "Invalid session",
            }

        session = self._sessions[
            session_id
        ]

        try:

            # ----------------------------------------------------
            # DECODE BROWSER IMAGE
            # ----------------------------------------------------

            frame_data = (
                base64.b64decode(
                    frame_data_base64
                )
            )

            nparr = np.frombuffer(
                frame_data,
                np.uint8
            )

            frame = cv2.imdecode(
                nparr,
                cv2.IMREAD_COLOR
            )

            if frame is None:

                return {

                    "status":
                        "error",

                    "message":
                        "Invalid frame",
                }

            # ----------------------------------------------------
            # CLEAN FACE-NET COPY
            # ----------------------------------------------------

            verification_frame = (
                frame.copy()
            )

            anomalies_detected = []

            # ====================================================
            # OBJECT DETECTION
            # ====================================================

            frame, obj_events = (
                self._object_detector.detect(
                    frame
                )
            )

            anomalies_detected.extend(
                self._format_events(
                    obj_events
                )
            )

            # ====================================================
            # FACE DETECTION
            # ====================================================

            frame, _, face_events = (
                self._face_detector.detect(
                    frame
                )
            )

            anomalies_detected.extend(
                self._format_events(
                    face_events
                )
            )

            # ----------------------------------------------------
            # FACE EVENT TYPES
            # ----------------------------------------------------

            face_event_types = []

            for event in face_events or []:

                if not isinstance(
                    event,
                    dict
                ):

                    continue

                event_type = (
                    event.get(
                        "event_type"
                    )
                    or
                    event.get(
                        "type"
                    )
                )

                if event_type:

                    face_event_types.append(
                        event_type
                    )

            # ----------------------------------------------------
            # MULTIPLE FACES
            # ----------------------------------------------------

            multiple_faces_present = any(
                event_type in (
                    "multiple_faces",
                    "multiple_faces_detected",
                    "multiple_persons_detected",
                )
                for event_type
                in face_event_types
            )

            # ----------------------------------------------------
            # NO FACE
            # ----------------------------------------------------

            no_face_present = any(
                event_type in (
                    "no_face",
                    "no_face_detected",
                )
                for event_type
                in face_event_types
            )

            # ====================================================
            # FACE IDENTITY VERIFICATION
            # ====================================================

            now = time.time()

            # Only check identity when exactly one face
            # is present.

            if (
                not multiple_faces_present
                and
                not no_face_present
                and
                (
                    now
                    -
                    session.get(
                        "last_face_verification",
                        0.0
                    )
                    >= 10.0
                )
            ):

                verifier = (
                    session.get(
                        "face_verifier"
                    )
                )

                if verifier is not None:

                    verification = (
                        verifier.verify(
                            verification_frame
                        )
                    )

                    session[
                        "last_face_verification"
                    ] = now

                    session[
                        "identity_status"
                    ] = verification[
                        "status"
                    ]

                    # ------------------------------------------------
                    # IDENTITY MISMATCH
                    # ------------------------------------------------

                    if (
                        verification[
                            "status"
                        ]
                        ==
                        "identity_mismatch"
                    ):

                        if (
                            now
                            -
                            session.get(
                                "last_identity_mismatch",
                                0.0
                            )
                            >= 30.0
                        ):

                            similarity = float(
                                verification.get(
                                    "similarity",
                                    0.0
                                )
                            )

                            anomalies_detected.append(
                                {
                                    "type":
                                        "identity_mismatch",

                                    "confidence":
                                        max(
                                            0.0,
                                            min(
                                                1.0,
                                                1.0
                                                -
                                                similarity
                                            )
                                        ),

                                    "timestamp":
                                        now,

                                    "similarity":
                                        similarity,
                                }
                            )

                            session[
                                "last_identity_mismatch"
                            ] = now

            # ====================================================
            # GAZE DETECTION
            # ====================================================

            gaze_detector = (
                session.get(
                    "gaze_detector"
                )
            )

            gaze_direction = (
                "unknown"
            )

            gaze_events = []

            if gaze_detector is not None:

                (
                    frame,
                    gaze_direction,
                    gaze_events
                ) = (
                    gaze_detector.detect(
                        frame
                    )
                )

            anomalies_detected.extend(
                self._format_events(
                    gaze_events
                )
            )

            # ----------------------------------------------------
            # GAZE STATISTICS
            # ----------------------------------------------------

            gaze_stats = session[
                "gaze_statistics"
            ]

            if (
                gaze_direction
                in
                gaze_stats
            ):

                gaze_stats[
                    gaze_direction
                ] += 1

            gaze_stats[
                "total_frames"
            ] += 1

            session[
                "last_gaze_direction"
            ] = gaze_direction

            # ====================================================
            # AUDIO
            # ====================================================

            try:

                audio_events = (
                    self._audio_monitor.collect_events()
                )

            except Exception as exc:

                print(
                    "[AUDIO] Event collection error:",
                    exc
                )

                audio_events = []

            anomalies_detected.extend(
                self._format_events(
                    audio_events
                )
            )

            # ====================================================
            # STORE ANOMALIES
            # ====================================================

            with self._lock:

                session[
                    "anomalies"
                ].extend(
                    anomalies_detected
                )

                session[
                    "frame_count"
                ] += 1

                frame_number = (
                    session[
                        "frame_count"
                    ]
                )

            # ====================================================
            # RESPONSE
            # ====================================================

            gaze_statistics = dict(
                session[
                    "gaze_statistics"
                ]
            )

            response_data = {

                "status":
                    "success",

                "anomalies":
                    anomalies_detected,

                "frame_number":
                    frame_number,

                "gaze":
                    {
                        "direction":
                            gaze_direction,

                        "statistics":
                            gaze_statistics,
                    },

                "face_verification":
                    {
                        "status":
                            session.get(
                                "identity_status",
                                "unknown"
                            )
                    }
            }

            # ----------------------------------------------------
            # RETURN ANNOTATED FRAME WHEN ANOMALY EXISTS
            # ----------------------------------------------------

            if anomalies_detected:

                success, buffer = (
                    cv2.imencode(
                        ".jpg",
                        frame,
                        [
                            int(
                                cv2.IMWRITE_JPEG_QUALITY
                            ),
                            60,
                        ]
                    )
                )

                if success:

                    response_data[
                        "annotated_frame"
                    ] = (
                        base64.b64encode(
                            buffer
                        ).decode(
                            "utf-8"
                        )
                    )

            return response_data

        except Exception as exc:

            print(
                "[MONITORING ERROR]",
                exc
            )

            traceback.print_exc()

            return {

                "status":
                    "error",

                "message":
                    str(exc)
            }

    # ============================================================
    # NORMALIZE EVENTS
    # ============================================================

    def _format_events(
        self,
        events
    ):
        """
        Normalize detector events.

        Supports both:

            {
                "type": "phone_detected"
            }

        and:

            {
                "event_type": "phone_detected"
            }
        """

        formatted = []

        for event in events or []:

            if not isinstance(
                event,
                dict
            ):

                continue

            # Already normalized.
            if (
                "type"
                in event
                and
                "event_type"
                not in event
            ):

                formatted.append(
                    event
                )

                continue

            formatted.append(
                {
                    "type":
                        event.get(
                            "event_type"
                        ),

                    "confidence":
                        event.get(
                            "confidence",
                            1.0
                        ),

                    "timestamp":
                        event.get(
                            "timestamp",
                            time.time()
                        ),
                }
            )

        return formatted

    # ============================================================
    # UPDATE BEHAVIOR
    # ============================================================

    def update_behavior(
        self,
        session_id,
        behavioral_data
    ):
        """
        Store browser-side behavioral data.

        Expected format:

        {
            "tab_switches": [],
            "fullscreen_exits": [],
            "action_logs": []
        }
        """

        if session_id not in self._sessions:

            return {

                "status":
                    "error",

                "message":
                    "Invalid session"
            }

        if not isinstance(
            behavioral_data,
            dict
        ):

            behavioral_data = {}

        with self._lock:

            self._sessions[
                session_id
            ][
                "behavioral_data"
            ] = behavioral_data

        return {

            "status":
                "success"
        }

    # ============================================================
    # END SESSION
    # ============================================================

    def end_session(
        self,
        session_id
    ):

        if session_id not in self._sessions:

            return {

                "status":
                    "error",

                "message":
                    "Invalid session"
            }

        session = self._sessions[
            session_id
        ]

        try:

            # ----------------------------------------------------
            # CALCULATE CHEAT SCORE
            # ----------------------------------------------------

            engine = (
                CheatScoreCalculator(
                    time_window=10
                )
            )

            result = (
                engine.calculate(
                    anomalies=
                        session.get(
                            "anomalies",
                            []
                        ),

                    behavioral_data=
                        session.get(
                            "behavioral_data",
                            {}
                        )
                )
            )

            # ----------------------------------------------------
            # SAVE RESULTS
            # ----------------------------------------------------

            session[
                "cheat_score"
            ] = result.get(
                "cheat_score",
                0
            )

            session[
                "risk_level"
            ] = result.get(
                "risk_level",
                "LOW"
            )

            session[
                "active"
            ] = False

            # ----------------------------------------------------
            # GAZE STATISTICS
            # ----------------------------------------------------

            gaze_statistics = dict(
                session.get(
                    "gaze_statistics",
                    {}
                )
            )

            # ----------------------------------------------------
            # CLOSE GAZE DETECTOR
            # ----------------------------------------------------

            gaze_detector = (
                session.get(
                    "gaze_detector"
                )
            )

            if gaze_detector is not None:

                try:

                    gaze_detector.close()

                except Exception:

                    pass

            # ----------------------------------------------------
            # STOP AUDIO
            # ----------------------------------------------------

            try:

                self._audio_monitor.stop()

            except Exception:

                pass

            # ----------------------------------------------------
            # FINAL RESPONSE
            # ----------------------------------------------------

            return {

                "status":
                    "success",

                "session_id":
                    session_id,

                "test_id":
                    session.get(
                        "test_id"
                    ),

                "student_email":
                    session.get(
                        "student_email"
                    ),

                "gaze":
                    {
                        "statistics":
                            gaze_statistics,

                        "last_direction":
                            session.get(
                                "last_gaze_direction",
                                "unknown"
                            )
                    },

                "face_verification":
                    {
                        "status":
                            session.get(
                                "identity_status",
                                "unknown"
                            )
                    },

                **result
            }

        except Exception as exc:

            print(
                "[END SESSION ERROR]",
                exc
            )

            traceback.print_exc()

            return {

                "status":
                    "error",

                "message":
                    str(exc)
            }


# ================================================================
# GLOBAL SESSION MANAGER
# ================================================================

_session_manager = (
    MonitoringSessionManager()
)


# ================================================================
# FLASK ROUTES
# ================================================================

def create_monitoring_routes(
    app
):

    # ============================================================
    # START SESSION
    # ============================================================

    @app.route(
        "/api/monitoring/start_session",
        methods=["POST"]
    )
    def start_session():

        try:

            data = (
                request.get_json(
                    silent=True
                )
                or {}
            )

            session_id = (
                data.get(
                    "session_id"
                )
            )

            test_id = (
                data.get(
                    "test_id"
                )
            )

            student_email = (
                data.get(
                    "student_email"
                )
            )

            reference_photo_url = (
                data.get(
                    "reference_photo_url"
                )
            )

            print(
                "=================================================="
            )

            print(
                "[MONITORING] START SESSION"
            )

            print(
                "Session:",
                session_id
            )

            print(
                "Test:",
                test_id
            )

            print(
                "Student:",
                student_email
            )

            print(
                "Reference:",
                reference_photo_url
            )

            print(
                "=================================================="
            )

            if not session_id:

                return {

                    "status":
                        "error",

                    "message":
                        "session_id is required"
                }, 400

            if not test_id:

                return {

                    "status":
                        "error",

                    "message":
                        "test_id is required"
                }, 400

            if not student_email:

                return {

                    "status":
                        "error",

                    "message":
                        "student_email is required"
                }, 400

            return _session_manager.start_session(

                session_id=
                    session_id,

                test_id=
                    test_id,

                student_email=
                    student_email,

                reference_photo_url=
                    reference_photo_url
            )

        except Exception as exc:

            print(
                "[ROUTE ERROR] start_session:",
                exc
            )

            traceback.print_exc()

            return {

                "status":
                    "error",

                "message":
                    str(exc)

            }, 500

    # ============================================================
    # ANALYZE FRAME
    # ============================================================

    @app.route(
        "/api/monitoring/analyze_frame",
        methods=["POST"]
    )
    def analyze_frame():

        try:

            data = (
                request.get_json(
                    silent=True
                )
                or {}
            )

            session_id = (
                data.get(
                    "session_id"
                )
            )

            frame_data = (
                data.get(
                    "frame_data"
                )
            )

            if not session_id:

                return {

                    "status":
                        "error",

                    "message":
                        "session_id is required"

                }, 400

            if not frame_data:

                return {

                    "status":
                        "error",

                    "message":
                        "frame_data is required"

                }, 400

            return _session_manager.analyze_frame(

                session_id=
                    session_id,

                frame_data_base64=
                    frame_data
            )

        except Exception as exc:

            print(
                "[ROUTE ERROR] analyze_frame:",
                exc
            )

            traceback.print_exc()

            return {

                "status":
                    "error",

                "message":
                    str(exc)

            }, 500

    # ============================================================
    # UPDATE BEHAVIOR
    # ============================================================

    @app.route(
        "/api/monitoring/update_behavior",
        methods=["POST"]
    )
    def update_behavior():

        try:

            data = (
                request.get_json(
                    silent=True
                )
                or {}
            )

            session_id = (
                data.get(
                    "session_id"
                )
            )

            behavioral_data = (
                data.get(
                    "behavioral_data",
                    {}
                )
            )

            if not session_id:

                return {

                    "status":
                        "error",

                    "message":
                        "session_id is required"

                }, 400

            return _session_manager.update_behavior(

                session_id=
                    session_id,

                behavioral_data=
                    behavioral_data
            )

        except Exception as exc:

            print(
                "[ROUTE ERROR] update_behavior:",
                exc
            )

            traceback.print_exc()

            return {

                "status":
                    "error",

                "message":
                    str(exc)

            }, 500

    # ============================================================
    # END SESSION
    # ============================================================

    @app.route(
        "/api/monitoring/end_session",
        methods=["POST"]
    )
    def end_session():

        try:

            data = (
                request.get_json(
                    silent=True
                )
                or {}
            )

            session_id = (
                data.get(
                    "session_id"
                )
            )

            if not session_id:

                return {

                    "status":
                        "error",

                    "message":
                        "session_id is required"

                }, 400

            return _session_manager.end_session(
                session_id
            )

        except Exception as exc:

            print(
                "[ROUTE ERROR] end_session:",
                exc
            )

            traceback.print_exc()

            return {

                "status":
                    "error",

                "message":
                    str(exc)

            }, 500