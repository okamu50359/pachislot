# Pachislot Signal Android App

This is the first Android shell for the pachislot predictor.

The Python backend remains the prediction engine. It exports a compact JSON payload that the Android app reads from:

```text
app/src/main/assets/pachislot_payload.json
```

## Refresh app data

From the repository root:

```powershell
python -m pachislot_predictor export-app-payload --output android_app/app/src/main/assets/pachislot_payload.json
```

The app also has a `JSON更新` button. In the emulator it tries:

```text
http://10.0.2.2:8000/pachislot_payload.json
```

So a later backend/API can serve the same JSON without changing the app UI.

## Open in Android Studio

Open the `android_app` directory in Android Studio.

If Gradle is not available on PATH, Android Studio should still be able to sync the project using its managed Gradle environment. A fallback debug APK build script is also included:

```powershell
powershell -ExecutionPolicy Bypass -File android_app/tools/build_debug_apk.ps1
```

The fallback script uses the installed Android SDK build-tools directly.
