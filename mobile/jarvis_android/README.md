# Jarvis AI — Flutter Android Companion App

This Flutter module builds an Android `.apk` companion app that connects to your desktop **Jarvis AI** (`dashboard/server.py`) over LAN/Wi-Fi.

## Features
- **PIN Login**: Connects using the 6-character PIN from **⚙ SETUP → REMOTE CONTROL** in Jarvis Desktop.
- **Live HUD Stream**: Real-time WebSocket (`/ws`) status, system logs, and assistant responses.
- **Remote Commands & Wake**: Send text commands (`POST /api/command`) or wake Jarvis (`POST /api/wake`).
- **File Transfer**: Upload files from your Android phone directly to Jarvis (`POST /api/upload`).

## Build the APK Locally

### Prerequisites
- [Flutter SDK](https://docs.flutter.dev/get-started/install) (`>= 3.3.0` Dart SDK)
- Android SDK & Java 17

### Build Steps
```bash
cd mobile/jarvis_android
flutter pub get
flutter build apk --release
```

The generated APK will be at:
`mobile/jarvis_android/build/app/outputs/flutter-apk/app-release.apk`

## Download Prebuilt APK via GitHub Actions
Push to `main` or trigger **Build Android APK (Flutter)** under the **Actions** tab on GitHub to download `jarvis-android-apk` (`app-release.apk`) without installing Flutter locally.
