"""Explicit, allowlisted desktop commands."""
import os
import subprocess
import shutil
import webbrowser
from datetime import datetime
from pathlib import Path

APP_PATHS = {"chrome":"chrome.exe","brave":"brave.exe","file explorer":"explorer.exe",
             "whatsapp":"whatsapp.exe","notepad":"notepad.exe","calculator":"calc.exe",
             "vs code":"code","spotify":"spotify.exe"}
PROCESS_NAMES = {"chrome":"chrome.exe","brave":"brave.exe","whatsapp":"WhatsApp.exe",
                 "notepad":"notepad.exe","calculator":"CalculatorApp.exe","vs code":"Code.exe","spotify":"Spotify.exe"}

def open_app(app_name):
    app_name = app_name.lower().strip()
    if app_name == "youtube":
        return "Opening YouTube." if webbrowser.open("https://www.youtube.com") else "Could not open YouTube."
    if app_name not in APP_PATHS:
        return f"I don't have {app_name} mapped."
    try:
        command = APP_PATHS[app_name]
        if command.endswith(".exe") and os.name == "nt":
            os.startfile(command)
        else:
            target = shutil.which(command)
            if not target:
                return f"Could not find {app_name} on PATH."
            # VS Code uses a cmd launcher on Windows; fixed trusted executable only.
            if os.name == "nt" and target.lower().endswith(".cmd"):
                os.startfile(target)
            else:
                subprocess.Popen([target], shell=False)
        return f"Opening {app_name}."
    except OSError as exc:
        return f"Couldn't open {app_name}: {exc}"

def take_screenshot():
    import pyautogui
    destination = Path.home() / "Pictures" / "ASTUN_Screenshots"
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"screenshot_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
    pyautogui.screenshot().save(path)
    return f"Screenshot saved to {path}"

def close_app(app_name):
    process = PROCESS_NAMES.get(app_name)
    if not process:
        return "No supported process for that application; close it manually."
    try:
        subprocess.run(["taskkill","/IM",process],shell=False,check=True,capture_output=True,timeout=10)
        return f"Close request sent to {app_name}."
    except (OSError, subprocess.SubprocessError):
        return f"Could not close {app_name} safely."
