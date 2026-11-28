# CommCoach

A native Android app that listens and saves audio, plus a small server that stores it. No analysis yet.

- `android/` – the app (Kotlin, Jetpack Compose). Android 8.0 or newer.
- `server/` – FastAPI server that stores profiles, listening sessions and audio chunks.

The app is not a website or a wrapper around one. It records with Android's own audio APIs.

## 1. Run the server

From the `commcoach` folder, with Python 3.11 or 3.12:

    python3.11 -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    uvicorn server.main:app --reload

Check that http://localhost:8000/api/health shows `{"status":"ok"}`. The server has no web page.

If you ran the earlier web version in the same folder, delete `data/commcoach.db` first, because the tables changed.

## 2. Build and run the app

1. Install Android Studio (on a Mac with Apple Silicon, choose the Apple chip download).
2. **Open** the `commcoach/android` folder, not `commcoach`.
3. Wait for Gradle sync. Accept the prompt to install Android SDK 36 if it appears.
4. Choose an emulator or a plugged-in phone and press **Run**.

If sync complains about the Java version, set Settings → Build, Execution, Deployment → Build Tools → Gradle → Gradle JDK to 17 or 21.
If Android Studio offers library or plugin upgrades, skip them until the first build works.

To get an APK file: **Build → Build APK(s)** in Android Studio (the menu name varies a little by version),
or run `./gradlew assembleDebug` after the first sync. It is written to `app/build/outputs/apk/debug/`.

## 3. Connect the app to the server

Enter the address on the app's setup screen (later: **Goals**), then tap **Check connection**.

| Where the app runs | Server address | Extra step |
|---|---|---|
| Emulator | `http://10.0.2.2:8000` (default) | none |
| Phone on USB (simplest) | `http://127.0.0.1:8000` | `adb reverse tcp:8000 tcp:8000` |
| Phone on the same Wi-Fi | `http://<computer's IP>:8000` | start uvicorn with `--host 0.0.0.0` |
| Phone anywhere | the `https://` tunnel address | `cloudflared tunnel --url http://localhost:8000` |

- On a Mac, `adb` is usually at `~/Library/Android/sdk/platform-tools/adb`. Run the reverse command again after reconnecting the phone.
- Uploads wait until Android reports a network, so leave Wi-Fi or mobile data on.
- Plain `http://` works only in debug builds. Release builds need `https://`.
- **Security:** the server has no login. With `--host 0.0.0.0` or a tunnel, anyone who can reach it can send it data, and
  over plain `http://` others on the network may be able to read what you send. Don't use either on shared college or public Wi-Fi,
  and don't leave a tunnel running.

## 4. Test on a real phone

1. Choose goals, tick consent, tap **Continue**.
2. Tap **Start listening** and allow the microphone. A notification with a **Stop** button appears.
3. Lock the phone and talk for at least a minute. Unlock it and stop from the notification.
4. The history row should reach **uploaded**.
5. Stop the server, record again, then restart it and tap **Retry now**. The waiting recording should upload.
6. During another recording, swipe the app away from recent apps and check that the notification stays and audio is still saved.
7. Play a recording back:

       python -m server.export                 # lists session ids
       python -m server.export 1 session1.aac

## Tests

    cd android
    ./gradlew testDebugUnitTest

These cover the audio framing, chunking, on-disk queue, upload retries and text formatting.
They do not cover the microphone, the recording service, background scheduling, the screens or the server.

## How it works

- **Recording:** a foreground service reads the microphone and encodes 16 kHz mono AAC (32 kbit/s, roughly 15 MB per hour).
  It keeps going with the screen off or another app open.
- **Chunks:** about 10 seconds each. Each AAC frame has an ADTS header, so joining chunks in `seq` order gives a playable `.aac` file.
- **Offline:** chunks are saved on the phone first and deleted only after the server accepts them. WorkManager retries
  after the app is closed or the phone restarts. A chunk the server refuses as invalid (400, 413, 422) is kept on the phone and not retried.
  Android may delay background uploads to save battery.
- **Goals and advice:** edit `server/intentions.py`. The app fetches the list when you open **Goals**. It carries a built-in
  copy (`data/Catalog.kt`) for a first run with no server.

## Limits

- If Android kills the app or the phone loses power, the chunk still being recorded (up to about 10 seconds) is lost.
- Android does not let ordinary apps record phone call audio. Expect silence while another app or a call has the microphone.
- Some phone makers stop background apps aggressively. If recording stops with the screen off, set the app's battery use to **Unrestricted**.
- Recording can only be started while the app is on screen.
- Audio is not encrypted, either on the phone (app-private storage, excluded from backup) or in the server database.
  Uninstalling the app deletes anything not yet uploaded.
- Only `python-multipart` was updated from the original pinned versions (older releases have known security flaws).
  Update FastAPI and its Starlette dependency too before putting the server on the public internet.

## Moving to Azure or AWS

All storage goes through SQLAlchemy, so only the connection string changes:

    pip install "psycopg[binary]"
    export DATABASE_URL="postgresql+psycopg://user:password@host:5432/dbname"

Tables are created on startup. Audio chunks are binary columns; a later step can move them to Blob Storage or S3.
Put the server behind HTTPS and add real authentication.

## Data model

- `profiles` – one per app install: goals, optional custom goal, consent time.
- `listening_sessions` – one per start/stop, identified by an id the phone chooses so retries don't create duplicates.
- `audio_chunks` – ordered by `seq` within a session.
