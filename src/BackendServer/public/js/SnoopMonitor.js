/**
 * ============================================================
 * SNOOP AI MONITOR
 * ============================================================
 *
 * Features:
 * - Camera capture
 * - Microphone permission
 * - Screen sharing
 * - AI frame analysis
 * - Face verification reference photo
 * - AI anomaly detection
 * - Student self-view
 * - Browser behavior integration
 * - Cheat score integration
 * - Monitoring statistics
 * - Proper cleanup
 *
 * ============================================================
 */

class SnoopMonitor {

    // ==========================================================
    // CONSTRUCTOR
    // ==========================================================

    constructor(testId, studentEmail, options = {}) {

        this.testId = testId;

        this.studentEmail = studentEmail;

        // Reference image used by FaceNet
        this.referencePhotoUrl =
            options.referencePhotoUrl || null;

        // Unique session ID
        this.sessionId =
            `${testId}-${studentEmail}-${Date.now()}`;

        // ======================================================
        // CONFIGURATION
        // ======================================================

        this.frameIntervalMs =
            Number(options.frameInterval) || 2000;

        this.apiBaseUrl =
            options.apiBaseUrl || "/api";

        this.frameQuality =
            Number(options.frameQuality) || 0.7;

        this.canvasWidth =
            Number(options.canvasWidth) || 640;

        this.canvasHeight =
            Number(options.canvasHeight) || 480;

        // ======================================================
        // STREAMS
        // ======================================================

        this.hardwareStream = null;

        this.screenStream = null;

        // ======================================================
        // CAMERA ELEMENTS
        // ======================================================

        this.videoElement = null;

        this.canvasElement = null;

        // ======================================================
        // SCREEN ELEMENTS
        // ======================================================

        this.screenVideoElement = null;

        this.screenCanvasElement = null;

        // ======================================================
        // SELF VIEW
        // ======================================================

        this.selfViewContainer = null;

        this.selfViewVideo = null;

        // ======================================================
        // MONITORING STATE
        // ======================================================

        this.isMonitoring = false;

        this.setupComplete = false;

        this.frameTimer = null;

        this.frameCount = 0;

        // Prevent multiple simultaneous frame requests
        this.frameRequestInProgress = false;

        // ======================================================
        // MONITORING DATA
        // ======================================================

        this.anomaliesDetected = [];

        this.cheatScore = 0;

        this.anomalyBreakdown = {};

        // ======================================================
        // CALLBACKS
        // ======================================================

        this.onAnomalyDetected =
            options.onAnomalyDetected || null;

        this.onStatusChange =
            options.onStatusChange || null;

        this.onError =
            options.onError || null;
    }


    // ==========================================================
    // CAMERA + MICROPHONE PERMISSION
    // ==========================================================

    async requestPermissions() {

        try {

            this.log(
                "Requesting camera and microphone permissions..."
            );

            this.updateStatus(
                "Requesting camera and microphone access...",
                "warning"
            );

            if (
                !navigator.mediaDevices ||
                !navigator.mediaDevices.getUserMedia
            ) {

                throw new Error(
                    "Camera and microphone access is not supported by this browser."
                );
            }

            const constraints = {

                video: {

                    width: {
                        ideal: this.canvasWidth
                    },

                    height: {
                        ideal: this.canvasHeight
                    },

                    facingMode: "user"
                },

                audio: true
            };

            const stream =
                await navigator.mediaDevices.getUserMedia(
                    constraints
                );

            if (!stream) {

                throw new Error(
                    "Camera and microphone stream was not created."
                );
            }

            this.hardwareStream = stream;

            this.log(
                "Camera and microphone permission granted."
            );

            return true;

        } catch (error) {

            console.error(
                "[SnoopMonitor] Camera permission error:",
                error
            );

            this.log(
                `Camera permission failed: ${error.message}`
            );

            this.updateStatus(
                `Camera permission failed: ${error.message}`,
                "error"
            );

            if (this.onError) {

                this.onError(error);
            }

            throw error;
        }
    }


    // ==========================================================
    // SCREEN SHARING PERMISSION
    // ==========================================================

    async requestScreenPermission() {

        try {

            this.log(
                "Requesting screen sharing permission..."
            );

            this.updateStatus(
                "Requesting screen sharing access...",
                "warning"
            );

            if (
                !navigator.mediaDevices ||
                !navigator.mediaDevices.getDisplayMedia
            ) {

                throw new Error(
                    "Screen sharing is not supported by this browser."
                );
            }

            /*
             * IMPORTANT:
             *
             * This method must be called directly from the
             * user's button click.
             *
             * Do not put getDisplayMedia() inside setTimeout()
             * or another delayed callback.
             */

            const stream =
                await navigator.mediaDevices.getDisplayMedia({

                    video: {

                        cursor: "always"
                    },

                    audio: false
                });

            if (!stream) {

                throw new Error(
                    "Screen sharing stream was not created."
                );
            }

            this.screenStream = stream;

            this.log(
                "Screen sharing permission granted."
            );

            this.updateStatus(
                "Screen sharing enabled.",
                "active"
            );

            // ==================================================
            // SCREEN SHARE STOP DETECTION
            // ==================================================

            const videoTrack =
                this.screenStream.getVideoTracks()[0];

            if (videoTrack) {

                videoTrack.onended = () => {

                    this.log(
                        "Screen sharing stopped by user."
                    );

                    this.updateStatus(
                        "SCREEN SHARING STOPPED - Violation Recorded",
                        "error"
                    );

                    /*
                     * Send anomaly to the same anomaly callback
                     * used by the main monitoring page.
                     */

                    const anomaly = {

                        type:
                            "SCREEN_SHARE_STOPPED",

                        confidence:
                            1.0,

                        timestamp:
                            new Date().toISOString()
                    };

                    this.anomaliesDetected.push(
                        anomaly
                    );

                    if (
                        this.onAnomalyDetected
                    ) {

                        this.onAnomalyDetected(
                            anomaly
                        );
                    }
                };
            }

            return true;

        } catch (error) {

            console.error(
                "[SnoopMonitor] Screen sharing error:",
                error
            );

            this.log(
                `Screen sharing failed: ${error.name} - ${error.message}`
            );

            this.updateStatus(
                `Screen sharing failed: ${error.message}`,
                "error"
            );

            if (this.onError) {

                this.onError(error);
            }

            throw error;
        }
    }


    // ==========================================================
    // CREATE CAPTURE ELEMENTS
    // ==========================================================

    setupCaptureElements() {

        if (this.setupComplete) {

            return;
        }

        if (!this.hardwareStream) {

            throw new Error(
                "Camera stream is not available."
            );
        }

        // ======================================================
        // HIDDEN CAMERA VIDEO
        // ======================================================

        this.videoElement =
            document.createElement("video");

        this.videoElement.autoplay = true;

        this.videoElement.playsInline = true;

        this.videoElement.muted = true;

        this.videoElement.setAttribute(
            "aria-hidden",
            "true"
        );

        this.videoElement.srcObject =
            this.hardwareStream;

        Object.assign(
            this.videoElement.style,
            {
                display: "none"
            }
        );

        document.body.appendChild(
            this.videoElement
        );

        // ======================================================
        // HIDDEN CAMERA CANVAS
        // ======================================================

        this.canvasElement =
            document.createElement("canvas");

        this.canvasElement.width =
            this.canvasWidth;

        this.canvasElement.height =
            this.canvasHeight;

        Object.assign(
            this.canvasElement.style,
            {
                display: "none"
            }
        );

        document.body.appendChild(
            this.canvasElement
        );

        // ======================================================
        // STUDENT SELF VIEW
        // ======================================================

        this.setupSelfView();

        // ======================================================
        // SCREEN CAPTURE
        // ======================================================

        if (this.screenStream) {

            this.setupScreenCaptureElements();
        }

        this.setupComplete = true;

        this.log(
            "Capture elements initialized successfully."
        );
    }


    // ==========================================================
    // STUDENT SELF VIEW
    // ==========================================================

    setupSelfView() {

        // Prevent duplicate preview
        if (this.selfViewContainer) {

            this.showSelfView();

            return;
        }

        if (!this.hardwareStream) {

            this.log(
                "Cannot create self-view because camera is unavailable."
            );

            return;
        }

        // ======================================================
        // CONTAINER
        // ======================================================

        const container =
            document.createElement("div");

        container.id =
            "snoop-student-self-view";

        container.setAttribute(
            "aria-label",
            "Student webcam preview"
        );

        Object.assign(
            container.style,
            {
                position: "fixed",

                top: "20px",

                right: "20px",

                width: "200px",

                height: "150px",

                background: "#111827",

                border:
                    "3px solid rgba(56, 189, 248, 0.9)",

                borderRadius: "12px",

                overflow: "hidden",

                boxShadow:
                    "0 8px 30px rgba(0,0,0,0.45)",

                zIndex: "2147483647",

                display: "block",

                pointerEvents: "none"
            }
        );

        // ======================================================
        // VIDEO
        // ======================================================

        const video =
            document.createElement("video");

        video.id =
            "snoop-student-self-video";

        video.autoplay = true;

        video.playsInline = true;

        video.muted = true;

        // IMPORTANT:
        // Reuse existing camera stream.
        video.srcObject =
            this.hardwareStream;

        Object.assign(
            video.style,
            {
                width: "100%",

                height: "100%",

                objectFit: "cover",

                transform: "scaleX(-1)",

                display: "block",

                background: "#111827"
            }
        );

        // ======================================================
        // LIVE BADGE
        // ======================================================

        const liveBadge =
            document.createElement("div");

        liveBadge.innerHTML =
            '<span style="' +
            "display:inline-block;" +
            "width:8px;" +
            "height:8px;" +
            "background:#ef4444;" +
            "border-radius:50%;" +
            "margin-right:5px;" +
            "box-shadow:0 0 7px rgba(239,68,68,.9);" +
            '"></span>LIVE';

        Object.assign(
            liveBadge.style,
            {
                position: "absolute",

                top: "8px",

                left: "8px",

                padding: "4px 8px",

                background:
                    "rgba(0,0,0,0.72)",

                color: "#ffffff",

                borderRadius: "5px",

                fontSize: "10px",

                fontWeight: "700",

                fontFamily:
                    "Arial, sans-serif",

                letterSpacing: "0.5px",

                lineHeight: "1.2"
            }
        );

        // ======================================================
        // YOU LABEL
        // ======================================================

        const label =
            document.createElement("div");

        label.textContent =
            "YOU";

        Object.assign(
            label.style,
            {
                position: "absolute",

                bottom: "7px",

                right: "8px",

                padding: "3px 7px",

                background:
                    "rgba(0,0,0,0.65)",

                color: "#ffffff",

                borderRadius: "4px",

                fontSize: "9px",

                fontWeight: "700",

                fontFamily:
                    "Arial, sans-serif"
            }
        );

        // ======================================================
        // ADD ELEMENTS
        // ======================================================

        container.appendChild(video);

        container.appendChild(liveBadge);

        container.appendChild(label);

        document.body.appendChild(
            container
        );

        this.selfViewContainer =
            container;

        this.selfViewVideo =
            video;

        this.playSelfView();

        this.log(
            "Student webcam self-view created successfully."
        );
    }


    // ==========================================================
    // PLAY SELF VIEW
    // ==========================================================

    playSelfView() {

        if (!this.selfViewVideo) {

            return;
        }

        try {

            const promise =
                this.selfViewVideo.play();

            if (
                promise &&
                typeof promise.catch === "function"
            ) {

                promise.catch(error => {

                    this.log(
                        "Self-view playback delayed: " +
                        error.message
                    );
                });
            }

        } catch (error) {

            this.log(
                "Self-view playback error: " +
                error.message
            );
        }
    }


    // ==========================================================
    // SHOW SELF VIEW
    // ==========================================================

    showSelfView() {

        if (!this.selfViewContainer) {

            this.setupSelfView();

            return;
        }

        this.selfViewContainer.style.display =
            "block";

        this.playSelfView();
    }


    // ==========================================================
    // HIDE SELF VIEW
    // ==========================================================

    hideSelfView() {

        if (this.selfViewContainer) {

            this.selfViewContainer.style.display =
                "none";
        }
    }


    // ==========================================================
    // SCREEN CAPTURE ELEMENTS
    // ==========================================================

    setupScreenCaptureElements() {

        if (!this.screenStream) {

            return;
        }

        // ======================================================
        // SCREEN VIDEO
        // ======================================================

        this.screenVideoElement =
            document.createElement("video");

        this.screenVideoElement.autoplay =
            true;

        this.screenVideoElement.playsInline =
            true;

        this.screenVideoElement.muted =
            true;

        this.screenVideoElement.srcObject =
            this.screenStream;

        Object.assign(
            this.screenVideoElement.style,
            {
                display: "none"
            }
        );

        document.body.appendChild(
            this.screenVideoElement
        );

        // ======================================================
        // SCREEN CANVAS
        // ======================================================

        this.screenCanvasElement =
            document.createElement("canvas");

        this.screenCanvasElement.width =
            1280;

        this.screenCanvasElement.height =
            720;

        Object.assign(
            this.screenCanvasElement.style,
            {
                display: "none"
            }
        );

        document.body.appendChild(
            this.screenCanvasElement
        );

        this.log(
            "Screen capture elements initialized."
        );
    }


    // ==========================================================
    // START BACKEND SESSION
    // ==========================================================

    async startMonitoringSession() {

        try {

            this.log(
                "Starting backend monitoring session..."
            );

            const response =
                await fetch(
                    `${this.apiBaseUrl}/monitoring/start_session`,
                    {
                        method: "POST",

                        headers: {
                            "Content-Type":
                                "application/json"
                        },

                        body: JSON.stringify({

                            session_id:
                                this.sessionId,

                            test_id:
                                this.testId,

                            student_email:
                                this.studentEmail,

                            reference_photo_url:
                                this.referencePhotoUrl
                        })
                    }
                );

            if (!response.ok) {

                throw new Error(
                    `Start session HTTP ${response.status}`
                );
            }

            const result =
                await response.json();

            if (
                result.status !==
                "success"
            ) {

                throw new Error(
                    result.message ||
                    "Unable to start monitoring session."
                );
            }

            this.log(
                "Backend monitoring session started."
            );

            return true;

        } catch (error) {

            console.error(
                "[SnoopMonitor] Start session error:",
                error
            );

            if (this.onError) {

                this.onError(error);
            }

            throw error;
        }
    }


    // ==========================================================
    // START MONITORING
    // ==========================================================

    startMonitoring() {

        if (this.isMonitoring) {

            this.log(
                "Monitoring is already active."
            );

            return true;
        }

        if (!this.hardwareStream) {

            const error =
                new Error(
                    "Camera stream is not available."
                );

            console.error(
                "[SnoopMonitor]",
                error
            );

            if (this.onError) {

                this.onError(error);
            }

            return false;
        }

        try {

            // Create capture elements
            this.setupCaptureElements();

            // Show student preview
            this.showSelfView();

            this.isMonitoring = true;

            this.updateStatus(
                "🔴 MONITORING ACTIVE - Camera, Mic and Screen Recording",
                "active"
            );

            this.log(
                "AI monitoring started."
            );

            // ==================================================
            // FIRST FRAME
            // ==================================================

            this.captureAndAnalyzeFrame();

            // ==================================================
            // CONTINUOUS MONITORING
            // ==================================================

            if (this.frameTimer) {

                clearInterval(
                    this.frameTimer
                );
            }

            this.frameTimer =
                setInterval(
                    () => {

                        if (
                            this.isMonitoring &&
                            !this.frameRequestInProgress &&
                            this.videoElement
                        ) {

                            this.captureAndAnalyzeFrame();
                        }

                    },
                    this.frameIntervalMs
                );

            return true;

        } catch (error) {

            console.error(
                "[SnoopMonitor] Start monitoring error:",
                error
            );

            this.isMonitoring = false;

            if (this.onError) {

                this.onError(error);
            }

            return false;
        }
    }


    // ==========================================================
    // CAPTURE + ANALYZE CAMERA FRAME
    // ==========================================================

    async captureAndAnalyzeFrame() {

        if (this.frameRequestInProgress) {

            return;
        }

        this.frameRequestInProgress = true;

        try {

            if (
                !this.isMonitoring ||
                !this.videoElement ||
                !this.canvasElement
            ) {

                return;
            }

            // ==================================================
            // CHECK VIDEO
            // ==================================================

            if (
                this.videoElement.readyState <
                HTMLMediaElement.HAVE_CURRENT_DATA
            ) {

                return;
            }

            const ctx =
                this.canvasElement.getContext(
                    "2d"
                );

            if (!ctx) {

                return;
            }

            // ==================================================
            // DRAW CAMERA FRAME
            // ==================================================

            ctx.drawImage(

                this.videoElement,

                0,

                0,

                this.canvasElement.width,

                this.canvasElement.height
            );

            // ==================================================
            // CONVERT TO BASE64
            // ==================================================

            const frameDataBase64 =
                this.canvasElement
                    .toDataURL(
                        "image/jpeg",
                        this.frameQuality
                    )
                    .replace(
                        "data:image/jpeg;base64,",
                        ""
                    );

            // ==================================================
            // SEND TO BACKEND
            // ==================================================

            const response =
                await fetch(
                    `${this.apiBaseUrl}/monitoring/analyze_frame`,
                    {
                        method: "POST",

                        headers: {
                            "Content-Type":
                                "application/json"
                        },

                        body: JSON.stringify({

                            session_id:
                                this.sessionId,

                            frame_data:
                                frameDataBase64
                        })
                    }
                );

            if (!response.ok) {

                throw new Error(
                    `Frame analysis HTTP ${response.status}`
                );
            }

            const result =
                await response.json();

            this.frameCount++;

            // ==================================================
            // PROCESS ANOMALIES
            // ==================================================

            if (
                Array.isArray(
                    result.anomalies
                ) &&
                result.anomalies.length > 0
            ) {

                if (
                    result.annotated_frame
                ) {

                    result.anomalies.forEach(
                        anomaly => {

                            anomaly.annotatedFrameBase64 =
                                result.annotated_frame;
                        }
                    );
                }

                this.onAnomaliesDetected(
                    result.anomalies
                );
            }

        } catch (error) {

            console.error(
                "[SnoopMonitor] Frame capture error:",
                error
            );

        } finally {

            this.frameRequestInProgress =
                false;
        }
    }


    // ==========================================================
    // PROCESS ANOMALIES
    // ==========================================================

    onAnomaliesDetected(
        anomalies
    ) {

        if (
            !Array.isArray(
                anomalies
            )
        ) {

            return;
        }

        anomalies.forEach(
            anomaly => {

                if (!anomaly) {

                    return;
                }

                // Ensure anomaly type
                if (!anomaly.type) {

                    anomaly.type =
                        "unknown_anomaly";
                }

                // Ensure confidence
                if (
                    anomaly.confidence ===
                        undefined ||
                    anomaly.confidence ===
                        null
                ) {

                    anomaly.confidence =
                        1.0;
                }

                // Ensure timestamp
                if (!anomaly.timestamp) {

                    anomaly.timestamp =
                        new Date().toISOString();
                }

                // Store anomaly
                this.anomaliesDetected.push(
                    anomaly
                );

                console.warn(
                    `[SnoopMonitor] ANOMALY: ${anomaly.type}`,
                    anomaly
                );

                // Send to parent page
                if (
                    this.onAnomalyDetected
                ) {

                    this.onAnomalyDetected(
                        anomaly
                    );
                }
            }
        );
    }


    // ==========================================================
    // CAPTURE SCREEN FRAME
    // ==========================================================

    captureScreenFrame() {

        try {

            if (
                !this.screenVideoElement ||
                !this.screenCanvasElement
            ) {

                return null;
            }

            if (
                this.screenVideoElement.readyState <
                HTMLMediaElement.HAVE_CURRENT_DATA
            ) {

                return null;
            }

            const ctx =
                this.screenCanvasElement
                    .getContext(
                        "2d"
                    );

            if (!ctx) {

                return null;
            }

            ctx.drawImage(

                this.screenVideoElement,

                0,

                0,

                this.screenCanvasElement.width,

                this.screenCanvasElement.height
            );

            return this.screenCanvasElement
                .toDataURL(
                    "image/jpeg",
                    0.5
                )
                .split(",")[1];

        } catch (error) {

            console.error(
                "[SnoopMonitor] Screen capture error:",
                error
            );

            return null;
        }
    }


    // ==========================================================
    // UPDATE BROWSER BEHAVIOR
    // ==========================================================

    async updateBehavior(
        behavioralData = {}
    ) {

        if (!this.sessionId) {

            console.error(
                "[SnoopMonitor] Session ID missing."
            );

            return false;
        }

        try {

            const payload = {

                session_id:
                    this.sessionId,

                behavioral_data: {

                    tab_switches:
                        Array.isArray(
                            behavioralData.tab_switches
                        )
                            ? behavioralData.tab_switches
                            : [],

                    fullscreen_exits:
                        Array.isArray(
                            behavioralData.fullscreen_exits
                        )
                            ? behavioralData.fullscreen_exits
                            : [],

                    action_logs:
                        Array.isArray(
                            behavioralData.action_logs
                        )
                            ? behavioralData.action_logs
                            : []
                }
            };

            console.log(
                "[SnoopMonitor] Sending browser behavior:",
                payload
            );

            const response =
                await fetch(
                    `${this.apiBaseUrl}/monitoring/update_behavior`,
                    {
                        method: "POST",

                        headers: {
                            "Content-Type":
                                "application/json"
                        },

                        body:
                            JSON.stringify(
                                payload
                            )
                    }
                );

            if (!response.ok) {

                throw new Error(
                    `Behavior update HTTP ${response.status}`
                );
            }

            const result =
                await response.json();

            if (
                result.status !==
                "success"
            ) {

                console.error(
                    "[SnoopMonitor] Backend rejected behavior data:",
                    result
                );

                return false;
            }

            this.log(
                "Browser behavior data sent to backend successfully."
            );

            return true;

        } catch (error) {

            console.error(
                "[SnoopMonitor] Behavior update error:",
                error
            );

            /*
             * Do not stop the exam just because behavior
             * synchronization failed.
             *
             * The final monitoring session can still be ended.
             */

            return false;
        }
    }


    // ==========================================================
    // STOP MONITORING
    // ==========================================================

    async stopMonitoring() {

        if (!this.isMonitoring) {

            return {

                status:
                    "already_stopped",

                cheat_score:
                    this.cheatScore || 0,

                anomaly_breakdown:
                    this.anomalyBreakdown || {}
            };
        }

        // ======================================================
        // STOP LOCAL MONITORING
        // ======================================================

        this.isMonitoring = false;

        if (this.frameTimer) {

            clearInterval(
                this.frameTimer
            );

            this.frameTimer = null;
        }

        this.frameRequestInProgress =
            false;

        // Hide preview
        this.hideSelfView();

        this.updateStatus(
            "Processing monitoring data...",
            "processing"
        );

        this.log(
            "Monitoring stopped. Calculating final score..."
        );

        // ======================================================
        // END BACKEND SESSION
        // ======================================================

        try {

            const response =
                await fetch(
                    `${this.apiBaseUrl}/monitoring/end_session`,
                    {
                        method: "POST",

                        headers: {
                            "Content-Type":
                                "application/json"
                        },

                        body: JSON.stringify({

                            session_id:
                                this.sessionId
                        })
                    }
                );

            if (!response.ok) {

                throw new Error(
                    `End session HTTP ${response.status}`
                );
            }

            const result =
                await response.json();

            // ==================================================
            // SUCCESS
            // ==================================================

            if (
                result.status ===
                "success"
            ) {

                this.cheatScore =
                    Number(
                        result.cheat_score
                    ) || 0;

                this.anomalyBreakdown =
                    result.anomaly_breakdown ||
                    {};

                this.log(
                    `Session ended. Cheat Score: ${this.cheatScore}`
                );

                this.updateStatus(
                    `Monitoring Complete - Cheat Score: ${this.cheatScore}`,
                    "complete"
                );

                return result;
            }

            // ==================================================
            // BACKEND ERROR
            // ==================================================

            const message =
                result.message ||
                "Backend failed to end monitoring session.";

            this.log(
                `Failed to end monitoring session: ${message}`
            );

            return {

                status:
                    "error",

                message:
                    message,

                cheat_score:
                    this.cheatScore || 0,

                anomaly_breakdown:
                    this.anomalyBreakdown || {}
            };

        } catch (error) {

            console.error(
                "[SnoopMonitor] End session error:",
                error
            );

            this.log(
                "Error ending session: " +
                error.message
            );

            if (this.onError) {

                this.onError(error);
            }

            return {

                status:
                    "error",

                message:
                    error.message,

                cheat_score:
                    this.cheatScore || 0,

                anomaly_breakdown:
                    this.anomalyBreakdown || {}
            };
        }
    }


    // ==========================================================
    // CLEANUP
    // ==========================================================

    cleanupResources() {

        // ======================================================
        // STOP FRAME TIMER
        // ======================================================

        if (this.frameTimer) {

            clearInterval(
                this.frameTimer
            );

            this.frameTimer = null;
        }

        this.isMonitoring =
            false;

        // ======================================================
        // STOP CAMERA + MICROPHONE
        // ======================================================

        if (this.hardwareStream) {

            this.hardwareStream
                .getTracks()
                .forEach(
                    track => {

                        try {

                            track.stop();

                        } catch (error) {

                            console.warn(
                                "Camera track cleanup error:",
                                error
                            );
                        }
                    }
                );
        }

        // ======================================================
        // STOP SCREEN SHARE
        // ======================================================

        if (this.screenStream) {

            this.screenStream
                .getTracks()
                .forEach(
                    track => {

                        try {

                            track.stop();

                        } catch (error) {

                            console.warn(
                                "Screen track cleanup error:",
                                error
                            );
                        }
                    }
                );
        }

        // ======================================================
        // REMOVE CAMERA VIDEO
        // ======================================================

        if (
            this.videoElement &&
            this.videoElement.parentNode
        ) {

            this.videoElement.parentNode
                .removeChild(
                    this.videoElement
                );
        }

        // ======================================================
        // REMOVE CAMERA CANVAS
        // ======================================================

        if (
            this.canvasElement &&
            this.canvasElement.parentNode
        ) {

            this.canvasElement.parentNode
                .removeChild(
                    this.canvasElement
                );
        }

        // ======================================================
        // REMOVE SCREEN VIDEO
        // ======================================================

        if (
            this.screenVideoElement &&
            this.screenVideoElement.parentNode
        ) {

            this.screenVideoElement.parentNode
                .removeChild(
                    this.screenVideoElement
                );
        }

        // ======================================================
        // REMOVE SCREEN CANVAS
        // ======================================================

        if (
            this.screenCanvasElement &&
            this.screenCanvasElement.parentNode
        ) {

            this.screenCanvasElement.parentNode
                .removeChild(
                    this.screenCanvasElement
                );
        }

        // ======================================================
        // REMOVE SELF VIEW
        // ======================================================

        if (
            this.selfViewContainer &&
            this.selfViewContainer.parentNode
        ) {

            this.selfViewContainer.parentNode
                .removeChild(
                    this.selfViewContainer
                );
        }

        // ======================================================
        // CLEAR REFERENCES
        // ======================================================

        this.videoElement =
            null;

        this.canvasElement =
            null;

        this.screenVideoElement =
            null;

        this.screenCanvasElement =
            null;

        this.selfViewVideo =
            null;

        this.selfViewContainer =
            null;

        this.hardwareStream =
            null;

        this.screenStream =
            null;

        this.setupComplete =
            false;

        this.frameRequestInProgress =
            false;

        this.log(
            "All monitoring resources cleaned up."
        );
    }


    // ==========================================================
    // GET ANOMALIES
    // ==========================================================

    getAnomalies() {

        return this.anomaliesDetected;
    }


    // ==========================================================
    // GET CHEAT SCORE
    // ==========================================================

    getCheatScore() {

        return Number(
            this.cheatScore
        ) || 0;
    }


    // ==========================================================
    // GET STATISTICS
    // ==========================================================

    getStats() {

        return {

            sessionId:
                this.sessionId,

            framesCaptured:
                this.frameCount,

            anomaliesDetected:
                this.anomaliesDetected.length,

            cheatScore:
                this.getCheatScore(),

            anomalyBreakdown:
                this.anomalyBreakdown || {}
        };
    }


    // ==========================================================
    // UPDATE STATUS
    // ==========================================================

    updateStatus(
        message,
        state = "info"
    ) {

        const statusEl =
            document.getElementById(
                "ai-monitor-status"
            );

        if (statusEl) {

            statusEl.textContent =
                message;

            statusEl.className =
                `ai-monitor-status status-${state}`;
        }

        if (this.onStatusChange) {

            this.onStatusChange(
                message,
                state
            );
        }
    }


    // ==========================================================
    // LOG
    // ==========================================================

    log(message) {

        console.log(
            `[SnoopMonitor] ${message}`
        );
    }
}


// ============================================================
// EXPORT
// ============================================================

if (
    typeof module !== "undefined" &&
    module.exports
) {

    module.exports =
        SnoopMonitor;
}