# Installation Guide — Jarvis AI (Mark LVIII)

This guide covers installing and running **Jarvis AI** on **Windows**, **macOS**, and **Linux**, including the built-in **Cross-Platform Setup Wizard**.

---

## 1. Prerequisites

- **Python**: **3.11, 3.12, or 3.13** (3.12 recommended).
  > Note: Python 3.14+ is newer than the tested range and some binary wheels may not be available yet.
- **Git**: For cloning the repository.
- **Audio**: A working microphone and speakers/headphones for voice mode.
- **API Key (optional)**: A free [Google Gemini API key](https://aistudio.google.com/) for Gemini Live, or run completely locally with Ollama / LM Studio + Whisper + Piper.

---

## 2. Clone the Repository

```bash
git clone https://github.com/Muhammedsinanrp/JarvisAi.git
cd JarvisAi
```

---

## 3. Recommended: Create a Virtual Environment

### Windows (PowerShell)
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### macOS / Linux
```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

*(If `python3.12` is not your binary name, use `python3.11` or `python3.13`.)*

---

## 4. Install Dependencies

Run the cross-platform setup script:

```bash
python setup.py
```

What `setup.py` does automatically:
1. Checks your Python version (`3.11–3.13`).
2. Installs packages from `requirements.txt` filtered for **your OS only** (Windows-only packages like `pywin32`, `pycaw`, `pywinauto` are skipped on macOS/Linux).
3. Downloads Playwright **Chromium** and **Firefox** browsers for web automation.
4. Verifies `core/face_model.obj` and runs a cross-platform environment check (`core/setup_model.py`).

---

## 5. OS-Specific Setup & Permissions

### Windows (10 / 11)
- If `setup.py` warns that `pywin32` did not register correctly, run:
  ```powershell
  python -m pip install --force-reinstall pywin32
  python "$env:LOCALAPPDATA\Python\pythoncore-3.12-64\Scripts\pywin32_postinstall.py" -install
  ```
  *(Or click **REPAIR PYWIN32** inside the in-app Setup Wizard.)*

### macOS
Grant these permissions under **System Settings → Privacy & Security**:
- **Accessibility** — required to type, click, and control windows.
- **Screen Recording** — required for screen capture and vision.
- **Microphone** — required for voice input.

*(You can open this directly from the in-app Setup Wizard via **OPEN PRIVACY SETTINGS**.)*

### Linux
- **Display Server (X11 vs Wayland)**:
  - Full desktop control (typing, clicking, screenshots, window focus) works on **X11**.
  - On **Wayland**, the OS blocks synthetic input and screen capture across apps by design; voice, memory, web search, and app launching still work. Switch to an **Xorg** session at login if you need full desktop control.
- **Recommended System Tools** (install with your package manager):
  - **Kali Linux / Ubuntu / Debian**:
    ```bash
    sudo apt update
    sudo apt install -y git python3 python3-venv python3-pip \
      libportaudio2 libxcb-cursor0 libgl1 \
      xdotool wmctrl pulseaudio-utils brightnessctl xdg-utils
    ```
    > **Kali Linux tip:** Kali's default **Xfce** desktop uses **X11**, where full keyboard/mouse control, screenshots, and window management work out of the box. If Playwright reports missing browser shared libraries, run:
    > ```bash
    > python -m playwright install-deps
    > ```
  - **Fedora**:
    ```bash
    sudo dnf install xdotool wmctrl pulseaudio-utils brightnessctl xdg-utils
    ```
  - **Arch Linux**:
    ```bash
    sudo pacman -S xdotool wmctrl libpulse brightnessctl xdg-utils
    ```

---

## 6. Launch & In-App Setup Wizard

Start the assistant:

```bash
python main.py
```

On first launch, the **Cross-Platform Setup Wizard** opens automatically with 4 tabs:
1. **1. SYSTEM & OS** — Inspects Python, `core/face_model.obj`, and OS tools/permissions.
2. **2. PACKAGES** — Verifies `requirements.txt` packages and Playwright browsers, with one-click **INSTALL ALL MISSING**.
3. **3. LOCAL AI** — One-click install for optional offline components:
   - **Wake Word (`"Hey Jarvis"`)** (`openwakeword`)
   - **Local Speech Recognition** (`faster-whisper`)
   - **Local Neural Voice** (`piper-tts`)
   - Optional extras (`pandas`, `pydub`, `mediapipe`)
4. **4. API KEY & LAUNCH** — Enter your Gemini API key (stored locally in `config/api_keys.json`, which is gitignored) or choose **NO KEY — USE LOCAL MODEL**.

You can reopen the wizard anytime from **⚙ SETUP → 🛠 SYSTEM SETUP WIZARD** in the HUD.

---

## 7. Troubleshooting

- **`ModuleNotFoundError: No module named 'PyQt6'` when running `python main.py`**:
  Make sure you are using the same Python interpreter (or activated `.venv`) that you used to run `python setup.py`.
- **Playwright browser errors**:
  Run `python -m playwright install chromium firefox`.
- **Multiple Python versions on Windows**:
  Run explicitly with Python 3.12: `py -3.12 setup.py` and `py -3.12 main.py`.

---

## 8. Android APK Companion App (Flutter)

The repository includes a Flutter Android companion app in `mobile/jarvis_android/` that connects to Jarvis Desktop's Remote Control server (`dashboard/server.py`).

### Build APK Locally
Requires **Flutter SDK** (`>= 3.3.0` Dart), **Java 17**, and **Android SDK**:
```bash
cd mobile/jarvis_android
flutter pub get
flutter build apk --release
```
Output APK: `mobile/jarvis_android/build/app/outputs/flutter-apk/app-release.apk`.

### Build APK on GitHub Actions (No Local Flutter Required)
Open the **Actions** tab in your GitHub repository → **Build Android APK (Flutter)** → **Run workflow** (or push changes under `mobile/jarvis_android/`) to download `jarvis-android-apk`.

---

## 9. Linux AppImage (`JarvisAI-x86_64.AppImage`)

### Run Prebuilt AppImage (Ubuntu / Debian / Kali Linux)
Download `JarvisAI-x86_64.AppImage` from the **Releases** page (or **Actions → Build Linux AppImage**), then run:
```bash
chmod +x JarvisAI-x86_64.AppImage
./JarvisAI-x86_64.AppImage
```
*(If your distro does not have FUSE2 installed, run `./JarvisAI-x86_64.AppImage --appimage-extract-and-run` or `sudo apt install libfuse2`.)*

### Build the AppImage Locally on Linux
```bash
chmod +x packaging/appimage/build_appimage.sh
./packaging/appimage/build_appimage.sh
```
Output: `dist/JarvisAI-x86_64.AppImage`.
