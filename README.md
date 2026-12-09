# 📱 Agentic Inbox-to-Task Organizer

A full-stack mobile application combining a **React Native (Expo)** phone app (`mobile/`) and a **Python FastAPI + SQLite** backend (`backend/`) powered by the **Google Gemini API (`google-genai`, `gemini-2.5-flash`)** and the **Gmail REST API (OAuth 2.0, `gmail.readonly`)**.

---

## Architecture

```text
.
├── backend/                  # FastAPI + SQLite + Gemini Agentic AI server
│   ├── main.py               # REST API (/api/triage, /api/tasks, /health) + CORS
│   ├── agent.py              # Gemini tool-calling loop + Gmail REST fetcher
│   ├── database.py           # SQLite tasks.db storage, deduplication & urgency logic
│   ├── sample_inbox.json     # 5 realistic sample emails (3 actionable, 2 promo/FYI)
│   ├── requirements.txt      # FastAPI, uvicorn, google-genai, httpx, python-dotenv
│   └── .env.example          # GEMINI_API_KEY=
├── mobile/                   # React Native (Expo) phone app
│   ├── App.tsx               # 3-screen mobile state navigator
│   ├── app.json              # Expo config (scheme, Android/iOS IDs, notifications plugin)
│   ├── .env.example          # EXPO_PUBLIC_API_URL and Google OAuth Client IDs
│   └── src/
│       ├── api.ts            # FastAPI HTTP client
│       ├── config.ts         # Loads mobile/.env configuration
│       ├── notifications.ts  # expo-notifications local urgent push alerts
│       ├── types.ts          # Shared TypeScript interfaces
│       └── screens/
│           ├── ConnectScreen.tsx     # Screen 1: Connect Gmail (OAuth) / Try Demo Mode
│           ├── ProcessingScreen.tsx  # Screen 2: Live AI triage steps + push trigger
│           └── DashboardScreen.tsx   # Screen 3: Red urgent banners, tasks & +Add modal
└── README.md
```

---

## 1. Run the FastAPI Backend (`backend/`)

1. **Install Python dependencies:**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **Configure `GEMINI_API_KEY`:**
   ```bash
   cp .env.example .env
   ```
   Edit `backend/.env` and add your API key from [Google AI Studio](https://aistudio.google.com/):
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
   *(If `GEMINI_API_KEY` is omitted, Demo Mode falls back to an offline preview using the same SQLite pipeline.)*

3. **Start the FastAPI server:**
   ```bash
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
   > Using `--host 0.0.0.0` lets physical phones on your Wi-Fi network connect to your PC's backend.

---

## 2. Run the Expo Mobile App (`mobile/`) on Your Phone

> **Prerequisite:** Expo SDK 58 requires **Node.js `>= 22.13.0` LTS** (`node --version`). If your PC has an older Node version (e.g., Node 18), upgrade via `winget install OpenJS.NodeJS.LTS` or [nodejs.org](https://nodejs.org/) before running Expo.

1. **Install Node dependencies:**
   ```bash
   cd mobile
   npm install
   ```

2. **Configure `mobile/.env`:**
   ```bash
   cp .env.example .env
   ```
   Find your computer's local Wi-Fi IPv4 address (`ipconfig` on Windows, `ifconfig` on macOS/Linux) and set `EXPO_PUBLIC_API_URL` in `mobile/.env`:
   ```env
   EXPO_PUBLIC_API_URL=http://192.168.1.25:8000
   ```
   *(For Android Emulator use `http://10.0.2.2:8000`; for iOS Simulator/Web on the same PC use `http://localhost:8000`. You can also edit the Backend URL directly on the home card in the app.)*

3. **Start Expo & scan with Expo Go:**
   ```bash
   npx expo start
   ```
   - Install **Expo Go** on your Android (Play Store) or iOS (App Store) device.
   - Ensure your phone and PC are on the **same Wi-Fi network**.
   - Scan the terminal QR code with Expo Go (Android) or the Camera app (iOS).
   - Tap **"Try Demo Mode"** on Screen 1 to test the complete 3-screen flow and receive a local urgent task push notification immediately!

---

## 3. Configure Google Cloud OAuth 2.0 for Live Gmail Login

To enable **"Connect Gmail"** on your phone via `expo-auth-session`:

1. **Enable the Gmail API:**
   - Open [Google Cloud Console](https://console.cloud.google.com/) and select/create a project.
   - Go to **APIs & Services -> Library**, search for **Gmail API**, and click **Enable**.

2. **Configure the OAuth Consent Screen:**
   - Go to **APIs & Services -> OAuth consent screen** (or **Google Auth Platform -> Audience**).
   - Choose **External**, fill in app name & support email, and add scope:
     `https://www.googleapis.com/auth/gmail.readonly`
   - Under **Test users**, add the Gmail address(es) you will test with.

3. **Create OAuth Client IDs:**
   - Go to **APIs & Services -> Credentials -> + CREATE CREDENTIALS -> OAuth client ID**.
   - **Web Client ID** (used by Expo Go / auth proxy / web):
     - Application type: **Web application**.
     - Add authorized redirect URI: `https://auth.expo.io/@your-expo-username/agentic-inbox-organizer` (or `http://localhost:8081` for Expo Web testing).
   - **Android Client ID** (used for standalone Android builds / dev client):
     - Application type: **Android**.
     - Package name: `com.agentic.inboxorganizer` (matches `mobile/app.json`).
     - Add your debug/release SHA-1 fingerprint.
   - *(Optional)* **iOS Client ID** with bundle ID `com.agentic.inboxorganizer`.

4. **Paste Client IDs into `mobile/.env`:**
   ```env
   EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID=your_web_client_id.apps.googleusercontent.com
   EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID=your_android_client_id.apps.googleusercontent.com
   EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID=
   ```
   Restart `npx expo start -c` so Expo picks up the updated `.env`.

---

## API Endpoints Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Health check and Gemini configuration status |
| `POST` | `/api/triage` | Runs Gemini triage (`{"demo_mode": true}` or `{"access_token": "..."}`) |
| `GET` | `/api/tasks` | Lists all SQLite tasks sorted by urgency and deadline |
| `PATCH` | `/api/tasks/{task_id}` | Toggles `Pending` / `Completed` status |
| `POST` | `/api/tasks` | Creates a manual task from the mobile app |
| `DELETE` | `/api/tasks` | Clears SQLite tasks (for resetting Demo Mode) |

---

## 4. Flutter Android App (`flutter_app/`) & Free Cloud APK Build

If you prefer a standalone native Android `.apk` without Expo Go:

### Build the `.apk` for Free via GitHub Actions
1. Push this repository to GitHub (on `main` or `master`, or trigger manually under **Actions -> Build Android APK -> Run workflow**).
2. The workflow [`.github/workflows/build-apk.yml`](.github/workflows/build-apk.yml) sets up Java 17 and Flutter, runs `flutter pub get`, `flutter analyze`, and `flutter build apk --release` inside `flutter_app/`.
3. Download **`Agentic-Inbox-Organizer-APK`** from the completed workflow run's **Artifacts** section and install `app-release.apk` on your Android phone.

### Deploy `backend/` on Render.com (Free Tier)
1. Create a new **Web Service** on [Render.com](https://render.com/) pointing to your GitHub repo.
2. Set **Root Directory** to `backend`.
3. Set **Build Command** to `pip install -r requirements.txt`.
4. Set **Start Command** to:
   ```bash
   uvicorn main:app --host 0.0.0.0 --port $PORT
   ```
5. Add environment variable `GEMINI_API_KEY` in Render's **Environment** settings.
6. Copy your Render URL (e.g., `https://your-app.onrender.com`) and either set `apiBaseUrl` in `flutter_app/lib/config.dart` or tap **Backend -> Edit** right on the Flutter home screen.

### Live Gmail OAuth on Android APK (`google_sign_in`)
1. In Google Cloud Console -> **Credentials -> Create OAuth client ID -> Android**:
   - Package name: **`com.agentic.inboxorganizer`**
   - SHA-1 signing certificate fingerprint (for CI debug-signed release APKs, or your release keystore SHA-1).
2. Ensure **Gmail API** is enabled and `https://www.googleapis.com/auth/gmail.readonly` is in your OAuth consent screen scopes + your Gmail is listed under **Test users**.

---

> *Note: The workspace root also contains an earlier standalone Streamlit prototype (`app.py`, `gmail_auth.py`, `tools.py`).*
