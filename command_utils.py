"""Pure command parsing helpers, safe to import in tests."""
import re

def normalized(text):
    return re.sub(r"\s+", " ", text.strip().lower()).rstrip(".!?").strip()

def is_exit_command(text):
    return normalized(text) in {"exit", "quit", "stop", "exit astun", "quit astun", "stop astun", "shutdown astun"}

def is_confirmation(text):
    return bool(text) and normalized(text) in {"yes", "yes please", "go ahead", "confirm", "do it", "sure", "yes go ahead", "yes, go ahead"}

def parse_desktop_command(text):
    text = normalized(text)
    if text in {"screenshot", "take screenshot", "take a screenshot", "take a screenshot please"}:
        return ("screenshot", None)
    match = re.fullmatch(r"(?:please )?(open|close) (.+?)(?: please)?", text)
    if not match:
        return None
    action, app = match.groups()
    app = {"explorer":"file explorer", "calc":"calculator", "vscode":"vs code"}.get(app, app)
    if app not in {"chrome","brave","file explorer","whatsapp","notepad","calculator","youtube","vs code","spotify"}:
        return None
    return action, app
