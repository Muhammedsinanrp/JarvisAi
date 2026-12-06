"""
core/setup_model.py — unified cross-platform setup & installation model.

Pure Python (no Qt imports), usable from both the in-app GUI Setup Wizard
(`gui/setup_wizard.py`) and CLI tooling (`setup.py`) on Windows, macOS, and
Linux. Inspects OS tools/permissions, Python runtime, `requirements.txt`
packages, Playwright browsers, core assets, optional local AI models, and API
key configuration, and executes install/repair actions with streaming log
callbacks.
"""
from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

BASE_DIR = Path(__file__).resolve().parent.parent
MIN_PY = (3, 11)
MAX_PY = (3, 13)

OS_LABELS = {
    "windows": "Windows",
    "mac": "macOS",
    "linux": "Linux",
}

_PLATFORM_TO_OS_KEY = {
    "windows": "windows",
    "darwin": "mac",
    "linux": "linux",
}

_SYS_PLATFORM_MAP = {
    "windows": "win32",
    "mac": "darwin",
    "linux": "linux",
}

# Optional packages that are intentionally omitted from default requirements.txt.
OPTIONAL_PACKAGES: tuple[dict, ...] = (
    {
        "id": "wake_word",
        "title": "Wake Word ('Hey Jarvis')",
        "module": "openwakeword",
        "pip": "openwakeword",
        "detail": "Offline wake-word detection (~15 MB ONNX models).",
        "action_id": "install_wake_word",
    },
    {
        "id": "faster_whisper",
        "title": "Local Speech Recognition (faster-whisper)",
        "module": "faster_whisper",
        "pip": "faster-whisper",
        "detail": "Offline multilingual CPU/GPU Whisper transcription (~150 MB+).",
        "action_id": "install_pip:faster-whisper",
    },
    {
        "id": "piper_tts",
        "title": "Local Neural Voice (piper-tts)",
        "module": "piper",
        "pip": "piper-tts",
        "detail": "Fast offline neural TTS in ~50 languages (~60 MB per voice).",
        "action_id": "install_pip:piper-tts",
    },
    {
        "id": "pandas",
        "title": "Spreadsheet & CSV Analysis (pandas)",
        "module": "pandas",
        "pip": "pandas",
        "detail": "Enables advanced CSV/Excel table processing in file_processor.",
        "action_id": "install_pip:pandas",
    },
    {
        "id": "pydub",
        "title": "Audio Conversion (pydub)",
        "module": "pydub",
        "pip": "pydub",
        "detail": "Audio metadata & format conversion (pairs with ffmpeg on PATH).",
        "action_id": "install_pip:pydub",
    },
    {
        "id": "mediapipe",
        "title": "Body & Pose Tracking (mediapipe)",
        "module": "mediapipe",
        "pip": "mediapipe",
        "detail": "Optional body tracking used by the Push-up Counter plugin.",
        "action_id": "install_pip:mediapipe",
    },
)

# Linux native CLI tools checked for full OS integration.
_LINUX_TOOLS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("xdotool", "wmctrl"), "Window Focus (xdotool / wmctrl)", "Focus already-running X11 windows"),
    (("pactl",), "Audio Volume (pactl)", "Control system volume on PulseAudio / PipeWire"),
    (("brightnessctl",), "Screen Brightness (brightnessctl)", "Adjust laptop display brightness"),
    (("xdg-open",), "URL & File Launcher (xdg-open)", "Open web links and local files"),
    (("systemd-run", "at"), "Scheduled Reminders (systemd-run / at)", "Run timed background reminders"),
)


@dataclass
class CheckItem:
    """Single diagnostic or installable capability row."""

    id: str
    title: str
    category: str          # "system" | "packages" | "models"
    status: str            # "ok" | "warn" | "missing" | "info"
    detail: str
    fix_hint: str = ""
    action_id: str = ""
    action_label: str = ""


@dataclass
class SetupSnapshot:
    """Point-in-time cross-platform environment diagnostic report."""

    os_key: str
    os_label: str
    os_version: str
    python_version: str
    python_ok: bool
    python_note: str
    items: list[CheckItem] = field(default_factory=list)
    missing_pip_packages: list[str] = field(default_factory=list)
    installed_pip_count: int = 0
    total_pip_count: int = 0
    playwright_browsers_ok: bool = False


def current_os_key() -> str:
    """Return normalized OS key: 'windows', 'mac', or 'linux'."""
    return _PLATFORM_TO_OS_KEY.get(platform.system().lower(), "linux")


def _norm_pkg_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def _installed_distributions() -> set[str]:
    """Return normalized names of all installed Python distributions."""
    names: set[str] = set()
    try:
        for dist in importlib.metadata.distributions():
            meta_name = dist.metadata.get("Name") if dist.metadata else None
            if meta_name:
                names.add(_norm_pkg_name(meta_name))
    except Exception:
        pass
    return names


def _marker_matches(marker: str, sys_plat: str) -> bool:
    """Evaluate simple sys_platform markers used in requirements.txt."""
    m = marker.strip()
    if not m:
        return True
    match = re.search(r"""sys_platform\s*(==|!=)\s*['"]([^'"]+)['"]""", m)
    if not match:
        return True
    op, val = match.group(1), match.group(2)
    return (sys_plat == val) if op == "==" else (sys_plat != val)


def parse_requirements(
    req_path: Path | None = None,
    os_key: str | None = None,
) -> list[dict[str, str]]:
    """Parse requirements.txt for *os_key*, returning [{raw, name, norm}]."""
    path = req_path or (BASE_DIR / "requirements.txt")
    if not path.is_file():
        return []
    sys_plat = _SYS_PLATFORM_MAP.get(os_key or current_os_key(), sys.platform)
    entries: list[dict[str, str]] = []
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        if ";" in line:
            spec, marker = line.split(";", 1)
            if not _marker_matches(marker, sys_plat):
                continue
        else:
            spec = line
        spec = spec.strip()
        pkg_match = re.match(r"^([A-Za-z0-9_.\-]+)", spec)
        if not pkg_match:
            continue
        pkg_name = pkg_match.group(1)
        entries.append({
            "raw": spec,
            "name": pkg_name,
            "norm": _norm_pkg_name(pkg_name),
        })
    return entries


def _playwright_cache_dirs() -> list[Path]:
    env_path = (os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()
    if env_path and env_path != "0":
        return [Path(env_path)]
    sys_name = platform.system()
    if sys_name == "Windows":
        local = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return [local / "ms-playwright"]
    if sys_name == "Darwin":
        return [Path.home() / "Library" / "Caches" / "ms-playwright"]
    xdg = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return [xdg / "ms-playwright"]


def check_playwright_browsers() -> tuple[bool, str]:
    """Check whether Playwright Chromium/Firefox binaries exist locally."""
    if importlib.util.find_spec("playwright") is None:
        return False, "Playwright Python package is not installed."
    found: list[str] = []
    for root in _playwright_cache_dirs():
        if not root.is_dir():
            continue
        for browser in ("chromium", "firefox"):
            if any(p.is_dir() and p.name.startswith(browser) for p in root.iterdir()):
                if browser not in found:
                    found.append(browser)
    if "chromium" in found and "firefox" in found:
        return True, "Chromium and Firefox binaries ready."
    if found:
        return True, f"Installed: {', '.join(found)} (run install for both)."
    return False, "Browser binaries not downloaded yet (Chromium + Firefox)."


def _linux_pkg_hint(tools: list[str]) -> str:
    joined = " ".join(tools)
    if shutil.which("apt-get"):
        return f"sudo apt install {joined}"
    if shutil.which("dnf"):
        return f"sudo dnf install {joined}"
    if shutil.which("pacman"):
        return f"sudo pacman -S {joined}"
    return f"Install via your distro package manager: {joined}"


def _inspect_os_capabilities(os_key: str) -> list[CheckItem]:
    items: list[CheckItem] = []
    try:
        from core import platform_support
        support = platform_support.detect()
    except Exception:
        support = None

    if os_key == "windows":
        try:
            import win32com.client  # noqa: F401
            items.append(CheckItem(
                id="win_pywin32",
                title="Windows COM / Shortcut Support (pywin32)",
                category="system",
                status="ok",
                detail="pywin32 registered and importable.",
            ))
        except Exception:
            items.append(CheckItem(
                id="win_pywin32",
                title="Windows COM / Shortcut Support (pywin32)",
                category="system",
                status="warn",
                detail="pywin32 is missing or not registered.",
                fix_hint="Run pywin32 postinstall to enable fast desktop shortcuts.",
                action_id="fix_pywin32",
                action_label="REPAIR PYWIN32",
            ))
        if support is not None:
            items.append(CheckItem(
                id="win_desktop",
                title="Desktop Automation & Screen Capture",
                category="system",
                status="ok" if support.fully_capable else "warn",
                detail="Input control, screen capture, and window focus supported.",
            ))
        return items

    if os_key == "mac":
        osa = shutil.which("osascript") is not None
        items.append(CheckItem(
            id="mac_osascript",
            title="macOS Automation Bridge (osascript)",
            category="system",
            status="ok" if osa else "warn",
            detail="Built-in AppleScript available for volume, brightness & reminders."
            if osa else "osascript not found on PATH.",
        ))
        items.append(CheckItem(
            id="mac_permissions",
            title="Accessibility & Screen Recording Permissions",
            category="system",
            status="info",
            detail=(
                "Grant Accessibility and Screen Recording to your terminal/Python "
                "under System Settings > Privacy & Security."
            ),
            action_id="open_mac_privacy",
            action_label="OPEN PRIVACY SETTINGS",
        ))
        return items

    # Linux
    if support is not None:
        session_note = support.notes[0] if support.notes else "X11 graphical session ready."
        items.append(CheckItem(
            id="linux_session",
            title="Display Session Capabilities",
            category="system",
            status="ok" if support.fully_capable else "warn",
            detail=session_note,
        ))
    missing_pkgs: list[str] = []
    for binaries, title, desc in _LINUX_TOOLS:
        found = next((b for b in binaries if shutil.which(b)), None)
        if found:
            items.append(CheckItem(
                id=f"linux_{binaries[0]}",
                title=title,
                category="system",
                status="ok",
                detail=f"{found} detected — {desc}.",
            ))
        else:
            missing_pkgs.append(binaries[0] if binaries[0] != "pactl" else "pulseaudio-utils")
            items.append(CheckItem(
                id=f"linux_{binaries[0]}",
                title=title,
                category="system",
                status="warn",
                detail=f"Not found ({' or '.join(binaries)}): {desc}.",
            ))
    if missing_pkgs:
        items.append(CheckItem(
            id="linux_pkg_hint",
            title="Recommended Linux System Tools",
            category="system",
            status="info",
            detail=_linux_pkg_hint(missing_pkgs),
        ))
    return items


def _check_wake_word_ready() -> tuple[bool, bool]:
    """Return (package_installed, models_ready) without importing heavy runtime if absent."""
    pkg_ok = importlib.util.find_spec("openwakeword") is not None
    if not pkg_ok:
        return False, False
    try:
        from core import wake_word
        return True, bool(wake_word.is_ready())
    except Exception:
        return pkg_ok, False


def inspect_environment() -> SetupSnapshot:
    """Inspect OS, Python, dependencies, browsers, assets, and optional AI models."""
    os_key = current_os_key()
    os_label = OS_LABELS.get(os_key, "Linux")
    os_version = f"{platform.system()} {platform.release()} ({platform.machine()})"

    v = sys.version_info[:2]
    py_str = f"{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}"
    if v < MIN_PY:
        py_ok = False
        py_note = f"Python {py_str} is below minimum {MIN_PY[0]}.{MIN_PY[1]}."
    elif v > MAX_PY:
        py_ok = True
        py_note = f"Python {py_str} is newer than tested {MAX_PY[0]}.{MAX_PY[1]}."
    else:
        py_ok = True
        py_note = f"Python {py_str} (supported {MIN_PY[0]}.{MIN_PY[1]}–{MAX_PY[0]}.{MAX_PY[1]})."

    items: list[CheckItem] = [
        CheckItem(
            id="python_runtime",
            title="Python Runtime",
            category="system",
            status="ok" if (py_ok and v <= MAX_PY) else ("warn" if py_ok else "missing"),
            detail=py_note,
        )
    ]

    # Avatar 3D mesh asset
    face = BASE_DIR / "core" / "face_model.obj"
    face_ok = face.is_file() and face.stat().st_size >= 4096
    items.append(CheckItem(
        id="avatar_mesh",
        title="Holographic Avatar Mesh (core/face_model.obj)",
        category="system",
        status="ok" if face_ok else "warn",
        detail="3D face geometry present." if face_ok else "Missing or truncated; avatar falls back to glowing core.",
    ))

    items.extend(_inspect_os_capabilities(os_key))

    # Requirements check
    reqs = parse_requirements(os_key=os_key)
    installed = _installed_distributions()
    missing_pkgs = [r["raw"] for r in reqs if r["norm"] not in installed]
    installed_count = max(0, len(reqs) - len(missing_pkgs))

    if missing_pkgs:
        preview = ", ".join(missing_pkgs[:5]) + ("…" if len(missing_pkgs) > 5 else "")
        items.append(CheckItem(
            id="core_pip_deps",
            title=f"Core Python Packages ({installed_count}/{len(reqs)} installed)",
            category="packages",
            status="missing",
            detail=f"Missing {len(missing_pkgs)} package(s): {preview}",
            action_id="install_requirements",
            action_label="INSTALL CORE PACKAGES",
        ))
    else:
        items.append(CheckItem(
            id="core_pip_deps",
            title=f"Core Python Packages ({installed_count}/{len(reqs)} installed)",
            category="packages",
            status="ok",
            detail=f"All {len(reqs)} OS-filtered requirements are installed.",
        ))

    pw_ok, pw_msg = check_playwright_browsers()
    items.append(CheckItem(
        id="playwright_browsers",
        title="Web Automation Browsers (Playwright)",
        category="packages",
        status="ok" if pw_ok else "missing",
        detail=pw_msg,
        action_id="" if pw_ok else "install_playwright",
        action_label="" if pw_ok else "INSTALL BROWSERS",
    ))

    # Optional local AI models & extras
    for opt in OPTIONAL_PACKAGES:
        if opt["id"] == "wake_word":
            pkg_ok, ready = _check_wake_word_ready()
            status = "ok" if ready else ("warn" if pkg_ok else "missing")
            detail = (
                "Installed and 'Hey Jarvis' model files ready."
                if ready
                else ("Package installed; models not downloaded yet." if pkg_ok else opt["detail"])
            )
            items.append(CheckItem(
                id=opt["id"],
                title=opt["title"],
                category="models",
                status=status,
                detail=detail,
                action_id="" if ready else opt["action_id"],
                action_label="" if ready else ("DOWNLOAD MODELS" if pkg_ok else "INSTALL"),
            ))
        else:
            is_ok = importlib.util.find_spec(opt["module"]) is not None
            extra_note = ""
            if opt["id"] == "pydub" and is_ok and shutil.which("ffmpeg") is None:
                extra_note = " (note: ffmpeg not found on PATH)"
            items.append(CheckItem(
                id=opt["id"],
                title=opt["title"],
                category="models",
                status="ok" if is_ok else "missing",
                detail=("Installed and ready" + extra_note) if is_ok else opt["detail"],
                action_id="" if is_ok else opt["action_id"],
                action_label="" if is_ok else "INSTALL",
            ))

    return SetupSnapshot(
        os_key=os_key,
        os_label=os_label,
        os_version=os_version,
        python_version=py_str,
        python_ok=py_ok,
        python_note=py_note,
        items=items,
        missing_pip_packages=missing_pkgs,
        installed_pip_count=installed_count,
        total_pip_count=len(reqs),
        playwright_browsers_ok=pw_ok,
    )


def _stream_command(
    args: list[str],
    log_cb: Callable[[str], None] | None = None,
    cwd: Path | None = None,
) -> tuple[bool, str]:
    """Run subprocess and stream stdout/stderr lines to *log_cb*."""
    emit = log_cb or (lambda _msg: None)
    try:
        proc = subprocess.Popen(
            args,
            cwd=str(cwd or BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except Exception as exc:
        msg = f"Failed to start command: {exc}"
        emit(msg)
        return False, msg

    last_line = ""
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.rstrip()
        if line:
            last_line = line
            emit(line)
    code = proc.wait()
    if code == 0:
        return True, "Completed successfully."
    return False, last_line or f"Process exited with code {code}."


def install_requirements(log_cb: Callable[[str], None] | None = None) -> tuple[bool, str]:
    req = BASE_DIR / "requirements.txt"
    if not req.is_file():
        return False, "requirements.txt not found."
    if log_cb:
        log_cb("Installing core Python dependencies from requirements.txt…")
    return _stream_command(
        [sys.executable, "-m", "pip", "install", "-r", str(req)],
        log_cb=log_cb,
    )


def install_pip_package(package: str, log_cb: Callable[[str], None] | None = None) -> tuple[bool, str]:
    if log_cb:
        log_cb(f"Installing {package}…")
    return _stream_command(
        [sys.executable, "-m", "pip", "install", package],
        log_cb=log_cb,
    )


def install_playwright_browsers(
    browsers: tuple[str, ...] = ("chromium", "firefox"),
    log_cb: Callable[[str], None] | None = None,
) -> tuple[bool, str]:
    if importlib.util.find_spec("playwright") is None:
        ok, msg = install_pip_package("playwright", log_cb=log_cb)
        if not ok:
            return False, msg
    if log_cb:
        log_cb(f"Downloading Playwright browsers ({', '.join(browsers)})…")
    return _stream_command(
        [sys.executable, "-m", "playwright", "install", *browsers],
        log_cb=log_cb,
    )


def repair_pywin32(log_cb: Callable[[str], None] | None = None) -> tuple[bool, str]:
    if current_os_key() != "windows":
        return False, "pywin32 repair is only applicable on Windows."
    if log_cb:
        log_cb("Reinstalling pywin32…")
    ok, msg = _stream_command(
        [sys.executable, "-m", "pip", "install", "--force-reinstall", "pywin32"],
        log_cb=log_cb,
    )
    if not ok:
        return False, msg
    postinstall = Path(sys.executable).resolve().parent / "Scripts" / "pywin32_postinstall.py"
    if postinstall.is_file():
        ok2, msg2 = _stream_command([sys.executable, str(postinstall), "-install"], log_cb=log_cb)
        return ok2, msg2
    return True, "pywin32 reinstalled."


def install_wake_word(log_cb: Callable[[str], None] | None = None) -> tuple[bool, str]:
    emit = log_cb or (lambda _msg: None)
    try:
        from core import wake_word
        return wake_word.install_and_download(logger=emit, notify=emit)
    except Exception as exc:
        return False, f"Wake-word setup failed: {exc}"


def open_mac_privacy_settings() -> tuple[bool, str]:
    if current_os_key() != "mac":
        return False, "Only available on macOS."
    try:
        subprocess.Popen([
            "open",
            "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
        ])
        return True, "Opened macOS Privacy & Security settings."
    except Exception as exc:
        return False, f"Could not open System Settings: {exc}"


def run_action(action_id: str, log_cb: Callable[[str], None] | None = None) -> tuple[bool, str]:
    """Dispatch any diagnostic action button id to its cross-platform handler."""
    if action_id == "install_requirements":
        return install_requirements(log_cb=log_cb)
    if action_id == "install_playwright":
        return install_playwright_browsers(log_cb=log_cb)
    if action_id == "fix_pywin32":
        return repair_pywin32(log_cb=log_cb)
    if action_id == "install_wake_word":
        return install_wake_word(log_cb=log_cb)
    if action_id == "open_mac_privacy":
        return open_mac_privacy_settings()
    if action_id.startswith("install_pip:"):
        pkg = action_id.split(":", 1)[1].strip()
        return install_pip_package(pkg, log_cb=log_cb)
    return False, f"Unknown setup action: {action_id}"


def load_setup_config() -> dict:
    """Return current saved setup values safely."""
    try:
        from memory.config_manager import load_api_keys
        data = load_api_keys()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_setup_config(
    gemini_api_key: str,
    os_key: str,
    local_only: bool = False,
) -> None:
    """Merge API key / local-only mode / OS selection into config/api_keys.json."""
    from memory.config_manager import update_config

    key = (gemini_api_key or "").strip()
    use_local = bool(local_only or not key)
    fields: dict = {
        "os_system": os_key or current_os_key(),
        "local_only": use_local,
    }
    if key:
        fields["gemini_api_key"] = key
    update_config(**fields)
    try:
        from core import gemini as _gemini
        _gemini.api_key(refresh=True)
    except Exception:
        pass
