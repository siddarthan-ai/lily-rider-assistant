"""API and service tests for customer updates, simulated delivery, and health."""

from services.message_service import generate_customer_message


def test_health_and_dashboard_endpoints(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "ok"
    assert body["app"] == "LILY"
    assert body["database"] == "connected"
    assert body["api_keys_required"] is False
    assert body["messaging_mode"] == "simulated_local"

    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    dash_body = dash.get_json()
    assert dash_body["active_hazard_count"] == 0
    assert dash_body["total_messages_sent_simulated"] == 0


def test_main_page_loads_without_api_keys(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "LILY" in html
    assert "Your Voice. Your Road. Your Safety." in html


def test_customer_message_generation():
    msg = generate_customer_message(delay_minutes=5, reason="heavy traffic", rider_platform="Swiggy")
    assert "Swiggy" in msg
    assert "5 minutes" in msg
    assert "heavy traffic" in msg

    no_eta_msg = generate_customer_message(delay_minutes=None, reason="heavy traffic")
    assert "delayed" in no_eta_msg.lower()
    assert "heavy traffic" in no_eta_msg
    assert "minutes" not in no_eta_msg

    tamil_fuel_msg = generate_customer_message(
        delay_minutes=None,
        reason="my bike has run out of fuel",
        additional_context="the nearest petrol station is quite far away",
    )
    assert (
        tamil_fuel_msg
        == "Hello, I'm sorry, but I'll be delayed because my bike has run out of fuel, "
        "and the nearest petrol station is quite far away. "
        "Thank you for your patience."
    )
    assert "riding safely" not in tamil_fuel_msg
    assert "reach you soon" not in tamil_fuel_msg

    pothole_msg = generate_customer_message(
        delay_minutes=None,
        reason="the road has several potholes",
    )
    assert (
        pothole_msg
        == "Hello, I'm sorry, but I'll be delayed because the road has several potholes. "
        "Thank you for your patience."
    )


def test_customer_parse_and_simulated_send_flow(client):
    parse_res = client.post(
        "/api/customer/parse",
        json={"text": "Customer ku five minutes late nu sollu.", "platform": "Zepto"},
    )
    assert parse_res.status_code == 200
    parsed = parse_res.get_json()
    assert parsed["intent"] == "customer_update"
    assert parsed["delay_minutes"] == 5
    assert parsed["needs_clarification"] is False
    assert "5 minutes" in parsed["generated_message"]

    # Reject send without explicit user_confirmed=True
    unconfirmed_res = client.post(
        "/api/customer/send",
        json={
            "raw_command": parsed["raw_text"],
            "generated_message": parsed["generated_message"],
            "user_confirmed": False,
        },
    )
    assert unconfirmed_res.status_code == 400

    # Confirm and send simulated message
    send_res = client.post(
        "/api/customer/send",
        json={
            "raw_command": parsed["raw_text"],
            "generated_message": parsed["generated_message"],
            "delay_minutes": 5,
            "detected_language": parsed["detected_language"],
            "rider_platform": "Zepto",
            "user_confirmed": True,
        },
    )
    assert send_res.status_code == 201
    sent = send_res.get_json()
    assert sent["simulated"] is True
    assert sent["delivery_mode"] == "SIMULATED_LOCAL"
    assert "No real WhatsApp message or SMS was sent" in sent["provider_note"]
    assert "simulation" in sent["spoken_confirmation"].lower()

    history_res = client.get("/api/history")
    assert history_res.status_code == 200
    assert history_res.get_json()["count"] >= 1


def test_customer_invalid_inputs(client):
    assert client.post("/api/customer/parse", json={}).status_code == 400
    assert client.post("/api/customer/parse", json={"text": "   "}).status_code == 400
    assert (
        client.post(
            "/api/customer/parse",
            json={"text": "Late", "delay_minutes": 999},
        ).status_code
        == 400
    )
    assert client.post("/api/customer/send", json={"generated_message": ""}).status_code == 400


def test_customer_parse_clarification_and_spoken_prompts(client):
    # Clear duration -> no clarification, ready prompt, immediate generated_message
    for phrase, expected_min in [
        ("Heavy traffic, five minutes late.", 5),
        ("Traffic romba jasthi, 5 minutes late.", 5),
        ("I will be late by 10 minutes.", 10),
        ("I will reach 10 minutes late.", 10),
        ("Customer ku 5 minutes late nu sollu.", 5),
    ]:
        res = client.post("/api/customer/parse", json={"text": phrase, "platform": "Swiggy"})
        assert res.status_code == 200
        body = res.get_json()
        assert body["delay_minutes"] == expected_min
        assert body["needs_clarification"] is False
        assert body["suggested_delays"] == []
        assert body["generated_message"]
        assert (
            body["spoken_prompt"]
            == "Your customer update is ready. Please review it before sending."
        )

    # Clear reason without ETA -> generates message immediately without clarification popup
    res_tamil = client.post(
        "/api/customer/parse",
        json={
            "text": "நான் வரத்துக்கு லேட் ஆகும். என் வண்டியில் பெட்ரோல் இல்லை. பெட்ரோல் போடணும். பெட்ரோல் ஸ்டேஷன் ரொம்ப தூரமா இருக்கு.",
            "platform": "General",
        },
    )
    assert res_tamil.status_code == 200
    tamil_body = res_tamil.get_json()
    assert tamil_body["intent"] == "customer_update"
    assert tamil_body["delay_minutes"] is None
    assert tamil_body["eta_known"] is False
    assert tamil_body["needs_clarification"] is False
    assert tamil_body["suggested_delays"] == []
    assert (
        tamil_body["generated_message"]
        == "Hello, I'm sorry, but I'll be delayed because my bike has run out of fuel, "
        "and the nearest petrol station is quite far away. "
        "Thank you for your patience."
    )
    assert (
        tamil_body["spoken_prompt"]
        == "Your customer update is ready. Please review it before sending."
    )

    # Reproduction Tamil pothole case & required table via /api/customer/parse
    repro = client.post(
        "/api/customer/parse",
        json={
            "text": "இந்த மாதிரி ரோட்ல ஒரே பள்ளமா இருக்கு, அதனால நான் வர்றதுக்கு லேட் ஆகும்.",
            "platform": "General",
        },
    ).get_json()
    assert repro["delay_minutes"] is None
    assert repro["needs_clarification"] is False
    assert (
        repro["generated_message"]
        == "Hello, I'm sorry, but I'll be delayed because the road has several potholes. "
        "Thank you for your patience."
    )
    assert "5 minutes" not in repro["generated_message"]

    required_api_cases = [
        ("Road has many potholes, so I'll be late", "many potholes", False),
        ("My bike has no petrol and the petrol station is far away", "run out of fuel", False),
        ("Traffic is very heavy, I'll be late", "heavy traffic", False),
        ("My bike has a puncture", "puncture", False),
        ("I am stuck at a railway crossing", "railway crossing", False),
        ("I will be 10 minutes late", "10 minutes", True),
    ]
    for speech, expected_substr, should_have_eta in required_api_cases:
        resp = client.post("/api/customer/parse", json={"text": speech}).get_json()
        assert resp["needs_clarification"] is False
        assert expected_substr in resp["generated_message"].lower()
        assert "riding safely" not in resp["generated_message"].lower()
        if not should_have_eta:
            assert resp["delay_minutes"] is None
            assert "minute" not in resp["generated_message"].lower()
        else:
            assert resp["delay_minutes"] == 10


def test_two_customer_message_modes_api_and_data_separation(client):
    # 1. Auto-correct mode preserves meaning & polishes grammar/spelling without inventing ETA
    raw_typo = "im stuck becuase teh elevator is out of order so i am taking stairs!!"
    res_auto = client.post(
        "/api/customer/parse",
        json={"text": raw_typo, "selected_message_mode": "auto_correct"},
    )
    assert res_auto.status_code == 200
    auto_data = res_auto.get_json()
    assert auto_data["original_transcript"] == raw_typo
    assert auto_data["selected_message_mode"] == "auto_correct"
    assert auto_data["corrected_message"] is not None
    assert auto_data["final_message"] == auto_data["corrected_message"]
    assert auto_data["delay_minutes"] is None
    assert "minute" not in auto_data["final_message"].lower()
    assert "the elevator is out of order" in auto_data["final_message"].lower()
    assert "because" in auto_data["final_message"].lower()

    # 2. Original mode preserves exact transcript across Tamil, Tanglish, and English
    for sample in [
        "Traffic romba jasthi, 5 mins late!!",
        "இந்த மாதிரி ரோட்ல ஒரே பள்ளமா இருக்கு, அதனால நான் வர்றதுக்கு லேட் ஆகும்.",
        "im waiting outside gate #4, pls come!!",
    ]:
        res_orig = client.post(
            "/api/customer/parse",
            json={"text": sample, "selected_message_mode": "original"},
        )
        assert res_orig.status_code == 200
        orig_data = res_orig.get_json()
        assert orig_data["selected_message_mode"] == "original"
        assert orig_data["original_transcript"] == sample
        assert orig_data["corrected_message"] is None
        assert orig_data["final_message"] == sample
        assert orig_data["generated_message"] == sample
        assert orig_data["needs_clarification"] is False

    # 3. Approval sends the selected version, not the unselected version
    send_orig = client.post(
        "/api/customer/send",
        json={
            "original_transcript": raw_typo,
            "corrected_message": auto_data["corrected_message"],
            "selected_message_mode": "original",
            "final_message": auto_data["corrected_message"],  # Even if stale field passed, original mode sends original_transcript
            "user_confirmed": True,
        },
    )
    assert send_orig.status_code == 201
    sent_orig = send_orig.get_json()
    assert sent_orig["selected_message_mode"] == "original"
    assert sent_orig["original_transcript"] == raw_typo
    assert sent_orig["final_message"] == raw_typo
    assert sent_orig["generated_message"] == raw_typo

    # 4. Auto-correct send uses corrected/final message and keeps original_transcript separate
    send_auto = client.post(
        "/api/customer/send",
        json={
            "original_transcript": raw_typo,
            "corrected_message": auto_data["corrected_message"],
            "selected_message_mode": "auto_correct",
            "final_message": auto_data["corrected_message"],
            "user_confirmed": True,
        },
    )
    assert send_auto.status_code == 201
    sent_auto = send_auto.get_json()
    assert sent_auto["selected_message_mode"] == "auto_correct"
    assert sent_auto["original_transcript"] == raw_typo
    assert sent_auto["final_message"] == auto_data["corrected_message"]

    # 5. Invalid mode or empty transcript handled safely
    assert (
        client.post(
            "/api/customer/parse",
            json={"text": "Heavy traffic", "selected_message_mode": "unknown_mode"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/customer/parse",
            json={"text": "   ", "selected_message_mode": "original"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/customer/send",
            json={"original_transcript": "   ", "selected_message_mode": "original", "user_confirmed": True},
        ).status_code
        == 400
    )

    # Missing both reason and duration -> short clarification question + quick duration buttons
    res_missing = client.post("/api/customer/parse", json={"text": "Tell customer I am delayed."})
    assert res_missing.status_code == 200
    missing_body = res_missing.get_json()
    assert missing_body["delay_minutes"] is None
    assert missing_body["reason"] is None
    assert missing_body["needs_clarification"] is True
    assert (
        missing_body["clarification_question"]
        == "How many minutes should I tell the customer?"
    )
    assert missing_body["spoken_prompt"] == "How many minutes should I tell the customer?"
    assert missing_body["suggested_delays"] == [5, 10, 15, 20, 30]
    assert missing_body["generated_message"] is None

    # Unclear speech -> asks rider to repeat, no suggested delay chips forced
    res_unclear = client.post("/api/customer/parse", json={"text": "Hello check mic"})
    assert res_unclear.status_code == 200
    unclear_body = res_unclear.get_json()
    assert unclear_body["intent"] == "clarification_needed"
    assert unclear_body["needs_clarification"] is True
    assert unclear_body["suggested_delays"] == []
    assert "repeat" in unclear_body["clarification_question"].lower()
