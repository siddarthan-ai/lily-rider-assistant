# LILY — Voice-First Communication & Road Safety Assistant

> **Your Voice. Your Road. Your Safety.**  
> Built for the **Scaler × Flow Build for Bharat Round 2 Hackathon**.

LILY is a voice-first delivery-partner prototype designed for Indian riders (`General`, `Zepto`, `Swiggy`, `Zomato`, `Instamart`, `Flipkart`, `Rapido`) who speak English, Tamil, mixed Tamil-English (**Tanglish**), or other regional languages. It starts cleanly with **no `.env` file**, **zero API keys**, **SQLite persistence**, and **Docker Compose**.

---

## Core Modules

### Module A: Voice-Based Customer Updates
1. Rider parks safely and speaks via microphone (Tap-to-Speak or Press-and-Hold) or uses the fallback text input / quick chips.
2. Deterministic local command parser ([services/speech_commands.py](services/speech_commands.py)) extracts intent, detected language, delay duration (when stated), and reason/context without inventing missing ETAs. If both reason and delay duration are missing, LILY asks a short clarification question.
3. Rider chooses between two message preparation modes:
   - **Auto-correct & Professional** *(default)*: Cleans grammar/spelling and formats a polite customer update preserving the rider's exact reason and optional ETA.
   - **Send Original Words**: Preserves the rider's exact spoken/typed transcript unchanged (read-only preview) without rewriting or translating.
4. Rider reviews (and optionally edits in Auto-correct mode) the on-screen preview and explicitly taps **Send Message (Simulated)**.
5. **Simulated Delivery Only:** [services/message_service.py](services/message_service.py) uses `MockMessagingService` (`SIMULATED_LOCAL`) to record the update in SQLite for demonstration and log an in-app notification. **No real WhatsApp message or SMS is sent**, and LILY performs no automatic text-to-speech playback.

### Module B: Community Road Hazard Alerts
1. Rider reports a hazard by voice or form across 6 categories (`Fallen electric pole`, `Road blockage`, `Waterlogging`, `Accident`, `Road damage`, `Other hazards`).
2. Captures browser GPS when permission is granted or uses a manually entered landmark fallback (never fabricates coordinates).
3. Persists hazards in SQLite with configurable auto-expiry (default 4 hours).
4. Single-rider reports remain marked **Unverified (1 rider report)** until other riders tap **Confirm** (`Community corroborated`).
5. Displays active hazards on an interactive Leaflet/OpenStreetMap view with an automatic location/landmark hazard-list fallback when offline.

### Notifications & Demo Rider Dashboard
- **In-App Notifications:** Bell icon with unread count badge, category filters (`Nearby road hazard alerts`, `Customer delivery update status`, `Earnings summaries`, `Rider safety reminders`, `System notifications`), read/unread toggles, **Mark All as Read**, duplicate suppression, and SQLite persistence.
- **Simulated Shift Dashboard:** Home dashboard availability, earnings, order counts, distance, and fuel figures are clearly labeled **Simulated Demo** data until connected to a live delivery platform API.

---

## Safety & Reliability Principles

- **Stationary Use Only:** Designed strictly for parked use before interacting with voice or forms.
- **No Auto-Sending:** Customer updates require explicit rider confirmation (`user_confirmed: true`) before simulated recording.
- **No Fabricated Data:** Never invents GPS coordinates, delay durations, or unsupported claims.
- **Truthful Labels:** Simulated customer messages (`SIMULATED_LOCAL`), demo telemetry, and unverified hazard reports are explicitly labeled.
- **Zero API Keys Required:** Local rule-based command parsing, SQLite persistence, and simulated messaging work out of the box with no `.env` file or external AI keys.

---

## External Dependencies & Browser Speech Limitations

LILY requires **no paid API keys** and runs its backend, NLU parser, SQLite storage, and simulated delivery locally. The browser UI uses the following standard browser/public dependencies:

| Dependency | Purpose | Limitation / Offline Behavior |
|---|---|---|
| **Browser Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`)** | Live microphone voice-to-text across 24 selectable locales (`en-IN`, `ta-IN`, and 21 regional Indian locales) | Best supported in **Chrome / Edge**. In Chromium browsers, speech recognition uses the browser vendor's speech service and requires internet access plus a secure context (`http://localhost:5000` or `https://`). Recognition quality for regional Indic locales depends on browser/OS support (flagged in Settings). **Text input and sample chips always work offline.** |
| **Leaflet (`unpkg.com`) & OpenStreetMap Tiles (`tile.openstreetmap.org`)** | Interactive road hazard map pins and street background | Requires internet access to load Leaflet scripts and map tiles. When offline or blocked, LILY automatically switches to a **location-based hazard list fallback**. |
| **Google Fonts (`Inter`)** | UI web font | Requires internet on load; gracefully falls back to local system sans-serif fonts offline. |

---

## Project Structure

```text
lily/
├── app.py
├── config.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .gitignore
├── .dockerignore
├── README.md
├── database/
│   ├── __init__.py
│   ├── db.py
│   └── schema.sql
├── services/
│   ├── __init__.py
│   ├── expiry_service.py
│   ├── hazard_service.py
│   ├── location_service.py
│   ├── message_service.py
│   ├── notification_service.py
│   └── speech_commands.py
├── routes/
│   ├── __init__.py
│   ├── customer_routes.py
│   ├── dashboard_routes.py
│   ├── hazard_routes.py
│   └── notification_routes.py
├── templates/
│   └── index.html
├── static/
│   ├── assets/
│   │   └── lily-logo.svg
│   ├── css/
│   │   └── style.css
│   └── js/
│       ├── app.js
│       ├── customer.js
│       ├── hazards.js
│       ├── map.js
│       ├── notifications.js
│       └── voice.js
└── tests/
    ├── conftest.py
    ├── test_commands.py
    ├── test_customer.py
    ├── test_deployment_and_db.py
    ├── test_hazards.py
    ├── test_notifications.py
    └── test_ui_and_voice.py
```

---

## Fresh-Clone Quick Start

### 1. Clone the Repository

```bash
git clone <repository-url>
cd <repository-folder>
```

> **No `.env` file or API keys are required.** Optional variables and safe defaults are documented in [.env.example](.env.example).

### 2. Option A: Run With Docker Compose (Recommended)

Start the application directly from a fresh clone without creating `.env`:

```bash
docker compose up --build
```

Verify the application is running:

1. Open **`http://localhost:5000`** in **Chrome** or **Edge**.  
   *(Use `localhost` rather than `0.0.0.0` so browser microphone and geolocation permissions are allowed in a secure context.)*
2. Check health status at **`http://localhost:5000/api/health`** — expected JSON includes:
   - `"status": "ok"`
   - `"database": "connected"`
   - `"ai_mode": "local_rule_based"`
   - `"messaging_mode": "simulated_local"`
   - `"api_keys_required": false`
3. **Persistence check:** Record a simulated customer update or hazard report, then run:
   ```bash
   docker compose down
   docker compose up
   ```
   Reload `http://localhost:5000` and confirm your saved entries remain in the `lily_data` Docker volume (`/app/data/lily.db`).
4. *(macOS users)* If port `5000` is occupied by **AirPlay Receiver**, disable AirPlay Receiver in macOS System Settings or map a different host port in `docker-compose.yml`.

### 3. Option B: Run Locally (Python 3.11+)

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux / macOS:      source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

Open **`http://localhost:5000`** in Chrome or Edge (text fallback works in all browsers). SQLite initializes automatically at `./data/lily.db`.

---

## REST API Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service health, SQLite DB check, local/simulated mode metadata |
| `GET` | `/api/dashboard` | Summary metrics, active hazards, unread notifications, recent activity |
| `POST` | `/api/voice/parse` | General voice/text command routing (Customer Update vs Hazard Report) |
| `POST` | `/api/customer/parse` | Parse delay update & prepare `auto_correct` or `original` message preview |
| `POST` | `/api/customer/send` | Record explicitly confirmed (`user_confirmed: true`) **simulated** customer update |
| `GET` | `/api/hazards` | List active (or expired) hazard reports |
| `POST` | `/api/hazards/parse` | Parse spoken/typed hazard alert into category & landmark hint |
| `POST` | `/api/hazards` | Create hazard report in SQLite (`Unverified` by default) |
| `POST` | `/api/hazards/<id>/confirm` | Corroborate an active hazard report |
| `GET` | `/api/hazards/nearby` | Filter active hazards by GPS radius and/or landmark query |
| `GET` | `/api/history` | Chronological activity feed across updates and hazards |
| `GET` | `/api/notifications` | List persisted notifications (`category`, `unread_only` filters) |
| `POST` | `/api/notifications/sync-nearby` | Generate non-duplicate alerts for active hazards near the rider |
| `POST` | `/api/notifications/<id>/read` | Mark a single notification as read |
| `POST` | `/api/notifications/read-all` | Mark all unread notifications as read |

---

## Running Tests

From your activated local Python environment (no `.env` file or API keys needed):

```bash
python -m pytest -v
```
