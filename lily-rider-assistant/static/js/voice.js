/**
 * Web Speech API wrapper supporting Tap-to-Speak & Press-and-Hold modes,
 * pause-tolerant continuous recognition, prompt speech-end completion via onspeechend,
 * and explicit microphone diagnostics with speaker-friendly constraints.
 */
window.LilyVoice = (() => {
  const SpeechRecognitionCtor =
    window.SpeechRecognition || window.webkitSpeechRecognition || null;
  const hasRecognition = Boolean(SpeechRecognitionCtor);
  const hasSynthesis = false;

  const DEFAULT_SILENCE_TIMEOUT_MS = 2200;
  const POST_SPEECH_CONFIRM_MS = 900;
  const INITIAL_START_GRACE_MS = 6000;
  const INTERIM_FINALIZATION_GRACE_MS = 600;
  const DEFAULT_MAX_DURATION_MS = 45000;
  const MAX_AUTO_RESTARTS = 10;
  const SETTINGS_VERSION = 2;
  const LOW_INPUT_RMS_THRESHOLD = 0.004;

  const LANGUAGE_CATALOG = [
    { code: "en-IN", label: "English (India) — English & Tanglish", browserSupport: "likely" },
    { code: "en-US", label: "English (US)", browserSupport: "likely" },
    { code: "as-IN", label: "Assamese (as-IN)", browserSupport: "limited" },
    { code: "bn-IN", label: "Bengali (bn-IN)", browserSupport: "likely" },
    { code: "brx-IN", label: "Bodo (brx-IN)", browserSupport: "limited" },
    { code: "doi-IN", label: "Dogri (doi-IN)", browserSupport: "limited" },
    { code: "gu-IN", label: "Gujarati (gu-IN)", browserSupport: "likely" },
    { code: "hi-IN", label: "Hindi (hi-IN)", browserSupport: "likely" },
    { code: "kn-IN", label: "Kannada (kn-IN)", browserSupport: "likely" },
    { code: "ks-IN", label: "Kashmiri (ks-IN)", browserSupport: "limited" },
    { code: "kok-IN", label: "Konkani (kok-IN)", browserSupport: "limited" },
    { code: "mai-IN", label: "Maithili (mai-IN)", browserSupport: "limited" },
    { code: "ml-IN", label: "Malayalam (ml-IN)", browserSupport: "likely" },
    { code: "mni-IN", label: "Manipuri (mni-IN)", browserSupport: "limited" },
    { code: "mr-IN", label: "Marathi (mr-IN)", browserSupport: "likely" },
    { code: "ne-NP", label: "Nepali (ne-NP)", browserSupport: "likely" },
    { code: "or-IN", label: "Odia (or-IN)", browserSupport: "limited" },
    { code: "pa-IN", label: "Punjabi (pa-IN)", browserSupport: "likely" },
    { code: "sa-IN", label: "Sanskrit (sa-IN)", browserSupport: "limited" },
    { code: "sat-IN", label: "Santali (sat-IN)", browserSupport: "limited" },
    { code: "sd-IN", label: "Sindhi (sd-IN)", browserSupport: "limited" },
    { code: "ta-IN", label: "Tamil (ta-IN)", browserSupport: "likely" },
    { code: "te-IN", label: "Telugu (te-IN)", browserSupport: "likely" },
    { code: "ur-IN", label: "Urdu (ur-IN)", browserSupport: "likely" },
  ];

  const runtimeUnsupportedLocales = new Set();
  let activeSession = null;
  let sessionCounter = 0;

  function resolveSilenceTimeoutMs(saved) {
    if (!saved || saved.silenceTimeoutMs === undefined) {
      return DEFAULT_SILENCE_TIMEOUT_MS;
    }
    const rawSilence = Number(saved.silenceTimeoutMs);
    if (!Number.isFinite(rawSilence) || rawSilence < 0) {
      return DEFAULT_SILENCE_TIMEOUT_MS;
    }
    // Migrate only unversioned stale defaults (4000/6000) unless explicitly selected by user
    const isLegacyUnversionedDefault =
      saved.settingsVersion === undefined &&
      saved.silenceTimeoutExplicit !== true &&
      (rawSilence === 4000 || rawSilence === 6000);
    return isLegacyUnversionedDefault ? DEFAULT_SILENCE_TIMEOUT_MS : rawSilence;
  }

  function getSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem("lily_settings") || "{}");
      const rawPostConfirm = Number(saved.postSpeechConfirmMs);
      return {
        voiceLang: saved.voiceLang || "en-IN",
        voiceMode: saved.voiceMode === "hold" ? "hold" : "tap",
        silenceTimeoutMs: resolveSilenceTimeoutMs(saved),
        postSpeechConfirmMs:
          saved.postSpeechConfirmMs !== undefined && Number.isFinite(rawPostConfirm) && rawPostConfirm > 0
            ? rawPostConfirm
            : POST_SPEECH_CONFIRM_MS,
        maxDurationMs: Number(saved.maxDurationMs) || DEFAULT_MAX_DURATION_MS,
        settingsVersion: saved.settingsVersion || SETTINGS_VERSION,
      };
    } catch {
      return {
        voiceLang: "en-IN",
        voiceMode: "tap",
        silenceTimeoutMs: DEFAULT_SILENCE_TIMEOUT_MS,
        postSpeechConfirmMs: POST_SPEECH_CONFIRM_MS,
        maxDurationMs: DEFAULT_MAX_DURATION_MS,
        settingsVersion: SETTINGS_VERSION,
      };
    }
  }

  function formatDuration(ms) {
    const totalSec = Math.max(0, Math.floor(ms / 1000));
    const mins = String(Math.floor(totalSec / 60)).padStart(2, "0");
    const secs = String(totalSec % 60).padStart(2, "0");
    return `${mins}:${secs}`;
  }

  function getLanguageCatalog() {
    return LANGUAGE_CATALOG.slice();
  }

  function getLanguageSupportInfo(langCode) {
    const entry = LANGUAGE_CATALOG.find((item) => item.code === langCode) || {
      code: langCode,
      label: langCode,
      browserSupport: "limited",
    };

    if (!hasRecognition) {
      return {
        status: "unsupported",
        label: entry.label,
        message:
          "Speech recognition is not supported by this browser. Use the text input box instead.",
      };
    }

    if (runtimeUnsupportedLocales.has(langCode)) {
      return {
        status: "unsupported",
        label: entry.label,
        message: `${entry.label} was rejected as unsupported by this browser's speech engine. Switch to English (India) or use text input.`,
      };
    }

    if (entry.browserSupport === "limited") {
      return {
        status: "limited",
        label: entry.label,
        message: `${entry.label} has limited or unsupported speech recognition in most browsers. If recognition fails, text input always works. Note: LILY's offline parser understands English and Tanglish commands natively.`,
      };
    }

    return {
      status: "likely",
      label: entry.label,
      message: `${entry.label} is commonly supported in Chromium browsers (Chrome/Edge). Actual availability depends on your OS/browser speech engine; offline command parsing works best in English or Tanglish.`,
    };
  }

  function getSupportSummary() {
    return hasRecognition ? "Mic Ready" : "Text Fallback";
  }

  function isListening() {
    return Boolean(activeSession);
  }

  function releaseAudioResources(session) {
    if (!session) return;
    if (session.rmsPollTimer) {
      clearInterval(session.rmsPollTimer);
      session.rmsPollTimer = null;
    }
    if (session.audioSource) {
      try {
        session.audioSource.disconnect();
      } catch {
        // Ignore disconnect errors during teardown
      }
      session.audioSource = null;
    }
    if (session.audioAnalyser) {
      try {
        session.audioAnalyser.disconnect();
      } catch {
        // Ignore disconnect errors during teardown
      }
      session.audioAnalyser = null;
    }
    if (session.audioContext) {
      try {
        if (typeof session.audioContext.close === "function" && session.audioContext.state !== "closed") {
          Promise.resolve(session.audioContext.close()).catch(() => {});
        }
      } catch {
        // Ignore close errors during teardown
      }
      session.audioContext = null;
    }
    if (session.micStream && typeof session.micStream.getTracks === "function") {
      try {
        session.micStream.getTracks().forEach((track) => {
          try {
            track.stop();
          } catch {
            // Ignore track stop errors
          }
        });
      } catch {
        // Ignore getTracks errors
      }
      session.micStream = null;
      session.audioTrack = null;
    }
  }

  function clearSessionTimers(session) {
    if (!session) return;
    if (session.silenceTimer) {
      clearTimeout(session.silenceTimer);
      session.silenceTimer = null;
    }
    if (session.maxDurationTimer) {
      clearTimeout(session.maxDurationTimer);
      session.maxDurationTimer = null;
    }
    if (session.tickTimer) {
      clearInterval(session.tickTimer);
      session.tickTimer = null;
    }
  }

  function extractSegmentText(session) {
    if (!session) return "";
    return [session.currentFinals, session.currentInterim]
      .map((s) => (s || "").trim())
      .filter(Boolean)
      .join(" ")
      .trim();
  }

  function combineSessionTranscript(session) {
    if (!session) return "";
    const parts = [
      ...session.persistedSegments,
      extractSegmentText(session),
    ]
      .map((s) => (s || "").trim())
      .filter(Boolean);
    return parts.join(" ").trim();
  }

  function resetSilenceTimer(session, delayOverrideMs) {
    if (!session) return;
    if (session.silenceTimer) {
      clearTimeout(session.silenceTimer);
      session.silenceTimer = null;
    }
    // Only auto-stop on silence in tap mode when silenceTimeoutMs > 0
    if (session.mode !== "tap" || session.silenceTimeoutMs <= 0) {
      session.silenceDeadline = null;
      return;
    }

    const hasTranscript = Boolean(combineSessionTranscript(session));
    const defaultWait = hasTranscript
      ? session.silenceTimeoutMs
      : Math.max(session.silenceTimeoutMs, session.initialGraceMs);
    const waitMs = delayOverrideMs !== undefined ? delayOverrideMs : defaultWait;
    session.silenceDeadline = Date.now() + waitMs;

    session.silenceTimer = setTimeout(() => {
      if (!activeSession || activeSession.id !== session.id) return;
      // If trailing words are still interim, allow one brief grace window so final words are not cut off
      if ((session.currentInterim || "").trim() && session.interimGraceUsed !== true) {
        session.interimGraceUsed = true;
        resetSilenceTimer(session, INTERIM_FINALIZATION_GRACE_MS);
        return;
      }
      session.stoppedBySilence = true;
      stopListening();
    }, waitMs);
  }

  function stopListening({ immediate = false } = {}) {
    if (!activeSession) return;
    const session = activeSession;
    session.pendingStop = true;
    clearSessionTimers(session);

    if (immediate) {
      releaseAudioResources(session);
      if (session.recognition) {
        try {
          if (typeof session.recognition.abort === "function") {
            session.recognition.abort();
          } else {
            session.recognition.stop();
          }
        } catch {
          // Ignore abort/stop errors during immediate teardown
        }
      }
      if (typeof session.finalize === "function") {
        session.finalize();
      }
      return;
    }

    if (session.recognition) {
      try {
        session.recognition.stop();
      } catch {
        if (typeof session.finalize === "function") {
          session.finalize();
        }
      }
    }
  }

  async function inspectAudioDevicesAndAcquireStream(session) {
    const diag = session.audioDiagnostics;
    const hasMediaDevices =
      typeof navigator !== "undefined" &&
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function";

    if (!hasMediaDevices) {
      diag.note = "Browser MediaDevices API unavailable; using default SpeechRecognition mic.";
      return { ok: true, stream: null };
    }

    if (typeof navigator.mediaDevices.enumerateDevices === "function") {
      try {
        const devices = await navigator.mediaDevices.enumerateDevices();
        const inputs = (devices || []).filter((d) => d && d.kind === "audioinput");
        diag.inputDeviceCount = inputs.length;
        diag.availableDevices = inputs.map((d) => d.label || "Microphone").filter(Boolean);
        if (inputs.length === 0) {
          diag.errorMessage =
            "No microphone input devices detected. Connect or enable a laptop microphone, or type below.";
          return { ok: false, stream: null };
        }
      } catch {
        // Continue to getUserMedia if enumerateDevices fails before permission grant
      }
    }

    // Request speaker-friendly capture constraints for this session only (avoids phone playback suppression)
    const preferredConstraints = {
      audio: {
        echoCancellation: false,
        noiseSuppression: false,
        autoGainControl: true,
      },
    };

    let stream = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia(preferredConstraints);
    } catch (err) {
      const errName = err && err.name ? err.name : "";
      if (errName === "OverconstrainedError" || errName === "ConstraintNotSatisfiedError") {
        try {
          stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          diag.constraintsFallback = true;
        } catch (fallbackErr) {
          err = fallbackErr;
        }
      }
      if (!stream) {
        const code = err && err.name ? err.name : "Error";
        if (code === "NotAllowedError" || code === "PermissionDeniedError") {
          diag.errorMessage =
            "Microphone permission denied. Allow microphone access in browser settings or type below.";
        } else if (code === "NotFoundError" || code === "DevicesNotFoundError") {
          diag.errorMessage =
            "No microphone was detected on this device. Check input settings or type below.";
        } else if (code === "NotReadableError" || code === "TrackStartError") {
          diag.errorMessage =
            "Microphone is busy or blocked by another application. Close other audio apps or type below.";
        } else {
          diag.errorMessage = `Unable to access microphone (${code}). You can type your command below.`;
        }
        return { ok: false, stream: null };
      }
    }

    const track =
      typeof stream.getAudioTracks === "function" ? stream.getAudioTracks()[0] || null : null;
    if (!track) {
      diag.errorMessage = "Selected audio stream has no live microphone track.";
      try {
        stream.getTracks().forEach((t) => t.stop());
      } catch {
        // Ignore cleanup errors
      }
      return { ok: false, stream: null };
    }

    diag.deviceLabel = track.label || diag.availableDevices[0] || "Default microphone";
    if (typeof track.getSettings === "function") {
      try {
        const applied = track.getSettings() || {};
        diag.echoCancellation = applied.echoCancellation;
        diag.noiseSuppression = applied.noiseSuppression;
        diag.autoGainControl = applied.autoGainControl;
      } catch {
        // Ignore getSettings errors
      }
    }

    // Attach read-only AnalyserNode to detect muted/silent mic hardware (never stops recording)
    const AudioCtx =
      typeof window !== "undefined" ? window.AudioContext || window.webkitAudioContext : null;
    if (AudioCtx) {
      try {
        const ctx = new AudioCtx();
        const source = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 1024;
        source.connect(analyser);

        session.audioContext = ctx;
        session.audioSource = source;
        session.audioAnalyser = analyser;
        diag.hasAudioMonitor = true;

        const samples = new Uint8Array(analyser.fftSize);
        session.rmsPollTimer = setInterval(() => {
          if (!activeSession || activeSession.id !== session.id || !session.audioAnalyser) return;
          session.audioAnalyser.getByteTimeDomainData(samples);
          let sumSq = 0;
          for (let i = 0; i < samples.length; i += 1) {
            const centered = (samples[i] - 128) / 128;
            sumSq += centered * centered;
          }
          const rms = Math.sqrt(sumSq / samples.length);
          diag.lastRms = rms;
          if (rms > diag.peakRms) {
            diag.peakRms = rms;
          }
        }, 150);
      } catch {
        // AudioContext diagnostics are optional; continue without failing recognition
      }
    }

    return { ok: true, stream, track };
  }

  function buildNoTranscriptDiagnosticMessage(session) {
    const diag = session.audioDiagnostics;
    if (session.stoppedByMaxDuration) {
      return "Maximum recording limit reached with no clear speech detected.";
    }
    if (diag.hasAudioMonitor) {
      const micName = diag.deviceLabel || "microphone";
      if (diag.peakRms < LOW_INPUT_RMS_THRESHOLD) {
        return `No audio signal reached "${micName}" (input level too low or muted). Check selected microphone or speaker volume.`;
      }
      if (session.stoppedBySilence || !session.pendingStop) {
        return `Sound reached "${micName}", but speech was not recognized. Hold phone closer, check language (${session.voiceLang}), or reduce laptop noise suppression.`;
      }
    }
    if (session.stoppedBySilence) {
      return "Stopped after silence. Tap the mic and speak clearly, or type below.";
    }
    return "No clear speech was heard. Please repeat your command while stationary.";
  }

  function listen({
    onStart,
    onResult,
    onInterim,
    onTimerTick,
    onError,
    onEnd,
    modeOverride,
    silenceTimeoutOverride,
    postSpeechConfirmOverride,
    initialGraceOverride,
    maxDurationOverride,
  } = {}) {
    if (!hasRecognition) {
      if (onError) {
        onError(
          "Speech recognition is not supported in this browser. Please type your command below."
        );
      }
      if (onEnd) onEnd();
      return null;
    }

    if (activeSession) {
      const previousSession = activeSession;
      stopListening();
      clearSessionTimers(previousSession);
      releaseAudioResources(previousSession);
    }

    const settings = getSettings();
    const effectiveMode = modeOverride || settings.voiceMode;
    const silenceTimeoutMs =
      silenceTimeoutOverride !== undefined ? silenceTimeoutOverride : settings.silenceTimeoutMs;
    const postSpeechConfirmMs =
      postSpeechConfirmOverride !== undefined
        ? postSpeechConfirmOverride
        : settings.postSpeechConfirmMs;
    const initialGraceMs =
      initialGraceOverride !== undefined ? initialGraceOverride : INITIAL_START_GRACE_MS;
    const maxDurationMs =
      maxDurationOverride !== undefined ? maxDurationOverride : settings.maxDurationMs;

    const sessionId = ++sessionCounter;
    const session = {
      id: sessionId,
      mode: effectiveMode,
      voiceLang: settings.voiceLang,
      silenceTimeoutMs,
      postSpeechConfirmMs,
      initialGraceMs,
      maxDurationMs,
      startedAt: Date.now(),
      lastSpeechAt: Date.now(),
      silenceDeadline: null,
      speechEnded: false,
      recognition: null,
      micStream: null,
      audioTrack: null,
      audioContext: null,
      audioSource: null,
      audioAnalyser: null,
      rmsPollTimer: null,
      trackModeEnabled: true,
      trackFallbackAttempted: false,
      silenceTimer: null,
      maxDurationTimer: null,
      tickTimer: null,
      pendingStop: false,
      stoppedBySilence: false,
      stoppedByMaxDuration: false,
      fatalError: false,
      hadError: false,
      interimGraceUsed: false,
      autoRestartCount: 0,
      persistedSegments: [],
      currentFinals: "",
      currentInterim: "",
      hasStartedOnce: false,
      audioDiagnostics: {
        deviceLabel: "",
        inputDeviceCount: null,
        availableDevices: [],
        hasAudioMonitor: false,
        peakRms: 0,
        lastRms: 0,
        trackModeUsed: false,
        trackModeFallback: false,
        note: "",
        errorMessage: "",
      },
      callbacks: { onStart, onResult, onInterim, onTimerTick, onError, onEnd },
    };

    activeSession = session;

    function startMaxAndTickTimers() {
      if (!session.maxDurationTimer) {
        session.maxDurationTimer = setTimeout(() => {
          if (!activeSession || activeSession.id !== sessionId) return;
          session.stoppedByMaxDuration = true;
          stopListening();
        }, session.maxDurationMs);
      }
      if (!session.tickTimer) {
        if (onTimerTick) onTimerTick(0, session.maxDurationMs);
        session.tickTimer = setInterval(() => {
          if (!activeSession || activeSession.id !== sessionId) return;
          if (onTimerTick) {
            onTimerTick(Date.now() - session.startedAt, session.maxDurationMs);
          }
        }, 500);
      }
    }

    function finalizeSession() {
      if (session.finalized) return;
      session.finalized = true;
      clearSessionTimers(session);
      const diagnosticsSnapshot = { ...session.audioDiagnostics };
      releaseAudioResources(session);
      if (activeSession && activeSession.id === sessionId) {
        activeSession = null;
      }

      const finalText = combineSessionTranscript(session);
      if (finalText && onResult) {
        onResult(finalText, diagnosticsSnapshot);
      } else if (!finalText && !session.hadError && onError) {
        if (session.stoppedBySilence || session.stoppedByMaxDuration || !session.pendingStop) {
          onError(buildNoTranscriptDiagnosticMessage(session), diagnosticsSnapshot);
        }
      }

      if (onEnd) onEnd(diagnosticsSnapshot);
    }
    session.finalize = finalizeSession;

    function startRecognitionSafely(recognition) {
      const canPassTrack = Boolean(
        session.trackModeEnabled &&
          session.audioTrack &&
          session.audioTrack.readyState === "live"
      );

      if (canPassTrack) {
        try {
          recognition.start(session.audioTrack);
          session.audioDiagnostics.trackModeUsed = true;
          return true;
        } catch {
          // Browser rejected MediaStreamTrack argument: fall back cleanly to default SpeechRecognition path
          session.trackModeEnabled = false;
          session.audioDiagnostics.trackModeUsed = false;
          session.audioDiagnostics.trackModeFallback = true;
          session.audioDiagnostics.note =
            "Browser does not support MediaStreamTrack input on SpeechRecognition; using default microphone path.";
          releaseAudioResources(session);
        }
      }

      recognition.start();
      return true;
    }

    function spawnRecognitionInstance() {
      if (!activeSession || activeSession.id !== sessionId) return false;
      if (session.pendingStop) {
        finalizeSession();
        return false;
      }

      let recognition;
      try {
        recognition = new SpeechRecognitionCtor();
      } catch {
        session.hadError = true;
        session.fatalError = true;
        if (onError) {
          onError("Unable to initialize speech recognition. Please use text input.");
        }
        finalizeSession();
        return false;
      }

      session.recognition = recognition;
      session.currentFinals = "";
      session.currentInterim = "";

      recognition.lang = session.voiceLang;
      recognition.maxAlternatives = 1;
      recognition.continuous = true;
      recognition.interimResults = true;

      recognition.onstart = () => {
        if (!activeSession || activeSession.id !== sessionId) return;
        if (session.pendingStop) {
          stopListening();
          return;
        }
        if (!session.hasStartedOnce) {
          session.hasStartedOnce = true;
          startMaxAndTickTimers();
          resetSilenceTimer(session);
          if (onStart) onStart({ ...session.audioDiagnostics });
        }
      };

      recognition.onspeechstart = () => {
        if (!activeSession || activeSession.id !== sessionId) return;
        session.speechEnded = false;
        session.lastSpeechAt = Date.now();
        resetSilenceTimer(session);
      };

      recognition.onspeechend = () => {
        if (!activeSession || activeSession.id !== sessionId) return;
        session.speechEnded = true;
        // Tighten confirmation window only when words are already finalized and user allows auto-stop
        if (
          session.mode === "tap" &&
          session.silenceTimeoutMs > 0 &&
          combineSessionTranscript(session) &&
          !(session.currentInterim || "").trim()
        ) {
          const confirmMs = Math.min(session.silenceTimeoutMs, session.postSpeechConfirmMs);
          const remainingMs =
            session.silenceDeadline !== null
              ? Math.max(0, session.silenceDeadline - Date.now())
              : confirmMs;
          resetSilenceTimer(session, Math.min(remainingMs, confirmMs));
        }
      };

      recognition.onsoundstart = () => {
        if (!activeSession || activeSession.id !== sessionId) return;
        // Extend initial wait only before words arrive so street/ambient noise does not delay post-speech completion
        if (!combineSessionTranscript(session)) {
          resetSilenceTimer(session);
        }
      };

      recognition.onresult = (event) => {
        if (!activeSession || activeSession.id !== sessionId) return;

        let finals = "";
        let interim = "";
        for (let i = 0; i < event.results.length; i += 1) {
          const res = event.results[i];
          const piece = (res[0]?.transcript || "").trim();
          if (!piece) continue;
          if (res.isFinal) {
            finals = finals ? `${finals} ${piece}` : piece;
          } else {
            interim = interim ? `${interim} ${piece}` : piece;
          }
        }
        session.currentFinals = finals;
        session.currentInterim = interim;

        if (finals || interim) {
          session.lastSpeechAt = Date.now();
          session.interimGraceUsed = false;
          if (interim) {
            session.speechEnded = false;
          }
          const nextTimeoutMs =
            session.speechEnded && !interim && session.silenceTimeoutMs > 0
              ? Math.min(session.silenceTimeoutMs, session.postSpeechConfirmMs)
              : undefined;
          resetSilenceTimer(session, nextTimeoutMs);
        }

        if (onInterim) {
          onInterim(combineSessionTranscript(session));
        }
      };

      recognition.onerror = (event) => {
        if (!activeSession || activeSession.id !== sessionId) return;
        const code = event.error || "unknown";

        if (code === "language-not-supported") {
          runtimeUnsupportedLocales.add(session.voiceLang);
        }

        if (code === "aborted" && session.pendingStop) {
          return;
        }

        // If getUserMedia track + SpeechRecognition clashed on audio device, release track and retry default mic once
        if (
          code === "audio-capture" &&
          session.micStream &&
          !session.hasStartedOnce &&
          !session.trackFallbackAttempted
        ) {
          session.trackFallbackAttempted = true;
          session.trackModeEnabled = false;
          session.audioDiagnostics.trackModeUsed = false;
          session.audioDiagnostics.trackModeFallback = true;
          session.audioDiagnostics.note =
            "Fell back to default SpeechRecognition microphone path after track conflict.";
          releaseAudioResources(session);
          return;
        }

        if (
          code === "no-speech" &&
          !session.pendingStop &&
          Date.now() - session.startedAt < session.maxDurationMs - 1000 &&
          session.autoRestartCount < MAX_AUTO_RESTARTS
        ) {
          return;
        }

        session.hadError = true;
        session.fatalError = true;
        clearSessionTimers(session);

        const messages = {
          "not-allowed": "Microphone permission denied. You can type your command instead.",
          "service-not-allowed": "Microphone access is blocked by browser settings. Please type below.",
          "no-speech": buildNoTranscriptDiagnosticMessage(session),
          "audio-capture": "No microphone was detected on this device.",
          network: "Speech recognition network error. Use text input below.",
          "language-not-supported": `Selected language (${session.voiceLang}) is not supported by this browser's speech engine.`,
        };
        if (onError) {
          onError(messages[code] || `Speech recognition error (${code}). Please type below.`);
        }
      };

      recognition.onend = () => {
        if (!activeSession || activeSession.id !== sessionId) return;

        const segmentText = extractSegmentText(session);
        if (segmentText) {
          session.persistedSegments.push(segmentText);
        }
        session.currentFinals = "";
        session.currentInterim = "";

        const silenceAlreadyElapsed =
          session.mode === "tap" &&
          session.silenceTimeoutMs > 0 &&
          session.persistedSegments.length > 0 &&
          session.silenceDeadline !== null &&
          Date.now() >= session.silenceDeadline;
        if (silenceAlreadyElapsed) {
          session.stoppedBySilence = true;
        }

        const withinMaxDuration = Date.now() - session.startedAt < session.maxDurationMs - 500;
        const shouldAutoContinue =
          !session.pendingStop &&
          !session.stoppedBySilence &&
          !session.stoppedByMaxDuration &&
          !session.fatalError &&
          withinMaxDuration &&
          session.autoRestartCount < MAX_AUTO_RESTARTS;

        if (shouldAutoContinue) {
          session.autoRestartCount += 1;
          spawnRecognitionInstance();
          return;
        }

        finalizeSession();
      };

      try {
        startRecognitionSafely(recognition);
        return true;
      } catch {
        session.hadError = true;
        session.fatalError = true;
        if (onError) onError("Unable to start microphone. Please use text input.");
        finalizeSession();
        return false;
      }
    }

    // Skip async hop when MediaDevices API is absent (keeps synchronous behavior in minimal environments)
    const hasMediaDevices =
      typeof navigator !== "undefined" &&
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function";

    if (!hasMediaDevices) {
      session.audioDiagnostics.note =
        "Browser MediaDevices API unavailable; using default SpeechRecognition mic.";
      spawnRecognitionInstance();
      return sessionId;
    }

    inspectAudioDevicesAndAcquireStream(session).then((prep) => {
      if (!activeSession || activeSession.id !== sessionId || session.pendingStop) {
        if (prep && prep.stream) {
          try {
            prep.stream.getTracks().forEach((t) => t.stop());
          } catch {
            // Ignore cleanup errors
          }
        }
        releaseAudioResources(session);
        if (activeSession && activeSession.id === sessionId) {
          finalizeSession();
        }
        return;
      }

      if (!prep.ok) {
        session.hadError = true;
        session.fatalError = true;
        if (onError) {
          onError(session.audioDiagnostics.errorMessage || "Unable to access microphone.");
        }
        finalizeSession();
        return;
      }

      session.micStream = prep.stream;
      session.audioTrack = prep.track || null;
      spawnRecognitionInstance();
    }).catch(() => {
      if (!activeSession || activeSession.id !== sessionId) return;
      session.hadError = true;
      session.fatalError = true;
      if (onError) {
        onError("Unable to access microphone. Please type your command below.");
      }
      finalizeSession();
    });

    return sessionId;
  }

  /**
   * Bind a microphone button (and optional Stop button) cleanly for Tap & Press-and-Hold modes.
   */
  function bindMicButton(
    buttonEl,
    { onListeningStart, onResult, onInterim, onTimerTick, onError, onListeningEnd, stopBtnEl } = {}
  ) {
    if (!buttonEl) return;

    let holdingActive = false;
    let activePointerId = null;
    let buttonListening = false;

    function setVisualListening(listening) {
      buttonListening = listening;
      buttonEl.classList.toggle("recording", listening);
      buttonEl.setAttribute("aria-pressed", listening ? "true" : "false");
    }

    function startSession(mode) {
      if (buttonListening || isListening()) {
        return;
      }
      if (!hasRecognition) {
        if (onError) {
          onError(
            "Speech recognition is not supported in this browser. Please type your command below."
          );
        }
        return;
      }
      setVisualListening(true);
      if (onListeningStart) onListeningStart(mode);

      listen({
        modeOverride: mode,
        onResult: (transcript, diag) => {
          if (onResult) onResult(transcript, diag);
        },
        onInterim: (interim) => {
          if (onInterim) onInterim(interim);
        },
        onTimerTick: (elapsedMs, maxMs) => {
          if (onTimerTick) onTimerTick(elapsedMs, maxMs);
        },
        onError: (msg, diag) => {
          if (onError) onError(msg, diag);
        },
        onEnd: (diag) => {
          holdingActive = false;
          activePointerId = null;
          setVisualListening(false);
          if (onListeningEnd) onListeningEnd(diag);
        },
      });
    }

    function releaseHold(e) {
      if (!holdingActive) return;
      if (e && activePointerId !== null && e.pointerId !== undefined && e.pointerId !== activePointerId) {
        return;
      }
      holdingActive = false;
      activePointerId = null;
      stopListening();
    }

    if (stopBtnEl) {
      stopBtnEl.addEventListener("click", () => {
        if (buttonListening || isListening()) {
          holdingActive = false;
          activePointerId = null;
          stopListening();
        }
      });
    }

    buttonEl.addEventListener("click", (e) => {
      const { voiceMode } = getSettings();
      if (voiceMode !== "tap") {
        e.preventDefault();
        return;
      }
      if (buttonListening) {
        if (isListening()) {
          stopListening();
        } else {
          holdingActive = false;
          activePointerId = null;
          setVisualListening(false);
          if (onListeningEnd) onListeningEnd();
        }
      } else {
        startSession("tap");
      }
    });

    buttonEl.addEventListener("pointerdown", (e) => {
      const { voiceMode } = getSettings();
      if (voiceMode !== "hold") return;
      if (e.pointerType === "mouse" && e.button !== 0) return;
      if (holdingActive || buttonListening || isListening()) return;

      e.preventDefault();
      holdingActive = true;
      activePointerId = e.pointerId ?? null;
      if (buttonEl.setPointerCapture && activePointerId !== null) {
        try {
          buttonEl.setPointerCapture(activePointerId);
        } catch {
          // Ignore if capture is unsupported
        }
      }
      startSession("hold");
    });

    buttonEl.addEventListener("pointerup", releaseHold);
    buttonEl.addEventListener("pointercancel", releaseHold);
    buttonEl.addEventListener("lostpointercapture", releaseHold);
    window.addEventListener("blur", () => {
      if (holdingActive) {
        holdingActive = false;
        activePointerId = null;
        stopListening();
      }
    });

    buttonEl.addEventListener("contextmenu", (e) => {
      if (getSettings().voiceMode === "hold") {
        e.preventDefault();
      }
    });

    buttonEl.addEventListener("keydown", (e) => {
      if (getSettings().voiceMode !== "hold") return;
      if ((e.code === "Space" || e.code === "Enter") && !e.repeat && !holdingActive) {
        e.preventDefault();
        holdingActive = true;
        startSession("hold");
      }
    });

    buttonEl.addEventListener("keyup", (e) => {
      if (getSettings().voiceMode !== "hold") return;
      if (e.code === "Space" || e.code === "Enter") {
        e.preventDefault();
        holdingActive = false;
        stopListening();
      }
    });
  }

  // Ensure any active microphone session stops immediately when navigating away or refreshing
  if (typeof window !== "undefined") {
    const handleUnload = () => {
      if (activeSession) {
        stopListening({ immediate: true });
      }
    };
    window.addEventListener("pagehide", handleUnload);
    window.addEventListener("beforeunload", handleUnload);
  }

  // Automatic system TTS output is disabled; preserve safe no-op signature for callers.
  function speak(_text, onStatus) {
    if (onStatus) onStatus("Disabled");
    return false;
  }

  return {
    hasRecognition,
    hasSynthesis,
    DEFAULT_MAX_DURATION_MS,
    DEFAULT_SILENCE_TIMEOUT_MS,
    POST_SPEECH_CONFIRM_MS,
    INITIAL_START_GRACE_MS,
    formatDuration,
    getSettings,
    getLanguageCatalog,
    getLanguageSupportInfo,
    getSupportSummary,
    isListening,
    listen,
    stopListening,
    bindMicButton,
    speak,
  };
})();
