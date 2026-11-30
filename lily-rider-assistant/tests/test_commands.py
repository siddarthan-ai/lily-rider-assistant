"""Unit tests for English and Tanglish voice command parsing and delay extraction."""

from services.speech_commands import LocalRuleCommandParser


def test_parse_english_customer_delay():
    parser = LocalRuleCommandParser()
    result = parser.parse("Heavy traffic, five minutes.")
    assert result.intent == "customer_update"
    assert result.delay_minutes == 5
    assert result.reason == "heavy traffic"
    assert result.needs_clarification is False


def test_parse_tanglish_customer_commands():
    parser = LocalRuleCommandParser()

    r1 = parser.parse("Traffic romba jasthi, five minutes late.")
    assert r1.intent == "customer_update"
    assert r1.detected_language == "ta-en"
    assert r1.delay_minutes == 5
    assert r1.reason == "heavy traffic"

    r2 = parser.parse("Customer ku five minutes late nu sollu.")
    assert r2.intent == "customer_update"
    assert r2.detected_language == "ta-en"
    assert r2.delay_minutes == 5

    r3 = parser.parse("Traffic nala late aagum.")
    assert r3.intent == "customer_update"
    assert r3.detected_language == "ta-en"
    assert r3.delay_minutes is None
    assert r3.eta_known is False
    assert r3.reason == "heavy traffic"
    assert r3.needs_clarification is False

    # Natural Tanglish without ETA but clear reason (no fuel, pump far)
    r4 = parser.parse("Late aagum, vandi la petrol illa, petrol bunk romba dhoorama irukku.")
    assert r4.intent == "customer_update"
    assert r4.detected_language == "ta-en"
    assert r4.delay_minutes is None
    assert r4.reason == "my bike has run out of fuel"
    assert r4.additional_context == "the nearest petrol station is quite far away"
    assert r4.needs_clarification is False


def test_parse_natural_tamil_pothole_and_all_required_scenarios():
    parser = LocalRuleCommandParser()

    # Exact reproduction example from user prompt
    pothole_ta = "இந்த மாதிரி ரோட்ல ஒரே பள்ளமா இருக்கு, அதனால நான் வர்றதுக்கு லேட் ஆகும்."
    res_ta = parser.parse(pothole_ta, mode_hint="customer")
    assert res_ta.intent == "customer_update"
    assert res_ta.detected_language == "ta"
    assert res_ta.delay_minutes is None
    assert res_ta.eta_known is False
    assert res_ta.reason == "the road has several potholes"
    assert res_ta.needs_clarification is False

    # Required scenario table (both with and without mode_hint)
    cases = [
        ("Road has many potholes, so I'll be late", "the road has many potholes", None),
        ("My bike has no petrol and the petrol station is far away", "my bike has run out of fuel", None),
        ("Traffic is very heavy, I'll be late", "heavy traffic", None),
        ("My bike has a puncture", "my bike has a puncture", None),
        ("I am stuck at a railway crossing", "I am stuck at a railway crossing", None),
        ("I will be 10 minutes late", None, 10),
    ]
    for speech, expected_reason, expected_eta in cases:
        parsed = parser.parse(speech)
        assert parsed.intent == "customer_update", f"Wrong intent for: {speech}"
        assert parsed.reason == expected_reason, f"Wrong reason for: {speech}"
        assert parsed.delay_minutes == expected_eta, f"Wrong ETA for: {speech}"
        assert parsed.needs_clarification is False

    # Unrelated numbers must never invent an ETA
    no_fake_eta = parser.parse("Sector 5 main gate is closed, so I'll be late", mode_hint="customer")
    assert no_fake_eta.delay_minutes is None
    assert no_fake_eta.eta_known is False
    assert "sector 5" in (no_fake_eta.reason or "").lower()


def test_parse_natural_tamil_and_indian_language_explanations_without_eta():
    parser = LocalRuleCommandParser()

    # Exact Tamil fuel + far station example from specification
    tamil_text = (
        "நான் வரத்துக்கு லேட் ஆகும். என் வண்டியில் பெட்ரோல் இல்லை. "
        "பெட்ரோல் போடணும். பெட்ரோல் ஸ்டேஷன் ரொம்ப தூரமா இருக்கு."
    )
    t_res = parser.parse(tamil_text, mode_hint="customer")
    assert t_res.intent == "customer_update"
    assert t_res.detected_language == "ta"
    assert t_res.delay_minutes is None
    assert t_res.eta_known is False
    assert t_res.reason == "my bike has run out of fuel"
    assert t_res.additional_context == "the nearest petrol station is quite far away"
    assert t_res.needs_clarification is False

    # Hindi delay explanation without ETA
    hi_res = parser.parse("बाइक में पंक्चर हो गया है, आने में देर होगी।", mode_hint="customer")
    assert hi_res.intent == "customer_update"
    assert hi_res.detected_language == "hi"
    assert hi_res.delay_minutes is None
    assert hi_res.reason == "my bike has a flat tyre"
    assert hi_res.needs_clarification is False

    # Natural English explanation without ETA
    en_res = parser.parse("I will be delayed because there is a long queue at the petrol pump.", mode_hint="customer")
    assert en_res.intent == "customer_update"
    assert en_res.delay_minutes is None
    assert en_res.reason == "I need to stop for fuel"
    assert en_res.additional_context == "there is a long queue at the fuel station"
    assert en_res.needs_clarification is False


def test_parse_missing_delay_asks_clarification():
    parser = LocalRuleCommandParser()
    result = parser.parse("Tell customer I am delayed.")
    assert result.intent == "customer_update"
    assert result.delay_minutes is None
    assert result.needs_clarification is True
    assert result.clarification_question == "How many minutes should I tell the customer?"


def test_parse_customer_update_required_cases():
    parser = LocalRuleCommandParser()

    # 1. "Heavy traffic, five minutes late." -> No clarification
    c1 = parser.parse("Heavy traffic, five minutes late.", mode_hint="customer")
    assert c1.intent == "customer_update"
    assert c1.delay_minutes == 5
    assert c1.needs_clarification is False
    assert c1.clarification_question is None

    # 2. "Traffic romba jasthi, 5 minutes late." -> No clarification
    c2 = parser.parse("Traffic romba jasthi, 5 minutes late.", mode_hint="customer")
    assert c2.intent == "customer_update"
    assert c2.delay_minutes == 5
    assert c2.detected_language == "ta-en"
    assert c2.needs_clarification is False

    # 3. "Heavy traffic." -> Clear reason ("heavy traffic"), generates message without requiring ETA
    c3 = parser.parse("Heavy traffic.", mode_hint="customer")
    assert c3.intent == "customer_update"
    assert c3.delay_minutes is None
    assert c3.reason == "heavy traffic"
    assert c3.needs_clarification is False

    # 3b. Neither reason nor ETA ("Tell customer I am delayed.") -> asks clarification
    c3_missing = parser.parse("Tell customer I am delayed.", mode_hint="customer")
    assert c3_missing.intent == "customer_update"
    assert c3_missing.delay_minutes is None
    assert c3_missing.reason is None
    assert c3_missing.needs_clarification is True
    assert c3_missing.clarification_question == "How many minutes should I tell the customer?"

    # 4. "I will be late by 10 minutes." and "I will reach 10 minutes late." -> No clarification
    c4a = parser.parse("I will be late by 10 minutes.", mode_hint="customer")
    assert c4a.intent == "customer_update"
    assert c4a.delay_minutes == 10
    assert c4a.needs_clarification is False

    c4b = parser.parse("I will reach 10 minutes late.", mode_hint="customer")
    assert c4b.intent == "customer_update"
    assert c4b.delay_minutes == 10
    assert c4b.needs_clarification is False

    # 5. Empty or unclear speech -> Ask the rider to repeat
    c5_empty = parser.parse("   ", mode_hint="customer")
    assert c5_empty.intent == "clarification_needed"
    assert c5_empty.needs_clarification is True
    assert "repeat" in c5_empty.clarification_question.lower()

    c5_unclear = parser.parse("Hello check mic", mode_hint="customer")
    assert c5_unclear.intent == "clarification_needed"
    assert c5_unclear.needs_clarification is True
    assert "repeat" in c5_unclear.clarification_question.lower()

    # Numeric order ID before delay must not shadow the actual minute duration
    c6 = parser.parse("Order 123 delayed by 5 minutes", mode_hint="customer")
    assert c6.delay_minutes == 5


def test_parse_delay_variants_and_tanglish_numbers():
    parser = LocalRuleCommandParser()
    assert parser.parse("Delivery delay ten minutes.").delay_minutes == 10
    assert parser.parse("Customer ku paththu nimisham late.").delay_minutes == 10
    assert parser.parse("Heavy traffic half an hour delay").delay_minutes == 30
    assert parser.parse("Traffic 15 mins").delay_minutes == 15


def test_parse_hazard_english_and_tanglish():
    parser = LocalRuleCommandParser()

    h1 = parser.parse("Electric pole fallen here. Use another route.")
    assert h1.intent == "hazard_report"
    assert h1.hazard_category == "Fallen electric pole"

    h2 = parser.parse("Road blocked near Guindy flyover.")
    assert h2.intent == "hazard_report"
    assert h2.hazard_category == "Road blockage"
    assert h2.extracted_landmark == "Guindy flyover"

    h3 = parser.parse("Waterlogging on this road.")
    assert h3.intent == "hazard_report"
    assert h3.hazard_category == "Waterlogging"

    h4 = parser.parse("Inga accident nadanthirukku.")
    assert h4.intent == "hazard_report"
    assert h4.hazard_category == "Accident"
    assert h4.detected_language == "ta-en"

    h5 = parser.parse("Road la water irukku.")
    assert h5.intent == "hazard_report"
    assert h5.hazard_category == "Waterlogging"
    assert h5.detected_language == "ta-en"


def test_parse_ambiguous_or_empty_requests_clarification():
    parser = LocalRuleCommandParser()
    empty = parser.parse("   ")
    assert empty.intent == "clarification_needed"
    assert empty.needs_clarification is True

    unclear = parser.parse("Hello check mic")
    assert unclear.intent == "clarification_needed"
    assert unclear.needs_clarification is True
