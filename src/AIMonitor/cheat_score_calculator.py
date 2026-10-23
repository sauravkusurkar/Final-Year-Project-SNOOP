"""
Snoop AI Monitor - Cheat Score Calculator
==========================================

Calculates the final cheat score for the COMPLETE examination session.

Score:
    0   = No cheating indicators
    100 = Very high cheating risk

Includes:
    - Phone detection
    - Multiple faces/persons
    - No face
    - Face identity mismatch
    - Gaze violations
    - Talking
    - Eyes closed
    - Book/laptop detection
    - Tab switching
    - Fullscreen exits
    - Prohibited keys
    - Window blur
    - Mouse leave
    - Event frequency
    - Confidence
    - Multi-event fusion
"""

from collections import defaultdict
from typing import List, Dict, Any


class CheatScoreCalculator:

    # ==========================================================
    # EVENT WEIGHTS
    # ==========================================================

    WEIGHTS = {

        # ---------------- AI / CAMERA ----------------

        "phone_detected": 25,

        "multiple_persons_detected": 20,

        "multiple_faces_detected": 20,

        "no_face_detected": 15,

        "identity_mismatch": 25,

        # ---------------- GAZE ----------------

        "gaze_away_from_screen": 8,

        "gaze_looking_down": 6,

        "gaze_looking_left": 4,

        "gaze_looking_right": 4,

        # ---------------- AUDIO ----------------

        "talking_detected": 10,

        "eyes_closed_long": 5,

        # ---------------- OBJECTS ----------------

        "book_detected": 8,

        "laptop_detected": 10,

        "suspicious_object_detected": 10,

        # ---------------- BROWSER ----------------

        "TAB_SWITCH": 5,

        "FULLSCREEN_EXIT": 10,

        "WINDOW_BLUR": 5,

        "MOUSE_LEAVE": 5,

        "PROHIBITED_KEY": 6,
    }

    # ==========================================================
    # FUSION RULES
    # ==========================================================
    #
    # When two suspicious behaviours happen during the same
    # examination, an additional penalty is applied.
    #

    FUSION_RULES = [

        (
            "phone_detected",
            "gaze_looking_down",
            8
        ),

        (
            "multiple_persons_detected",
            "talking_detected",
            8
        ),

        (
            "multiple_faces_detected",
            "talking_detected",
            8
        ),

        (
            "no_face_detected",
            "phone_detected",
            8
        ),

        (
            "identity_mismatch",
            "multiple_persons_detected",
            10
        ),

        (
            "talking_detected",
            "gaze_looking_left",
            4
        ),

        (
            "talking_detected",
            "gaze_looking_right",
            4
        ),
    ]

    # ==========================================================
    # CONSTRUCTOR
    # ==========================================================

    def __init__(self, time_window: int = 10):

        # Kept for compatibility with existing monitoring_service.py
        #
        # IMPORTANT:
        # This value is NOT used to discard old events from the
        # final exam score.
        self.time_window = time_window

    # ==========================================================
    # SAFE CONFIDENCE
    # ==========================================================

    @staticmethod
    def _safe_confidence(value) -> float:

        try:
            value = float(value)

        except (
            TypeError,
            ValueError
        ):
            value = 1.0

        return max(
            0.0,
            min(
                1.0,
                value
            )
        )

    # ==========================================================
    # GET EVENT TYPE
    # ==========================================================

    @staticmethod
    def _event_type(
        event: Dict[str, Any]
    ) -> str:

        if not isinstance(
            event,
            dict
        ):
            return ""

        event_type = (
            event.get("type")
            or event.get("event_type")
            or ""
        )

        return str(
            event_type
        ).strip()

    # ==========================================================
    # COUNT AI EVENTS
    # ==========================================================

    def _count_events(
        self,
        events: List[Dict]
    ):

        counts = defaultdict(int)

        confidence_sum = defaultdict(float)

        for event in events or []:

            if not isinstance(
                event,
                dict
            ):
                continue

            event_type = self._event_type(
                event
            )

            if not event_type:
                continue

            confidence = self._safe_confidence(
                event.get(
                    "confidence",
                    1.0
                )
            )

            counts[event_type] += 1

            confidence_sum[event_type] += (
                confidence
            )

        return (
            counts,
            confidence_sum
        )

    # ==========================================================
    # AI BASE SCORE
    # ==========================================================

    def _calculate_base_score(
        self,
        counts,
        confidence_sum
    ):

        score = 0.0

        for (
            event_type,
            count
        ) in counts.items():

            if count <= 0:
                continue

            avg_confidence = (
                confidence_sum[event_type]
                / count
            )

            weight = self.WEIGHTS.get(
                event_type,
                5
            )

            # --------------------------------------------------
            # Frequency scaling
            #
            # 1 event  = 1.00
            # 2 events = 1.25
            # 3 events = 1.50
            # 4 events = 1.75
            # ...
            # Maximum = 2.50
            # --------------------------------------------------

            frequency_factor = (
                1.0
                + (
                    min(
                        max(
                            count - 1,
                            0
                        ),
                        6
                    )
                    * 0.25
                )
            )

            frequency_factor = min(
                frequency_factor,
                2.5
            )

            score += (
                weight
                * avg_confidence
                * frequency_factor
            )

        return score

    # ==========================================================
    # FUSION SCORE
    # ==========================================================

    def _apply_fusion_rules(
        self,
        counts
    ):

        fusion_score = 0

        for (
            first_event,
            second_event,
            bonus
        ) in self.FUSION_RULES:

            first_count = counts.get(
                first_event,
                0
            )

            second_count = counts.get(
                second_event,
                0
            )

            if (
                first_count > 0
                and second_count > 0
            ):

                fusion_score += bonus

        return fusion_score

    # ==========================================================
    # BEHAVIOR SCORE
    # ==========================================================

    def _calculate_behavior_score(
        self,
        behavioral_data: Dict
    ):

        if not isinstance(
            behavioral_data,
            dict
        ):
            behavioral_data = {}

        # ------------------------------------------------------
        # TAB SWITCHES
        # ------------------------------------------------------

        tab_switches = behavioral_data.get(
            "tab_switches",
            []
        )

        # ------------------------------------------------------
        # FULLSCREEN EXITS
        # ------------------------------------------------------

        fullscreen_exits = behavioral_data.get(
            "fullscreen_exits",
            []
        )

        # ------------------------------------------------------
        # ACTION LOGS
        # ------------------------------------------------------

        action_logs = behavioral_data.get(
            "action_logs",
            []
        )

        if not isinstance(
            tab_switches,
            list
        ):
            tab_switches = []

        if not isinstance(
            fullscreen_exits,
            list
        ):
            fullscreen_exits = []

        if not isinstance(
            action_logs,
            list
        ):
            action_logs = []

        # ------------------------------------------------------
        # TAB SCORE
        # ------------------------------------------------------

        tab_score = (
            len(tab_switches)
            * self.WEIGHTS[
                "TAB_SWITCH"
            ]
        )

        # ------------------------------------------------------
        # FULLSCREEN SCORE
        # ------------------------------------------------------

        fullscreen_score = (
            len(fullscreen_exits)
            * self.WEIGHTS[
                "FULLSCREEN_EXIT"
            ]
        )

        # ------------------------------------------------------
        # ACTION LOG SCORE
        # ------------------------------------------------------

        action_counts = defaultdict(int)

        for log in action_logs:

            if isinstance(
                log,
                dict
            ):

                event_type = (
                    log.get("type")
                    or log.get("eventType")
                    or log.get("event_type")
                    or "PROHIBITED_KEY"
                )

            else:

                event_type = (
                    "PROHIBITED_KEY"
                )

            event_type = str(
                event_type
            ).strip().upper()

            action_counts[
                event_type
            ] += 1

        action_score = 0.0

        for (
            event_type,
            count
        ) in action_counts.items():

            weight = self.WEIGHTS.get(
                event_type,
                self.WEIGHTS[
                    "PROHIBITED_KEY"
                ]
            )

            action_score += (
                count * weight
            )

        # ------------------------------------------------------
        # TOTAL BEHAVIOR SCORE
        # ------------------------------------------------------

        total_score = (
            tab_score
            + fullscreen_score
            + action_score
        )

        # Maximum behavioral contribution
        total_score = min(
            total_score,
            30.0
        )

        breakdown = {

            "tab_switches": {
                "count": len(
                    tab_switches
                ),
                "score": round(
                    tab_score,
                    2
                )
            },

            "fullscreen_exits": {
                "count": len(
                    fullscreen_exits
                ),
                "score": round(
                    fullscreen_score,
                    2
                )
            },

            "action_logs": {
                "count": len(
                    action_logs
                ),
                "score": round(
                    action_score,
                    2
                )
            }
        }

        return {

            "score": round(
                total_score,
                2
            ),

            "breakdown": breakdown,

            "total_violations": (
                len(tab_switches)
                + len(fullscreen_exits)
                + len(action_logs)
            )
        }

    # ==========================================================
    # MAIN CALCULATOR
    # ==========================================================

    def calculate(
        self,
        anomalies: List[Dict],
        behavioral_data: Dict = None
    ) -> Dict[str, Any]:

        if behavioral_data is None:
            behavioral_data = {}

        # ======================================================
        # IMPORTANT FIX
        # ======================================================
        #
        # DO NOT filter anomalies to only the last 10 seconds.
        #
        # The previous implementation did:
        #
        #     recent_events = self._filter_recent(anomalies)
        #
        # That caused old violations to disappear from the
        # final examination score.
        #
        # Here we use ALL anomalies recorded during the session.
        # ======================================================

        all_events = []

        for event in anomalies or []:

            if isinstance(
                event,
                dict
            ):

                all_events.append(
                    event
                )

        # ======================================================
        # COUNT AI EVENTS
        # ======================================================

        (
            counts,
            confidence_sum
        ) = self._count_events(
            all_events
        )

        # ======================================================
        # BASE AI SCORE
        # ======================================================

        base_score = (
            self._calculate_base_score(
                counts,
                confidence_sum
            )
        )

        # ======================================================
        # FUSION SCORE
        # ======================================================

        fusion_score = (
            self._apply_fusion_rules(
                counts
            )
        )

        # ======================================================
        # BEHAVIOR SCORE
        # ======================================================

        behavior = (
            self._calculate_behavior_score(
                behavioral_data
            )
        )

        behavior_score = behavior[
            "score"
        ]

        # ======================================================
        # AI SCORE
        # ======================================================

        ai_score = min(
            base_score
            + fusion_score,
            70.0
        )

        # ======================================================
        # FINAL SCORE
        # ======================================================

        total_score = (
            ai_score
            + behavior_score
        )

        total_score = min(
            max(
                total_score,
                0.0
            ),
            100.0
        )

        # ======================================================
        # RISK LEVEL
        # ======================================================

        if total_score < 20:

            risk_level = "LOW"

        elif total_score < 40:

            risk_level = "MODERATE"

        elif total_score < 60:

            risk_level = "MEDIUM"

        elif total_score < 80:

            risk_level = "HIGH"

        else:

            risk_level = "CRITICAL"

        # ======================================================
        # SUMMARY
        # ======================================================

        summary = (
            f"Risk Level: {risk_level} | "
            f"{len(all_events)} AI anomalies/events | "
            f"{behavior['total_violations']} "
            f"behavioral violations"
        )

        # ======================================================
        # RESULT
        # ======================================================

        return {

            "cheat_score": round(
                total_score,
                2
            ),

            "risk_level": risk_level,

            "event_counts": dict(
                counts
            ),

            # Kept for compatibility
            "recent_events": len(
                all_events
            ),

            "total_events": len(
                all_events
            ),

            "components": {

                "base_score": round(
                    base_score,
                    2
                ),

                "fusion_score": round(
                    fusion_score,
                    2
                ),

                "ai_score": round(
                    ai_score,
                    2
                ),

                "behavior_score": round(
                    behavior_score,
                    2
                )
            },

            "behavioral": behavior,

            "summary": summary
        }


# ==============================================================
# OPTIONAL LOCAL TEST
# ==============================================================

if __name__ == "__main__":

    calculator = CheatScoreCalculator()

    # Example AI events
    test_anomalies = [

        {
            "type": "phone_detected",
            "confidence": 0.95,
            "timestamp": 1
        },

        {
            "type": "gaze_looking_down",
            "confidence": 0.90,
            "timestamp": 2
        },

        {
            "type": "identity_mismatch",
            "confidence": 0.85,
            "timestamp": 3
        },

        {
            "type": "multiple_faces_detected",
            "confidence": 1.0,
            "timestamp": 4
        }
    ]

    # Example browser violations
    test_behavior = {

        "tab_switches": [
            {
                "duration": 3
            },
            {
                "duration": 5
            }
        ],

        "fullscreen_exits": [
            {
                "duration": 2
            }
        ],

        "action_logs": [
            {
                "type": "PROHIBITED_KEY"
            }
        ]
    }

    result = calculator.calculate(
        anomalies=test_anomalies,
        behavioral_data=test_behavior
    )

    print()
    print("=" * 60)
    print("SNOOP CHEAT SCORE TEST")
    print("=" * 60)
    print()

    print(
        "Cheat Score:",
        result["cheat_score"]
    )

    print(
        "Risk Level:",
        result["risk_level"]
    )

    print(
        "Event Counts:",
        result["event_counts"]
    )

    print(
        "Components:",
        result["components"]
    )

    print(
        "Summary:",
        result["summary"]
    )

    print()
    print("=" * 60)