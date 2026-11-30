"""Modular voice command parser supporting English, Tamil, Tanglish, and Indian languages.

Separates:
1. Speech transcription normalization & language detection
2. Intent understanding
3. Reason & additional context extraction
4. Optional ETA / delay duration extraction (never invented)
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Protocol, Tuple

NUMBER_WORDS: Dict[str, int] = {
    "one": 1,
    "oru": 1,
    "two": 2,
    "rendu": 2,
    "couple": 2,
    "three": 3,
    "moonu": 3,
    "four": 4,
    "naalu": 4,
    "five": 5,
    "anju": 5,
    "six": 6,
    "aaru": 6,
    "seven": 7,
    "ezhu": 7,
    "eight": 8,
    "ettu": 8,
    "nine": 9,
    "onbadhu": 9,
    "ten": 10,
    "paththu": 10,
    "pattu": 10,
    "eleven": 11,
    "twelve": 12,
    "fifteen": 15,
    "padhinanju": 15,
    "twenty": 20,
    "iruvadhu": 20,
    "twenty five": 25,
    "twenty-five": 25,
    "thirty": 30,
    "muppadhu": 30,
    "forty": 40,
    "forty five": 45,
    "forty-five": 45,
    "fifty": 50,
    "sixty": 60,
}

TANGLISH_MARKERS = {
    "ku",
    "nu",
    "sollu",
    "sollunga",
    "romba",
    "jasthi",
    "adhigam",
    "nala",
    "naala",
    "adhanaala",
    "athanala",
    "aagum",
    "aayiduchu",
    "aachu",
    "inga",
    "anga",
    "irukku",
    "nadanthirukku",
    "nadandhirukku",
    "vizhunthiduchu",
    "vizhundhuduchu",
    "thanni",
    "mazhai",
    "kambam",
    "vazhi",
    "panna",
    "illa",
    "illai",
    "sari",
    "la",
    "oru",
    "anju",
    "paththu",
    "arai",
    "mani",
    "konjam",
    "vandi",
    "bandi",
    "podanum",
    "dhooram",
    "dhoorama",
    "vara",
    "varathuku",
    "varrathuku",
    "pallam",
    "pallama",
}

HAZARD_CATEGORY_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    (
        "Fallen electric pole",
        (
            "electric pole",
            "power pole",
            "eb pole",
            "current pole",
            "pole fallen",
            "pole fell",
            "fallen pole",
            "live wire",
            "electric wire",
            "power line",
            "wire fallen",
            "transformer",
            "kambam",
            "current wire",
            "மின்கம்பம்",
        ),
    ),
    (
        "Waterlogging",
        (
            "waterlogging",
            "water logging",
            "waterlogged",
            "flood",
            "flooded",
            "water on road",
            "water on this road",
            "road la water",
            "water irukku",
            "thanni",
            "knee deep",
            "stagnant water",
            "rain water",
            "தண்ணீர் தேங்கி",
        ),
    ),
    (
        "Accident",
        (
            "accident",
            "crash",
            "collision",
            "collided",
            "injured",
            "ambulance",
            "nadanthirukku",
            "nadandhirukku",
            "idichiduchu",
            "vizhunthuttanga",
            "விபத்து",
        ),
    ),
    (
        "Road blockage",
        (
            "road blocked",
            "road block",
            "roadblock",
            "blocked",
            "blockage",
            "barricade",
            "road closed",
            "no entry",
            "tree fallen",
            "fallen tree",
            "maram vizhunthu",
            "protest",
            "block aayiduchu",
            "adachirukku",
            "use another route",
            "take another route",
            "பாதை அடைப்பு",
        ),
    ),
    (
        "Road damage",
        (
            "pothole",
            "pot hole",
            "road damage",
            "damaged road",
            "broken road",
            "sinkhole",
            "crater",
            "dug up",
            "road dug",
            "kuzhi",
            "sari illa",
            "road broken",
            "குழி",
            "பள்ளம்",
            "பள்ளமா",
        ),
    ),
]

GENERIC_HAZARD_TRIGGERS = (
    "hazard",
    "danger",
    "unsafe",
    "warning",
    "caution",
    "careful",
    "alert",
    "fire",
    "smoke",
    "oil spill",
    "another route",
)

CUSTOMER_TRIGGERS = (
    # English
    "customer",
    "late",
    "delay",
    "delayed",
    "running behind",
    "traffic",
    "stuck",
    "waiting",
    "eta",
    "reach",
    "reaching",
    "arriving",
    "arrive",
    "delivery",
    "order",
    "tell",
    "inform",
    "sorry",
    "apologize",
    "minutes",
    "minute",
    "mins",
    "min",
    "hour",
    "hours",
    "fuel",
    "petrol",
    "diesel",
    "gas",
    "puncture",
    "flat tyre",
    "flat tire",
    "tyre",
    "tire",
    "breakdown",
    "broke down",
    "restaurant",
    "hotel",
    "kitchen",
    "pickup",
    "preparing",
    "rain",
    "raining",
    "railway",
    "crossing",
    "gate",
    "security",
    "diversion",
    "signal",
    # Tanglish
    "sollu",
    "sollunga",
    "aagum",
    "aayiduchu",
    "aachu",
    "vara",
    "varathuku",
    "varrathuku",
    "vandi",
    "bandi",
    "podanum",
    "mazhai",
    "wait panna",
    "konjam",
    "adhanaala",
    "pallama",
    # Tamil script
    "லேட்",
    "தாமதம்",
    "தாமதமாக",
    "வரத்துக்கு",
    "வர்றதுக்கு",
    "வருவதற்கு",
    "வர",
    "வராது",
    "பெட்ரோல்",
    "எரிபொருள்",
    "வண்டி",
    "பைக்",
    "பஞ்சர்",
    "டயர்",
    "மழை",
    "டிராபிக்",
    "போக்குவரத்து",
    "நெரிசல்",
    "சிக்னல்",
    "ஹோட்டல்",
    "கடை",
    "ரெஸ்டாரண்ட்",
    "ஆர்டர்",
    "கஸ்டமர்",
    "வாடிக்கையாளர்",
    "சொல்லுங்க",
    "நேரம்",
    "ஆகும்",
    "நிமிடம்",
    "நிமிஷம்",
    "தூரமா",
    "பழுதாகி",
    "கேட்",
    "அதனால",
    "ரோட்ல",
    "பள்ளம்",
    "பள்ளமா",
    # Hindi / Devanagari & other major Indian script cues
    "लेट",
    "देर",
    "देरी",
    "ट्रैफिक",
    "जाम",
    "पेट्रोल",
    "ईंधन",
    "बाइक",
    "गाड़ी",
    "पंक्चर",
    "बारिश",
    "ऑर्डर",
    "कस्टमर",
    "ग्राहक",
    "मिनट",
    "లేట్",
    "ఆలస్యం",
    "ట్రాఫిక్",
    "పెట్రోల్",
    "ಲೇಟ್",
    "ತಡ",
    "ಟ್ರಾಫಿಕ್",
    "ಪೆಟ್ರೋಲ್",
    "വൈകും",
    "ട്രാഫിക്",
    "പെട്രോൾ",
    "দেরি",
    "ট্রাফিক",
    "পেট্রোল",
)

# Explicit framing indicating the rider is speaking about their own arrival / delay to the customer
PERSONAL_DELAY_FRAMING = (
    "i'll be late",
    "i will be late",
    "i am late",
    "i'm late",
    "be delayed",
    "i'll be delayed",
    "i am delayed",
    "running late",
    "will reach",
    "customer",
    "tell customer",
    "inform customer",
    "நான்",
    "லேட் ஆகும்",
    "வர்றதுக்கு",
    "வரத்துக்கு",
    "தாமதம்",
    "late aagum",
    "sollu",
    "sollunga",
    "देर होगी",
    "लेट हो",
)


@dataclass
class ParsedCommand:
    """Structured result of separated voice/text command understanding."""

    raw_text: str
    normalized_text: str
    intent: str
    detected_language: str
    confidence: float
    delay_minutes: Optional[int] = None
    eta_known: bool = False
    reason: Optional[str] = None
    additional_context: Optional[str] = None
    hazard_category: Optional[str] = None
    description: str = ""
    extracted_landmark: Optional[str] = None
    required_information: List[str] = field(default_factory=list)
    needs_clarification: bool = False
    clarification_question: Optional[str] = None
    parser_mode: str = "local_rule_based"

    def to_dict(self) -> dict:
        return asdict(self)


class CommandUnderstandingProvider(Protocol):
    """Adapter interface for pluggable local or future AI command parsers."""

    def parse(self, text: str, mode_hint: Optional[str] = None) -> ParsedCommand:
        """Parse a rider utterance into structured intent and entities."""
        ...


def detect_language(text: str) -> str:
    """Detect script/language category across Tamil, Indic scripts, Tanglish, and English."""
    if any("\u0B80" <= ch <= "\u0BFF" for ch in text):
        return "ta"
    if any("\u0900" <= ch <= "\u097F" for ch in text):
        return "hi"
    if any("\u0C00" <= ch <= "\u0C7F" for ch in text):
        return "te"
    if any("\u0C80" <= ch <= "\u0CFF" for ch in text):
        return "kn"
    if any("\u0D00" <= ch <= "\u0D7F" for ch in text):
        return "ml"
    if any("\u0980" <= ch <= "\u09FF" for ch in text):
        return "bn"
    if any("\u0A80" <= ch <= "\u0AFF" for ch in text):
        return "gu"
    if any("\u0A00" <= ch <= "\u0A7F" for ch in text):
        return "pa"
    if any("\u0B00" <= ch <= "\u0B7F" for ch in text):
        return "or"
    if any("\u0600" <= ch <= "\u06FF" for ch in text):
        return "ur"

    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if tokens.intersection(TANGLISH_MARKERS):
        return "ta-en"
    return "en"


def extract_delay_minutes(text: str) -> Optional[int]:
    """Optionally extract explicit delay duration; never invent from unrelated numbers."""
    lowered = text.lower()

    # Handle half hour / arai mani / Tamil & Hindi half-hour phrases
    if re.search(
        r"\b(half\s*(an\s*)?hour|half\s*hr|arai\s*mani)\b|அரை\s*மணி|आधा\s*घंटा",
        lowered,
    ):
        return 30

    # Handle hours like "1 hour", "2 hours", "oru mani neram"
    hour_digit_match = re.search(
        r"\b(\d+)\s*(?:hours?|hrs?)\b|(\d+)\s*(?:மணி\s*நேரம்|घंटे|घंटा)", lowered
    )
    if hour_digit_match:
        raw_h = hour_digit_match.group(1) or hour_digit_match.group(2)
        hours = int(raw_h)
        if 1 <= hours <= 5:
            return hours * 60
    if re.search(r"\b(?:1|one|oru)\s*(?:hour|hr|mani\s*neram)\b|ஒரு\s*மணி\s*நேரம்", lowered):
        return 60

    # 1. Explicit numeric minutes across English, Tanglish, Tamil, and Hindi
    explicit_digit_match = re.search(
        r"\b(\d{1,3})\s*-?\s*(?:minutes?|mins?|min|nimisham|nimidam|m)\b"
        r"|(\d{1,3})\s*(?:நிமிடம்|நிமிஷம்|मिनट)",
        lowered,
    )
    if explicit_digit_match:
        raw_m = explicit_digit_match.group(1) or explicit_digit_match.group(2)
        num = int(raw_m)
        if 1 <= num <= 180:
            return num

    # 2. Numeric value directly attached to late/delay (e.g., "10 late") or standalone number
    adjacent_digit_match = re.search(r"\b(\d{1,3})\s+(?:late|delay|delayed)\b", lowered)
    if adjacent_digit_match:
        num = int(adjacent_digit_match.group(1))
        if 1 <= num <= 180:
            return num

    if re.fullmatch(r"\s*\d{1,3}\s*", lowered):
        num = int(lowered.strip())
        if 1 <= num <= 180:
            return num

    # 3. Number words ONLY with an explicit time unit or immediately preceding late/delay
    for phrase in sorted(NUMBER_WORDS.keys(), key=len, reverse=True):
        has_unit = bool(
            re.search(
                rf"\b{re.escape(phrase)}\s*-?\s*(?:minutes?|mins?|min|nimisham|nimidam)\b",
                lowered,
            )
        )
        adjacent_late = bool(
            re.search(
                rf"\b{re.escape(phrase)}\s+(?:late|delay|delayed)\b",
                lowered,
            )
        )
        standalone_word = bool(re.fullmatch(rf"\s*{re.escape(phrase)}\s*", lowered))
        if has_unit or adjacent_late or standalone_word:
            return NUMBER_WORDS[phrase]

    return None


def _clean_english_clause(raw_clause: str) -> str:
    """Normalize a natural English reason clause without changing its meaning."""
    cleaned = raw_clause.strip(" .,!?")
    if not cleaned:
        return ""
    # Lowercase leading word unless it is the pronoun "I" or an acronym
    words = cleaned.split()
    if words and words[0] not in {"I", "I'm", "I'll", "NH", "OMR", "GST", "ECR"} and not words[0].isupper():
        words[0] = words[0][0].lower() + words[0][1:]
    return " ".join(words)


def extract_delay_reason_and_context(text: str) -> Tuple[Optional[str], Optional[str]]:
    """Extract the real delay reason and additional context faithfully from natural speech."""
    lowered = text.lower()

    # 1. Out of fuel / refueling
    fuel_words = (
        "petrol",
        "fuel",
        "diesel",
        "gas",
        "பெட்ரோல்",
        "எரிபொருள்",
        "पेट्रोल",
        "పెట్రోల్",
        "ಪೆಟ್ರೋಲ್",
        "പെട്രോൾ",
        "পেট্রোল",
    )
    if any(w in lowered for w in fuel_words):
        out_of_fuel_cues = (
            "out of fuel",
            "out of petrol",
            "ran out",
            "no petrol",
            "no fuel",
            "empty",
            "finished",
            "illa",
            "illai",
            "theernthu",
            "இல்லை",
            "தீர்ந்து",
            "खत्म",
            "नहीं",
            "అయిపోయింది",
            "ಖಾಲಿ",
            "ഇല്ല",
            "নেই",
        )
        if any(cue in lowered for cue in out_of_fuel_cues):
            reason = "my bike has run out of fuel"
        else:
            reason = "I need to stop for fuel"

        far_cues = (
            "far",
            "long way",
            "distance",
            "dhooram",
            "dhoorama",
            "தூரமா",
            "தூரத்தில்",
            "தூரம்",
            "दूर",
            "దూరం",
            "ದೂರ",
            "ദൂരെ",
        )
        queue_cues = ("queue", "line", "crowd", "rush", "கூட்டம்", "भीड़")
        context = None
        if any(cue in lowered for cue in far_cues):
            context = (
                "the nearest petrol station is quite far away"
                if any("\u0B80" <= ch <= "\u0BFF" for ch in text) or "romba" in lowered
                else "the petrol station is far away"
            )
        elif any(cue in lowered for cue in queue_cues):
            context = "there is a long queue at the fuel station"
        return reason, context

    # 2. Tyre puncture / flat tyre
    puncture_words = (
        "puncture",
        "flat tyre",
        "flat tire",
        "tyre",
        "tire",
        "air leak",
        "பஞ்சர்",
        "டயர்",
        "पंक्चर",
        "टायर",
        "పంక్చర్",
        "ಪಂಕ್ಚರ್",
        "പഞ്ചർ",
        "পাংচার",
    )
    if any(w in lowered for w in puncture_words):
        reason = "my bike has a puncture" if "puncture" in lowered else "my bike has a flat tyre"
        context = None
        if any(w in lowered for w in ("far", "dhooram", "தூரம்", "தூரமா", "दूर")):
            context = "the nearest repair shop is some distance away"
        elif any(w in lowered for w in ("fix", "repair", "shop", "சரி", "பார்க்க", "बनवा")):
            context = "I am getting it repaired"
        return reason, context

    # 3. Vehicle / bike breakdown
    breakdown_words = (
        "broke down",
        "breakdown",
        "bike issue",
        "vehicle issue",
        "engine",
        "not starting",
        "won't start",
        "wont start",
        "chain",
        "battery",
        "பழுதாகி",
        "ஸ்டார்ட் ஆகல",
        "ஓடல",
        "start aagala",
        "vandi problem",
        "गाड़ी खराब",
        "बाइक खराब",
    )
    if any(w in lowered for w in breakdown_words):
        reason = "my vehicle has a mechanical problem"
        context = (
            "I am getting it checked"
            if any(w in lowered for w in ("mechanic", "repair", "check", "சரி"))
            else None
        )
        return reason, context

    # 4. Potholes / poor road condition (English, Tamil, Tanglish, Hindi)
    pothole_words = (
        "pothole",
        "potholes",
        "pot hole",
        "pallam",
        "pallama",
        "kuzhi",
        "பள்ளம்",
        "பள்ளமா",
        "குழி",
        "गड्ढ",
    )
    bad_road_words = (
        "bad road",
        "damaged road",
        "broken road",
        "rough road",
        "road condition",
        "road sari illa",
        "road romba mosama",
        "ரோடு சரியில்லை",
        "ரோடு மோசமா",
        "सड़क खराब",
    )
    if any(w in lowered for w in pothole_words):
        if "many" in lowered:
            return "the road has many potholes", None
        return "the road has several potholes", None
    if any(w in lowered for w in bad_road_words):
        return "poor road conditions", None

    # 5. Railway crossing / road diversion / security gate
    if any(w in lowered for w in ("railway", "level crossing", "ரயில்வே கேட்", "फाटक")):
        if "stuck" in lowered:
            return "I am stuck at a railway crossing", None
        return "a closed railway crossing", None

    if any(w in lowered for w in ("diversion", "route change", "road closed", "detour", "வழி மாற்றம்", "रास्ता बंद")):
        return "a road diversion", None

    if any(w in lowered for w in ("security", "guard", "entry check", "verification", "செக்யூரிட்டி")):
        return "entry verification at the gate", None

    # 6. Heavy traffic / signal congestion
    traffic_words = (
        "heavy traffic",
        "traffic jam",
        "stuck in traffic",
        "traffic is very heavy",
        "traffic romba",
        "traffic jasthi",
        "traffic nala",
        "traffic naala",
        "traffic",
        "டிராபிக்",
        "போக்குவரத்து",
        "நெரிசல்",
        "ट्रैफिक",
        "जाम",
        "ట్రాఫిక్",
        "ಟ್ರಾಫಿಕ್",
        "ട്രാഫിക്",
        "ট্রাফিক",
    )
    if any(w in lowered for w in traffic_words):
        context = (
            "traffic is moving slowly at the junction"
            if any(w in lowered for w in ("signal", "junction", "flyover", "highway", "சிக்னல்"))
            else None
        )
        return "heavy traffic", context

    if any(w in lowered for w in ("signal", "சிக்னல்", "सिग्नल")):
        return "waiting at a long traffic signal", None

    # 7. Rain / waterlogging
    if any(
        w in lowered
        for w in (
            "waterlogging",
            "water logging",
            "flooded",
            "water on road",
            "தண்ணீர்",
            "வெள்ளம்",
            "thanni",
        )
    ):
        return "heavy rain and waterlogging", None

    if any(
        w in lowered
        for w in ("heavy rain", "raining", "rain", "மழை", "mazhai", "बारिश", "వర్షం", "ಮಳೆ", "മഴ", "বৃষ্টি")
    ):
        return "heavy rain", None

    # 8. Pickup / restaurant / store delay
    if any(
        w in lowered
        for w in (
            "restaurant",
            "hotel",
            "kitchen",
            "pickup",
            "store",
            "shop",
            "order not ready",
            "preparing",
            "packing",
            "billing",
            "ஹோட்டல்",
            "கடை",
            "ரெஸ்டாரண்ட்",
            "தயாராக",
            "रेस्टोरेंट",
            "ऑर्डर तैयार",
        )
    ):
        return "the order is still being prepared at the pickup location", None

    # 9. Natural English clause extraction:
    #    a) "<reason>, so I'll be late / delayed"
    so_clause_match = re.match(
        r"^\s*([^.?!]{5,110}?)\s*,?\s*\bso\b\s+(?:i'?ll|i\s+will|i\s+am|i'?m|it\s+will|there)\b",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if so_clause_match:
        candidate = _clean_english_clause(so_clause_match.group(1))
        if candidate and not re.search(r"[^\x00-\x7F]", candidate):
            return candidate, None

    #    b) "I'll be late because / due to / since <reason>"
    because_match = re.search(
        r"\b(?:because|due to|since|as)\s+([^.?!]{5,110})",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if because_match:
        candidate = _clean_english_clause(because_match.group(1))
        if (
            candidate
            and not re.search(r"[^\x00-\x7F]", candidate)
            and not re.fullmatch(
                r"(?:of\s+)?\d+\s*(?:minutes?|mins?|min|hours?|hrs?)",
                candidate,
                flags=re.IGNORECASE,
            )
        ):
            return candidate, None

    return None, None


def extract_general_english_explanation(text: str) -> Optional[str]:
    """Extract a general multi-word English explanation when no structured clause matched."""
    cleaned = " ".join(text.strip().split())
    if not cleaned or re.search(r"[^\x00-\x7F]", cleaned):
        return None
    words = re.findall(r"[a-zA-Z0-9']+", cleaned)
    if len(words) < 4:
        return None
    # Do not treat bare delay announcements with no reason ("Tell customer I am delayed") as explanations
    generic_only = {
        "tell", "inform", "customer", "i", "am", "im", "i'm", "ill", "i'll",
        "will", "be", "late", "delay", "delayed", "running", "behind", "sorry",
        "for", "the", "a", "an", "to", "delivery", "order", "please",
    }
    meaningful_words = [w for w in words if w.lower() not in generic_only]
    if len(meaningful_words) < 2:
        return None
    return _clean_english_clause(cleaned)


def extract_reason(text: str) -> Optional[str]:
    """Backward-compatible wrapper returning the extracted delay reason string."""
    reason, _ = extract_delay_reason_and_context(text)
    return reason


def detect_hazard_category(text: str) -> Optional[str]:
    """Match utterance against the six supported road hazard categories."""
    lowered = text.lower()
    for category, keywords in HAZARD_CATEGORY_RULES:
        if any(kw in lowered for kw in keywords):
            return category
    if any(trigger in lowered for trigger in GENERIC_HAZARD_TRIGGERS):
        return "Other hazards"
    return None


def extract_landmark_hint(text: str) -> Optional[str]:
    """Extract an optional 'near X' / 'at X' landmark phrase if spoken."""
    match = re.search(
        r"\b(?:near|at|opposite|opp|beside|outside|in front of)\s+([a-zA-Z0-9\s\-]{3,45})",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        landmark = match.group(1).strip(" .,!?")
        if landmark and landmark.lower() not in {"this road", "here", "road"}:
            return landmark
    return None


def understand_intent(
    text: str,
    mode_hint: Optional[str],
    delay_minutes: Optional[int],
    reason: Optional[str],
    hazard_category: Optional[str],
) -> Tuple[str, float]:
    """Separate intent classification from entity extraction."""
    lowered = text.lower()
    tokens = set(re.findall(r"[a-zA-Z]+", lowered))

    customer_score = sum(1 for kw in CUSTOMER_TRIGGERS if kw in lowered or kw in tokens)
    has_personal_delay_framing = any(p in lowered for p in PERSONAL_DELAY_FRAMING)
    if has_personal_delay_framing:
        customer_score += 3
    if delay_minutes is not None:
        customer_score += 2
    if reason is not None and (hazard_category is None or customer_score > 0):
        customer_score += 3

    hazard_score = 3 if hazard_category is not None else 0

    if mode_hint == "customer":
        if hazard_score > 0 and reason is None and delay_minutes is None and not has_personal_delay_framing:
            return "hazard_report", 0.85
        if customer_score > 0 or reason is not None:
            return "customer_update", 0.92 if (delay_minutes is not None or reason is not None) else 0.72
        return "clarification_needed", 0.2

    if mode_hint == "hazard":
        return ("hazard_report", 0.9 if hazard_score > 0 else 0.75)

    # Global Voice Assistant routing: personal delay framing wins over passive hazard nouns
    if has_personal_delay_framing and customer_score >= hazard_score:
        return "customer_update", 0.92
    if hazard_score > customer_score and hazard_category is not None:
        return "hazard_report", 0.9
    if customer_score > 0:
        return "customer_update", 0.92 if (delay_minutes is not None or reason is not None) else 0.72
    return "clarification_needed", 0.25


class LocalRuleCommandParser:
    """Offline, deterministic command parser separating intent, reason, and optional ETA."""

    def parse(self, text: str, mode_hint: Optional[str] = None) -> ParsedCommand:
        cleaned = " ".join((text or "").strip().split())
        if not cleaned:
            return ParsedCommand(
                raw_text=text or "",
                normalized_text="",
                intent="clarification_needed",
                detected_language="en",
                confidence=0.0,
                description="",
                required_information=["voice_or_text_command"],
                needs_clarification=True,
                clarification_question="I could not hear your message clearly. Please repeat your command while stationary.",
            )

        language = detect_language(cleaned)
        delay_minutes = extract_delay_minutes(cleaned)
        reason, additional_context = extract_delay_reason_and_context(cleaned)
        if reason is None and mode_hint == "customer":
            reason = extract_general_english_explanation(cleaned)
        hazard_category = detect_hazard_category(cleaned)
        landmark_hint = extract_landmark_hint(cleaned)

        intent, confidence = understand_intent(
            text=cleaned,
            mode_hint=mode_hint,
            delay_minutes=delay_minutes,
            reason=reason,
            hazard_category=hazard_category,
        )

        if intent == "clarification_needed":
            question = (
                "I could not hear a clear delay update. Please repeat what happened "
                "(for example: why you are delayed or how many minutes)."
                if mode_hint == "customer"
                else (
                    "I could not tell if this is a customer delay update or a road hazard alert. "
                    "Please repeat clearly while stationary."
                )
            )
            return ParsedCommand(
                raw_text=text,
                normalized_text=cleaned,
                intent="clarification_needed",
                detected_language=language,
                confidence=confidence,
                description=cleaned,
                required_information=["clear_intent"],
                needs_clarification=True,
                clarification_question=question,
            )

        if intent == "customer_update":
            required: List[str] = []
            needs_clarification = False
            clarification_question = None

            # Ask for clarification ONLY when BOTH reason and ETA are missing
            if delay_minutes is None and reason is None:
                required.append("delay_minutes")
                needs_clarification = True
                clarification_question = "How many minutes should I tell the customer?"

            return ParsedCommand(
                raw_text=text,
                normalized_text=cleaned,
                intent="customer_update",
                detected_language=language,
                confidence=confidence,
                delay_minutes=delay_minutes,
                eta_known=delay_minutes is not None,
                reason=reason,
                additional_context=additional_context,
                description=cleaned,
                required_information=required,
                needs_clarification=needs_clarification,
                clarification_question=clarification_question,
            )

        # intent == "hazard_report"
        required_hazard_info: List[str] = []
        if not landmark_hint:
            required_hazard_info.append("gps_or_landmark")

        return ParsedCommand(
            raw_text=text,
            normalized_text=cleaned,
            intent="hazard_report",
            detected_language=language,
            confidence=confidence,
            hazard_category=hazard_category or "Other hazards",
            description=cleaned,
            extracted_landmark=landmark_hint,
            required_information=required_hazard_info,
            needs_clarification=False,
            clarification_question=None,
        )


class OptionalAIProviderAdapter:
    """Extensible adapter for future LLM providers; falls back to local rules without keys."""

    def __init__(self, provider_name: str = "local", api_key: str = "") -> None:
        self.provider_name = provider_name
        self.api_key = api_key
        self._local_parser = LocalRuleCommandParser()

    def parse(self, text: str, mode_hint: Optional[str] = None) -> ParsedCommand:
        return self._local_parser.parse(text, mode_hint=mode_hint)


def get_command_parser(
    provider_name: str = "local", api_key: str = ""
) -> CommandUnderstandingProvider:
    """Factory returning the configured command parser."""
    if provider_name == "local" or not api_key:
        return LocalRuleCommandParser()
    return OptionalAIProviderAdapter(provider_name=provider_name, api_key=api_key)
