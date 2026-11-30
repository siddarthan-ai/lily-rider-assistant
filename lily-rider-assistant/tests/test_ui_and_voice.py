"""Tests verifying delivery-partner dashboard UI, voice mode controls, and Indian language catalog."""

import glob
import os
import re

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_delivery_partner_dashboard_and_demo_labels(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    # Safety & voice settings (Home Voice Assistant card removed)
    assert "Voice Assistant" not in html
    assert "Tell LILY what happened on your delivery." not in html
    assert "Stationary use only" in html
    assert "Safety &amp; Mode" in html
    assert "Simulated delivery mode" in html
    assert "Voice Interaction Mode" in html
    assert "Tap to Speak" in html
    assert "Press and Hold to Speak" in html
    assert 'id="customer-status-panel" class="compact-status-panel hidden"' in html

    # Delivery partner dashboard items & explicit demo/simulated labels
    assert "ONLINE · On Duty" in html
    assert "Today's gross earnings" in html
    assert "Est. Earnings After Expenses" in html
    assert "Orders Accepted" in html
    assert "Orders Delivered" in html
    assert "Orders Cancelled" in html
    assert "Distance Travelled" in html
    assert "Estimated Fuel Expenses" in html
    assert "Simulated Demo" in html
    assert "Simulated demo shift metrics" in html

    # Notification bell, unread badge, and dedicated panel
    assert 'id="notifications-bell-btn"' in html
    assert 'id="notifications-unread-badge"' in html
    assert 'id="view-notifications"' in html
    assert "Mark All as Read" in html

    # Two customer message modes UI
    assert "How should LILY prepare your message?" in html
    assert 'id="msg-mode-auto-correct"' in html
    assert 'id="msg-mode-original"' in html
    assert 'id="customer-original-transcript"' in html


def test_all_js_dom_ids_exist_in_template():
    with open(
        os.path.join(PROJECT_ROOT, "templates", "index.html"), "r", encoding="utf-8"
    ) as f:
        html = f.read()

    html_ids = set(re.findall(r'id="([^"]+)"', html))
    js_ids = set()
    for path in glob.glob(os.path.join(PROJECT_ROOT, "static", "js", "*.js")):
        with open(path, "r", encoding="utf-8") as jf:
            js_ids.update(re.findall(r'getElementById\("([^"]+)"\)', jf.read()))

    missing = js_ids - html_ids
    assert not missing, f"Missing DOM IDs in index.html: {missing}"


def test_22_indian_languages_and_english_india_present_in_voice_catalog():
    with open(
        os.path.join(PROJECT_ROOT, "static", "js", "voice.js"), "r", encoding="utf-8"
    ) as f:
        voice_js = f.read()

    expected_languages = [
        ("en-IN", "English (India)"),
        ("as-IN", "Assamese"),
        ("bn-IN", "Bengali"),
        ("brx-IN", "Bodo"),
        ("doi-IN", "Dogri"),
        ("gu-IN", "Gujarati"),
        ("hi-IN", "Hindi"),
        ("kn-IN", "Kannada"),
        ("ks-IN", "Kashmiri"),
        ("kok-IN", "Konkani"),
        ("mai-IN", "Maithili"),
        ("ml-IN", "Malayalam"),
        ("mni-IN", "Manipuri"),
        ("mr-IN", "Marathi"),
        ("ne-NP", "Nepali"),
        ("or-IN", "Odia"),
        ("pa-IN", "Punjabi"),
        ("sa-IN", "Sanskrit"),
        ("sat-IN", "Santali"),
        ("sd-IN", "Sindhi"),
        ("ta-IN", "Tamil"),
        ("te-IN", "Telugu"),
        ("ur-IN", "Urdu"),
    ]
    for code, name in expected_languages:
        assert f'code: "{code}"' in voice_js, f"Missing locale {code}"
        assert name in voice_js, f"Missing language {name}"


def test_voice_recording_controls_and_lifecycle_safeguards(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    # Home view has no Voice Assistant card, recording controls, fallback input, or sample chips;
    # Customer Updates and Road Hazards keep their main mic button without separate timer/status boxes.
    for removed_id in (
        "home-mic-btn",
        "home-mic-label",
        "home-mic-caption",
        "home-rec-status",
        "home-rec-timer",
        "home-rec-interim",
        "home-recording-bar",
        "home-stop-btn",
        "home-text-input",
        "home-parse-btn",
        "home-voice-result",
    ):
        assert f'id="{removed_id}"' not in html
    assert "home-sample-chip" not in html
    assert "hero-card" not in html

    for prefix in ("customer", "hazard"):
        assert f'id="{prefix}-mic-btn"' in html
        assert f'id="{prefix}-recording-bar"' not in html
        assert f'id="{prefix}-rec-timer"' not in html
        assert f'id="{prefix}-rec-interim"' not in html
        assert f'id="{prefix}-stop-btn"' not in html

    assert "Manual Stop Only" in html

    with open(
        os.path.join(PROJECT_ROOT, "static", "js", "voice.js"), "r", encoding="utf-8"
    ) as f:
        voice_js = f.read()

    # Ensure continuous recognition + max duration safety limit + responsive post-speech timeout
    assert "recognition.continuous = true;" in voice_js
    assert "recognition.interimResults = true;" in voice_js
    assert "DEFAULT_MAX_DURATION_MS" in voice_js
    assert "DEFAULT_SILENCE_TIMEOUT_MS = 2200" in voice_js
    assert "POST_SPEECH_CONFIRM_MS" in voice_js
    assert "onspeechend" in voice_js
    assert "extractSegmentText" in voice_js
    assert "echoCancellation: false" in voice_js
    assert "noiseSuppression: false" in voice_js
    assert "releaseAudioResources" in voice_js
    assert "stopListening" in voice_js
    assert "pagehide" in voice_js
    assert "persistedSegments" in voice_js
    assert 'value="2200" selected' in html

    with open(
        os.path.join(PROJECT_ROOT, "static", "js", "app.js"), "r", encoding="utf-8"
    ) as af:
        app_js = af.read()
    assert "silenceTimeoutMs: 2200" in app_js
    assert "stopListening({ immediate: true })" in app_js

    with open(
        os.path.join(PROJECT_ROOT, "static", "js", "customer.js"), "r", encoding="utf-8"
    ) as cf:
        customer_js = cf.read()
    assert "onInterim:" in customer_js
    assert "LilyVoice.isListening()" in customer_js


def test_no_automatic_tts_on_customer_message_generation():
    for filename in ("app.js", "customer.js", "hazards.js", "map.js", "notifications.js", "voice.js"):
        with open(
            os.path.join(PROJECT_ROOT, "static", "js", filename), "r", encoding="utf-8"
        ) as f:
            content = f.read()
        assert "speechSynthesis" not in content, f"Unexpected speechSynthesis reference in {filename}"
        assert "SpeechSynthesisUtterance" not in content, f"Unexpected SpeechSynthesisUtterance in {filename}"
        assert "LilyVoice.speak(" not in content, f"Unexpected LilyVoice.speak() call in {filename}"

    with open(os.path.join(PROJECT_ROOT, "static", "js", "voice.js"), "r", encoding="utf-8") as vf:
        voice_js = vf.read()
    assert "hasSynthesis = false" in voice_js
    assert "AudioContext" in voice_js  # Microphone RMS diagnostic remains intact
    assert "SpeechRecognition" in voice_js  # Speech-to-Text remains intact




