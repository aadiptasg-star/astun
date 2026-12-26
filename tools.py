"""
tools.py
Tool registry for ASTUN's agentic capabilities.
Every tool is tiered by risk level, logged on execution,
destructive-tier tools require confirmation, and file writes
are backed up automatically so changes are always reversible.
"""

import datetime
import json
import subprocess
import sys
import os
import shutil
import time
import hashlib
import tempfile
import uuid
import re
from urllib.parse import quote
from astun_config import ROOT, allowed_roots, env_flag, phone_adb_prefix
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

SAFE = "safe"
REVERSIBLE = "reversible"
DESTRUCTIVE = "destructive"

LOG_PATH = ROOT / "astun_action_log.jsonl"
BACKUP_DIR = ROOT / "astun_backups"
EXECUTION_TIMEOUT_SECONDS = 15
ADB_PATH = os.getenv("ADB_PATH", "adb")
FIRE_TV_ADDRESS = os.getenv("FIRE_TV_ADDRESS", "").strip()

FIRE_TV_APPS = {
    "netflix": "com.netflix.ninja",
    "prime video": "com.amazon.avod.thirdpartyclient",
    "youtube": "com.amazon.firetv.youtube",
    "disney+ hotstar": "in.startv.hotstar",
    "spotify": "com.spotify.tv.android",
}

# ---- Vision (webcam analysis via Gemini) ----
VISION_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")

def _allowed_path(path):
    if not isinstance(path, str) or not path.strip():
        raise ValueError("Invalid path")
    requested = Path(path).expanduser()
    if not requested.is_absolute():
        raise ValueError("Use an absolute path inside an approved folder")
    resolved = requested.resolve()
    # Never grant the tools direct access to ASTUN's private configuration or runtime state.
    protected = {".env", ".git", "astun_backups", "chroma_store", "astun_memory.db", "astun_action_log.jsonl", "astun_undo_log.json"}
    if any(part.lower() in protected or part.lower().startswith(".env.") for part in resolved.parts):
        raise ValueError("Protected configuration or data")
    if resolved.is_relative_to(ROOT) and not resolved.is_relative_to(ROOT / "workspace"):
        raise ValueError("ASTUN source and runtime data are protected")
    if not any(resolved.is_relative_to(root) and resolved != root for root in allowed_roots()):
        raise ValueError("Path outside approved directories")
    return resolved

def is_path_allowed(path):
    try:
        _allowed_path(path)
        return True
    except (ValueError, OSError, RuntimeError):
        return False

def log_action(tool_name, arguments, result, tier):
    # No prompts, code, file contents, phone numbers or raw results in new logs.
    entry = {"timestamp":datetime.datetime.now().isoformat(), "tool":tool_name,
             "tier":tier, "status": "denied" if str(result).startswith(("DENIED", "EXECUTION_CANCELLED")) else "returned"}
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        print("[ASTUN] Action log unavailable.")

# ---- Undo tracking ----
UNDO_LOG_PATH = ROOT / "astun_undo_log.json"


def _load_undo_stack():
    if UNDO_LOG_PATH.exists():
        with open(UNDO_LOG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".astun-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def _save_undo_stack(stack):
    _atomic_write(UNDO_LOG_PATH, json.dumps(stack, indent=2).encode("utf-8"))

def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def get_current_time() -> str:
    now = datetime.datetime.now()
    return now.strftime("%A, %B %d, %Y — %I:%M %p")


def execute_python(code: str) -> str:
    # A subprocess is not a sandbox. Explicit local opt-in is required.
    if not env_flag("ASTUN_ENABLE_UNSANDBOXED_PYTHON"):
        return "DENIED: Python execution disabled. Enable it locally only if you accept full user-level access."
    try:
        result = subprocess.run([sys.executable, "-c", code],
            capture_output=True, text=True, timeout=EXECUTION_TIMEOUT_SECONDS)
        if result.returncode != 0:
            return f"Code failed (exit {result.returncode}): {result.stderr.strip()[:2000]}"
        return result.stdout.strip()[:5000] or "Code executed successfully with no output."
    except subprocess.TimeoutExpired:
        return "Execution timed out; any earlier side effects may remain."
    except Exception as exc:
        return f"Execution failed: {type(exc).__name__}"

def read_file(path: str) -> str:
    try:
        target = _allowed_path(path)
        with target.open("r", encoding="utf-8") as f:
            content = f.read(5001)
        return content[:5000] + ("\n...[truncated]" if len(content)>5000 else "")
    except (ValueError, OSError, UnicodeError) as exc:
        return f"Error reading file: {exc}"

def write_file(path: str, content: str) -> str:
    try:
        target = _allowed_path(path)
        data = content.encode("utf-8")
        stack = _load_undo_stack()
        existed = target.exists()
        backup = None
        if existed:
            BACKUP_DIR.mkdir(exist_ok=True)
            backup = BACKUP_DIR / (uuid.uuid4().hex + ".bak")
            shutil.copy2(target, backup)
        # Record before changing the target; an incomplete write is harmless to undo.
        stack.append({"timestamp":datetime.datetime.now().isoformat(), "action_type":"overwrite" if existed else "create",
                      "target_path":str(target), "backup_path":str(backup) if backup else None,
                      "written_sha256":hashlib.sha256(data).hexdigest()})
        _save_undo_stack(stack)
        try:
            _atomic_write(target, data)
        except Exception:
            _save_undo_stack(stack[:-1])
            raise
        return f"Successfully wrote to '{target}'. Tracked for undo."
    except Exception as exc:
        return f"Error writing file: {exc}"

def undo_last_change() -> str:
    try:
        stack = _load_undo_stack()
        if not stack:
            return "Nothing to undo."
        entry = stack[-1]
        target = _allowed_path(entry["target_path"])
        expected = entry.get("written_sha256")
        if not expected:
            return "Legacy undo entry: restore manually from the original backup after verifying it."
        if not target.is_file() or _digest(target) != expected:
            return "Undo refused: the file has changed since ASTUN wrote it."
        if entry["action_type"] == "overwrite":
            backup = Path(entry["backup_path"]).resolve()
            if not backup.is_relative_to(BACKUP_DIR.resolve()) or not backup.is_file():
                return "Undo refused: missing or invalid backup."
            _atomic_write(target, backup.read_bytes())
        elif entry["action_type"] == "create":
            target.unlink()
        else:
            return "Undo refused: unknown entry."
        _save_undo_stack(stack[:-1])
        return f"Undo successful: '{target}'."
    except Exception as exc:
        return f"Undo failed: {exc}"

def describe_webcam(question: str = "Describe what you see in detail.") -> str:
    """
    Captures a single frame from the webcam and sends it to Gemini for
    visual analysis. (SAFE tier — read-only)
    """
    import cv2
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        cap.release()
        return "Error: could not access the webcam."

    ret, frame = cap.read()
    cap.release()

    if not ret:
        return "Error: could not capture a frame from the webcam."

    success, buffer = cv2.imencode(".jpg", frame)
    if not success:
        return "Error: could not encode the captured image."

    image_bytes = buffer.tobytes()

    try:
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            return "Gemini key not configured."
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=15000))
        response = client.models.generate_content(
            model=VISION_MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                question
            ]
        )
        return response.text.strip()
    except Exception as e:
        return f"Error analyzing the image: {e}"


def search_contacts(name: str) -> str:
    """
    Searches the connected Android phone's contacts for a name match.
    Returns matching name(s) and number(s), without placing any call.
    (SAFE tier — read-only, no action taken.) Use this as many times
    as needed with different name guesses before calling place_call.
    """
    try:
        result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "content", "query",
             "--uri", "content://com.android.contacts/data/phones",
             "--projection", "display_name:data1"],
            capture_output=True, text=True, timeout=10
        )

        if result.returncode != 0:
            return f"Could not query contacts. Is the phone connected via ADB? Error: {result.stderr.strip()}"

        exact_matches = []
        partial_matches = []

        for line in result.stdout.splitlines():
            if "display_name=" not in line or "data1=" not in line:
                continue
            try:
                name_part = line.split("display_name=")[1].split(", data1=")[0].strip()
                number_part = line.split("data1=")[1].strip()
            except IndexError:
                continue

            if name.lower() == name_part.lower():
                exact_matches.append((name_part, number_part))
            elif name.lower() in name_part.lower():
                partial_matches.append((name_part, number_part))

        if exact_matches:
            matched_name, number = exact_matches[0]
            return f"Found contact: {matched_name}, number: {number}"

        if not partial_matches:
            return f"No contact found matching '{name}'. Try a different name or nickname."

        if len(partial_matches) > 1:
            match_list = ", ".join(f"{n} ({num})" for n, num in partial_matches[:5])
            return f"Multiple contacts matched '{name}': {match_list}. If one of these is an exact match to what was searched, prefer that one."

        matched_name, number = partial_matches[0]
        return f"Found contact: {matched_name}, number: {number}"

    except subprocess.TimeoutExpired:
        return "The phone didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error searching contacts: {e}"


def place_call(number: str) -> str:
    """
    Places a call to a specific phone number via the connected Android
    phone. (DESTRUCTIVE tier — this places a real, live phone call.)
    Should only be used AFTER search_contacts has confirmed the correct
    number to call.
    """
    if not re.fullmatch(r"\+?[0-9]{3,20}", number):
        return "Invalid phone number."
    try:
        call_result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "am", "start", "-a",
             "android.intent.action.CALL", "-d", f"tel:{number}"],
            capture_output=True, text=True, timeout=10
        )

        if call_result.returncode != 0:
            return f"The call command failed: {call_result.stderr.strip()}"

        return f"Calling {number} now."

    except subprocess.TimeoutExpired:
        return "The phone didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error placing the call: {e}"


def get_battery_status() -> str:
    """
    Returns the phone's current battery level and charging status via ADB.
    (SAFE tier — read-only)
    """
    try:
        result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "dumpsys", "battery"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return f"Could not query battery status. Error: {result.stderr.strip()}"

        level = None
        status_code = None
        ac_powered = usb_powered = False

        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("level:"):
                level = line.split(":")[1].strip()
            elif line.startswith("status:"):
                status_code = line.split(":")[1].strip()
            elif line.startswith("AC powered:"):
                ac_powered = "true" in line.lower()
            elif line.startswith("USB powered:"):
                usb_powered = "true" in line.lower()

        status_map = {"1": "unknown", "2": "charging", "3": "discharging", "4": "not charging", "5": "full"}
        status_text = status_map.get(status_code, "unknown")

        if level is None:
            return "Could not determine battery level from device response."

        charging_note = " (plugged in)" if (ac_powered or usb_powered) else ""
        return f"Phone battery is at {level}%, status: {status_text}{charging_note}."

    except subprocess.TimeoutExpired:
        return "The phone didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error checking battery status: {e}"


def get_network_status() -> str:
    """
    Returns the phone's current Wi-Fi and mobile data connectivity
    status via ADB. (SAFE tier — read-only)
    """
    try:
        wifi_result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "settings", "get", "global", "wifi_on"],
            capture_output=True, text=True, timeout=10
        )
        data_result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "settings", "get", "global", "mobile_data"],
            capture_output=True, text=True, timeout=10
        )
        airplane_result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "settings", "get", "global", "airplane_mode_on"],
            capture_output=True, text=True, timeout=10
        )

        if any(r.returncode != 0 or r.stdout.strip() not in {"0", "1"} for r in (wifi_result, data_result, airplane_result)):
            return "Could not determine phone network settings."
        wifi_on = wifi_result.stdout.strip() == "1"
        data_on = data_result.stdout.strip() == "1"
        airplane_on = airplane_result.stdout.strip() == "1"

        parts = []
        parts.append("Wi-Fi is " + ("on" if wifi_on else "off"))
        parts.append("mobile data is " + ("on" if data_on else "off"))
        if airplane_on:
            parts.append("airplane mode is ON")

        return "Phone network status: " + ", ".join(parts) + "."

    except subprocess.TimeoutExpired:
        return "The phone didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error checking network status: {e}"


def get_foreground_app() -> str:
    """
    Returns the name of the app currently in the foreground on the
    phone. (SAFE tier — read-only)
    """
    try:
        result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "dumpsys", "activity", "activities"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return f"Could not query foreground app. Error: {result.stderr.strip()}"

        for line in result.stdout.splitlines():
            line = line.strip()
            if "mResumedActivity" in line or "topResumedActivity" in line:
                if "{" in line and "}" in line:
                    inner = line.split("{")[1].split("}")[0]
                    tokens = inner.split()
                    for token in tokens:
                        if "/" in token:
                            package = token.split("/")[0]
                            return f"The foreground app is: {package}"
                return f"Found activity info but couldn't parse the app name: {line}"

        return "Could not determine the current foreground app from device response."

    except subprocess.TimeoutExpired:
        return "The phone didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error checking foreground app: {e}"


def set_bluetooth(enabled: bool) -> str:
    """
    Turns the connected phone's Bluetooth on or off via ADB.
    (REVERSIBLE tier — easily undone by toggling again, no data loss risk.)
    """
    try:
        action = "enable" if enabled else "disable"
        result = subprocess.run(
            [ADB_PATH, *phone_adb_prefix(), "shell", "svc", "bluetooth", action],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return f"Could not toggle Bluetooth. Error: {result.stderr.strip()}"

        return f"Bluetooth turned {'on' if enabled else 'off'}."

    except subprocess.TimeoutExpired:
        return "The phone didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error toggling Bluetooth: {e}"


def list_adb_devices() -> str:
    """
    Lists all devices currently known to ADB, including their
    connection status (device/offline/unauthorized). (SAFE tier —
    read-only diagnostic.)
    """
    try:
        result = subprocess.run(
            [ADB_PATH, "devices"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return f"Could not list ADB devices. Error: {result.stderr.strip()}"

        lines = [l.strip() for l in result.stdout.splitlines() if l.strip() and "List of devices" not in l]

        if not lines:
            return "No devices are currently connected via ADB."

        return "Connected ADB devices:\n" + "\n".join(lines)

    except subprocess.TimeoutExpired:
        return "ADB did not respond in time."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error listing ADB devices: {e}"


def cleanup_stale_adb_sessions() -> str:
    """
    Disconnects any ADB sessions that are marked 'offline', which can
    cause ambiguity when multiple sessions for the same or different
    devices are present. Keeps any session marked 'device' (active)
    untouched. (REVERSIBLE tier)
    """
    try:
        result = subprocess.run(
            [ADB_PATH, "devices"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return f"Could not list ADB devices. Error: {result.stderr.strip()}"

        disconnected = []
        for line in result.stdout.splitlines():
            line = line.strip()
            if not line or "List of devices" in line:
                continue
            if "offline" in line or "unauthorized" in line:
                address = line.split()[0]
                disc_result = subprocess.run(
                    [ADB_PATH, "disconnect", address],
                    capture_output=True, text=True, timeout=10
                )
                if disc_result.returncode == 0:
                    disconnected.append(address)

        if not disconnected:
            return "No stale ADB sessions found — nothing to clean up."

        return f"Disconnected stale session(s): {', '.join(disconnected)}."

    except subprocess.TimeoutExpired:
        return "ADB did not respond in time."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error cleaning up ADB sessions: {e}"


def ensure_adb_connected(address: str = None) -> str:
    """
    Attempts to reconnect to the phone via ADB, using a provided
    IP:port address, or checking if a device is already connected
    if no address is given. (SAFE tier)
    """
    try:
        check = subprocess.run(
            [ADB_PATH, "devices"],
            capture_output=True, text=True, timeout=10
        )
        active = [l for l in check.stdout.splitlines() if l.strip().endswith("device")]

        serial = os.getenv("ASTUN_PHONE_SERIAL", "").strip()
        if serial:
            active = [line for line in active if line.split()[0] == serial]
        if len(active) > 1:
            return "Multiple devices connected; set ASTUN_PHONE_SERIAL to the phone's device ID."
        if active:
            return f"Already connected: {active[0].strip()}"

        if not address:
            return (
                "No device currently connected, and no address was provided "
                "to reconnect to. Ask the user for the current IP:port shown "
                "in their phone's Wireless Debugging settings."
            )

        connect_result = subprocess.run(
            [ADB_PATH, "connect", address],
            capture_output=True, text=True, timeout=10
        )
        return connect_result.stdout.strip() or connect_result.stderr.strip()

    except subprocess.TimeoutExpired:
        return "ADB did not respond in time."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error checking/reconnecting ADB: {e}"


def _fire_tv_adb(*args) -> subprocess.CompletedProcess:
    """Runs an ADB command targeted specifically at the Fire TV device."""
    if not FIRE_TV_ADDRESS:
        raise ValueError("FIRE_TV_ADDRESS is not configured")
    return subprocess.run(
        [ADB_PATH, "-s", FIRE_TV_ADDRESS] + list(args),
        capture_output=True, text=True, timeout=10
    )


def control_tv_power(turn_on: bool) -> str:
    """
    Wakes or sleeps the Fire TV. (REVERSIBLE tier — easily undone by
    toggling again.)
    """
    try:
        keyevent = "KEYCODE_WAKEUP" if turn_on else "KEYCODE_SLEEP"
        result = _fire_tv_adb("shell", "input", "keyevent", keyevent)
        if result.returncode != 0:
            return f"Could not control the TV. Error: {result.stderr.strip()}"
        return f"TV turned {'on' if turn_on else 'off'}."
    except subprocess.TimeoutExpired:
        return "The Fire TV didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error controlling TV power: {e}"


def launch_tv_app(app_name: str) -> str:
    """
    Launches a streaming app on the Fire TV by name (e.g. "netflix",
    "prime video", "youtube"). (REVERSIBLE tier)
    """
    app_key = app_name.lower().strip()
    package = FIRE_TV_APPS.get(app_key)

    if not package:
        available = ", ".join(FIRE_TV_APPS.keys())
        return f"Unknown app '{app_name}'. Available apps: {available}."

    try:
        result = _fire_tv_adb(
            "shell", "monkey", "-p", package,
            "-c", "android.intent.category.LAUNCHER", "1"
        )
        if result.returncode != 0:
            return f"Could not launch {app_name}. Error: {result.stderr.strip()}"
        return f"Launching {app_name} on the TV now."
    except subprocess.TimeoutExpired:
        return "The Fire TV didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error launching app: {e}"


def control_tv_volume(direction: str) -> str:
    """
    Adjusts TV volume up or down by one step. (REVERSIBLE tier)
    """
    if direction.lower() not in ("up", "down"):
        return "Direction must be 'up' or 'down'."

    keyevent = "KEYCODE_VOLUME_UP" if direction.lower() == "up" else "KEYCODE_VOLUME_DOWN"

    try:
        result = _fire_tv_adb("shell", "input", "keyevent", keyevent)
        if result.returncode != 0:
            return f"Could not adjust volume. Error: {result.stderr.strip()}"
        return f"Volume {direction}."
    except subprocess.TimeoutExpired:
        return "The Fire TV didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error adjusting volume: {e}"


def navigate_tv(direction: str) -> str:
    """
    Sends a D-pad navigation command to the Fire TV: 'up', 'down',
    'left', 'right', 'select', or 'back'. (REVERSIBLE tier)
    """
    keymap = {
        "up": "KEYCODE_DPAD_UP",
        "down": "KEYCODE_DPAD_DOWN",
        "left": "KEYCODE_DPAD_LEFT",
        "right": "KEYCODE_DPAD_RIGHT",
        "select": "KEYCODE_DPAD_CENTER",
        "back": "KEYCODE_BACK",
    }
    keyevent = keymap.get(direction.lower())
    if not keyevent:
        return f"Unknown direction '{direction}'. Use up, down, left, right, select, or back."

    try:
        result = _fire_tv_adb("shell", "input", "keyevent", keyevent)
        if result.returncode != 0:
            return f"Could not navigate. Error: {result.stderr.strip()}"
        return f"Navigated {direction}."
    except subprocess.TimeoutExpired:
        return "The Fire TV didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error navigating: {e}"



def search_netflix(query: str) -> str:
    """
    Opens Netflix directly to search results for the given query via
    Netflix's native deep link intent. (REVERSIBLE tier)
    """
    try:
        result = _fire_tv_adb(
            "shell", "am", "start",
            "-a", "android.intent.action.VIEW",
            "-d", f"nflx://www.netflix.com/search?q={quote(query, safe='')}",
            "com.netflix.ninja"
        )
        if result.returncode != 0:
            return f"Could not search Netflix. Error: {result.stderr.strip()}"
        return (
            f"Opened Netflix search for '{query}'. The results are on "
            f"screen now — you may need to navigate and select to start playback."
        )
    except subprocess.TimeoutExpired:
        return "The Fire TV didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error searching Netflix: {e}"
    
def open_netflix_and_search(query: str) -> str:
    """
    Launches Netflix, waits for it to load, then searches for the
    given query. Combines launch_tv_app + search_netflix with proper
    timing so the search actually lands inside Netflix once it's ready.
    (REVERSIBLE tier)
    """
    launch_result = launch_tv_app("netflix")
    if "Could not" in launch_result or "Unknown app" in launch_result:
        return launch_result

    time.sleep(4)  # give Netflix time to load past any profile-selection screen

    return search_netflix(query)


def search_spotify(query: str) -> str:
    """
    Opens Spotify directly to search results for the given query via
    a deep link. Does NOT auto-select or press play — the user or a
    follow-up navigate_tv call is needed to actually start playback
    from the results. (REVERSIBLE tier)
    """
    try:
        uri = f"spotify:search:{quote(query, safe='')}"
        result = _fire_tv_adb("shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", uri)
        if result.returncode != 0:
            return f"Could not search Spotify. Error: {result.stderr.strip()}"
        return (
            f"Opened Spotify search for '{query}'. The results are on "
            f"screen now — you may need to navigate and select to start playback."
        )
    except subprocess.TimeoutExpired:
        return "The Fire TV didn't respond in time — check the ADB connection."
    except FileNotFoundError:
        return "ADB is not installed or not found at the configured path."
    except Exception as e:
        return f"Error searching Spotify: {e}"


def _write_file_tier(arguments: dict) -> str:
    path = arguments.get("path", "")
    return DESTRUCTIVE  # all file writes require local approval


VIERA_TV_IP = os.getenv("VIERA_TV_IP", "").strip()


def control_viera_power() -> str:
    """
    Sends the power toggle command to the Panasonic Viera TV.
    Note: this TOGGLES power (same as pressing the power button on
    the real remote) — it doesn't force an explicit on/off state.
    (REVERSIBLE tier)
    """
    try:
        if not VIERA_TV_IP:
            return "VIERA_TV_IP is not configured."
        import panasonic_viera
        rc = panasonic_viera.RemoteControl(VIERA_TV_IP)
        rc.send_key(panasonic_viera.Keys.POWER)
        return "Toggled the TV's power."
    except Exception as e:
        return f"Could not control the TV. Error: {e}"


def control_viera_volume(direction: str) -> str:
    """
    Adjusts the Panasonic Viera TV's volume up or down.
    (REVERSIBLE tier)
    """
    if direction.lower() not in ("up", "down"):
        return "Direction must be 'up' or 'down'."

    try:
        if not VIERA_TV_IP:
            return "VIERA_TV_IP is not configured."
        import panasonic_viera
        rc = panasonic_viera.RemoteControl(VIERA_TV_IP)
        current = rc.get_volume()
        new_volume = current + 2 if direction.lower() == "up" else current - 2
        new_volume = max(0, min(100, new_volume))
        rc.set_volume(new_volume)
        return f"Volume {direction}, now at {new_volume}."
    except Exception as e:
        return f"Could not adjust volume. Error: {e}"


TOOL_REGISTRY = {
    "get_current_time": {
        "function": get_current_time,
        "tier": SAFE,
        "description": "Get the current date and time.",
        "parameters": {}
    },
    "execute_python": {
        "function": execute_python,
        "tier": DESTRUCTIVE,
        "description": (
            "Execute a snippet of Python code and return its output. "
            "Use this when the user asks you to run, test, calculate, "
            "or demonstrate something with actual code execution."
        ),
        "parameters": {
            "code": {"type": "string", "description": "The Python code to execute."}
        }
    },
    "read_file": {
        "function": read_file,
        "tier": SAFE,
        "description": (
            "Read and return the contents of a text file. Cannot access "
            "paths outside explicitly approved folders."
        ),
        "parameters": {
            "path": {"type": "string", "description": "Full path to the file to read."}
        }
    },
    "write_file": {
        "function": write_file,
        "tier": "dynamic",
        "tier_resolver": _write_file_tier,
        "description": (
            "Write content to a file, creating it if it doesn't exist. "
            "Only approved directories "
            "are permitted. All writes require confirmation. "
            "All writes are automatically reversible via undo_last_change."
        ),
        "parameters": {
            "path": {"type": "string", "description": "Full path to the file to write."},
            "content": {"type": "string", "description": "The text content to write into the file."}
        }
    },
    "undo_last_change": {
        "function": undo_last_change,
        "tier": REVERSIBLE,
        "description": (
            "Undo the most recent file write — restores the previous "
            "version if a file was overwritten, or deletes the file if "
            "it was newly created. Use this when the user asks to undo, "
            "revert, or roll back a recent change."
        ),
        "parameters": {}
    },
    "describe_webcam": {
        "function": describe_webcam,
        "tier": SAFE,
        "description": (
            "Capture a single photo from the webcam and analyze what's in "
            "it. Use this when the user asks what you can see, what's on "
            "their desk, what an object is, or anything requiring visual "
            "understanding of their physical surroundings right now."
        ),
        "parameters": {
            "question": {
                "type": "string",
                "description": "What to look for or ask about in the captured image. Defaults to a general description if not specified."
            }
        }
    },
    "search_contacts": {
        "function": search_contacts,
        "tier": SAFE,
        "description": (
            "Search the phone's contacts for a name match, returning the "
            "matched contact's name and number without placing a call. "
            "Use this FIRST to find the right contact before calling. "
            "If the first guess doesn't match, try alternate names, "
            "nicknames, or relationship terms (e.g. 'Mom', 'Mother') "
            "without needing confirmation each time — this is a safe, "
            "read-only lookup."
        ),
        "parameters": {
            "name": {"type": "string", "description": "The name or nickname to search for."}
        }
    },
    "place_call": {
        "function": place_call,
        "tier": DESTRUCTIVE,
        "description": (
            "Place a phone call to a specific phone number. Only use "
            "this AFTER search_contacts has found the correct number — "
            "requires user confirmation since this places a real, live call."
        ),
        "parameters": {
            "number": {"type": "string", "description": "The exact phone number to call, including country code."}
        }
    },
    "get_battery_status": {
        "function": get_battery_status,
        "tier": SAFE,
        "description": "Check the connected phone's current battery level and charging status.",
        "parameters": {}
    },
    "get_network_status": {
        "function": get_network_status,
        "tier": SAFE,
        "description": "Check the connected phone's Wi-Fi, mobile data, and airplane mode status.",
        "parameters": {}
    },
    "get_foreground_app": {
        "function": get_foreground_app,
        "tier": SAFE,
        "description": "Check which app is currently open/in the foreground on the connected phone.",
        "parameters": {}
    },
    "set_bluetooth": {
        "function": set_bluetooth,
        "tier": REVERSIBLE,
        "description": "Turn the connected phone's Bluetooth on or off.",
        "parameters": {
            "enabled": {"type": "boolean", "description": "True to turn Bluetooth on, false to turn it off."}
        }
    },
    "list_adb_devices": {
        "function": list_adb_devices,
        "tier": SAFE,
        "description": (
            "List all devices currently known to ADB and their connection "
            "status. Use this to diagnose phone or Fire TV connectivity "
            "issues before attempting other related actions."
        ),
        "parameters": {}
    },
    "cleanup_stale_adb_sessions": {
        "function": cleanup_stale_adb_sessions,
        "tier": REVERSIBLE,
        "description": (
            "Disconnect any 'offline' or 'unauthorized' ADB sessions, "
            "which can cause ambiguity errors when trying to reach a "
            "device. Use this automatically if a device-related tool "
            "fails due to multiple detected devices, before asking the "
            "user to intervene manually."
        ),
        "parameters": {}
    },
    "ensure_adb_connected": {
        "function": ensure_adb_connected,
        "tier": SAFE,
        "description": (
            "Check if the phone is connected via ADB, and attempt to "
            "reconnect using a given IP:port address if not. Use this "
            "as a first troubleshooting step whenever a phone-related "
            "tool reports it cannot reach the device."
        ),
        "parameters": {
            "address": {
                "type": "string",
                "description": "Optional IP:port to reconnect to, e.g. '192.168.1.42:37251'. Leave empty to just check current status."
            }
        }
    },
    "control_tv_power": {
        "function": control_tv_power,
        "tier": REVERSIBLE,
        "description": "Turn the Fire TV / television on or off.",
        "parameters": {
            "turn_on": {"type": "boolean", "description": "True to turn on, false to turn off."}
        }
    },
    "launch_tv_app": {
        "function": launch_tv_app,
        "tier": REVERSIBLE,
        "description": "Launch a streaming app on the TV, e.g. Netflix, Prime Video, YouTube.",
        "parameters": {
            "app_name": {"type": "string", "description": "Name of the app to launch, e.g. 'netflix', 'prime video', 'youtube'."}
        }
    },
    "control_tv_volume": {
        "function": control_tv_volume,
        "tier": REVERSIBLE,
        "description": "Turn the TV's volume up or down by one step.",
        "parameters": {
            "direction": {"type": "string", "description": "'up' or 'down'."}
        }
    },
    "navigate_tv": {
        "function": navigate_tv,
        "tier": REVERSIBLE,
        "description": "Send a navigation command to the TV: up, down, left, right, select, or back.",
        "parameters": {
            "direction": {"type": "string", "description": "'up', 'down', 'left', 'right', 'select', or 'back'."}
        }
    },
    "search_netflix": {
        "function": search_netflix,
        "tier": REVERSIBLE,
        "description": (
            "Open Netflix on the TV and search for a specific movie or "
            "show by name. This opens search results but does not "
            "auto-play — follow up with navigate_tv to select and play "
            "if needed."
        ),
        "parameters": {
            "query": {"type": "string", "description": "The movie or show title to search for."}
        }
    },
    "search_spotify": {
        "function": search_spotify,
        "tier": REVERSIBLE,
        "description": (
            "Open Spotify on the TV and search for a specific song or "
            "artist by name. This opens search results but does not "
            "auto-play — follow up with navigate_tv to select and play "
            "if needed."
        ),
        "parameters": {
            "query": {"type": "string", "description": "The song, artist, or album to search for."}
        }
    },
        "open_netflix_and_search": {
        "function": open_netflix_and_search,
        "tier": REVERSIBLE,
        "description": (
            "Launch Netflix and search for a specific movie or show in "
            "one step, with proper timing so the search actually reaches "
            "Netflix once it's loaded. Prefer this over calling "
            "launch_tv_app and search_netflix separately."
        ),
        "parameters": {
            "query": {"type": "string", "description": "The movie or show title to search for."}
        }
    },
        "control_viera_power": {
        "function": control_viera_power,
        "tier": REVERSIBLE,
        "description": "Toggle the Panasonic Viera TV's power on/off.",
        "parameters": {}
    },
    "control_viera_volume": {
        "function": control_viera_volume,
        "tier": REVERSIBLE,
        "description": "Adjust the Panasonic Viera TV's volume up or down.",
        "parameters": {
            "direction": {"type": "string", "description": "'up' or 'down'."}
        }
    },
}


def get_tool_schemas():
    schemas = []
    for name, meta in TOOL_REGISTRY.items():
        schemas.append({
            "name": name,
            "description": meta["description"],
            "parameters": {
                "type": "object",
                "properties": meta["parameters"],
                "required": list(meta["parameters"].keys())
            }
        })
    return schemas


# Sensitive read operations and state changes require explicit confirmation.
CONFIRM_TOOLS = {"read_file", "write_file", "undo_last_change", "describe_webcam", "search_contacts",
                 "ensure_adb_connected", "cleanup_stale_adb_sessions"}
MOBILE_ALLOWED = {"get_current_time", "get_battery_status", "get_network_status", "get_foreground_app", "list_adb_devices"}

def execute_tool(tool_name: str, arguments: dict, confirm_callback=None, allowed_tools=None, should_cancel=None) -> str:
    if tool_name not in TOOL_REGISTRY:
        return f"Error: unknown tool '{tool_name}'"

    if (allowed_tools is not None and tool_name not in allowed_tools) or (should_cancel and should_cancel()):
        return "DENIED: tool not permitted for this request."
    if tool_name == "execute_python" and not env_flag("ASTUN_ENABLE_UNSANDBOXED_PYTHON"):
        return "DENIED: unsandboxed Python execution is disabled."
    meta = TOOL_REGISTRY[tool_name]
    if not isinstance(arguments, dict):
        return "Error: invalid tool arguments."
    properties = meta["parameters"]
    if set(arguments) - set(properties):
        return "Error: unknown tool arguments."
    for name, value in arguments.items():
        kind = properties[name].get("type")
        if (kind == "boolean" and type(value) is not bool) or (kind == "string" and not isinstance(value, str)):
            return "Error: invalid tool argument type."
    tier = meta["tier"]

    if tier == "dynamic":
        tier = meta["tier_resolver"](arguments)

    if tier in {DESTRUCTIVE, REVERSIBLE} or tool_name in CONFIRM_TOOLS:
        if confirm_callback is None or not confirm_callback(tool_name, arguments):
            log_action(tool_name, arguments, "DENIED (no confirmation)", tier)
            return (
                "EXECUTION_CANCELLED: The user did not confirm in time. "
                "This action was NOT performed. Do not state or imply any "
                "result as if it happened — clearly tell the user nothing "
                "ran and ask if they'd like to try again."
            )

    if should_cancel and should_cancel():
        return "DENIED: request expired."
    try:
        result = meta["function"](**arguments)
    except Exception as e:
        result = f"Error running tool: {e}"

    log_action(tool_name, arguments, result, tier)
    return result