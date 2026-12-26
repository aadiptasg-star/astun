"""Cloud/local model routing. SDK clients are created only when needed."""
import os
from astun_config import env_flag
from tools import TOOL_REGISTRY, execute_tool

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "phi3")
OLLAMA_KEEP_ALIVE = "30m"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
_gemini_client = None

def init_gemini_chat(system_instruction):
    """Compatibility hook; actual session is created lazily from current history."""
    return None

def _build_gemini_tools(types, allowed_tools):
    declarations = []
    for name, meta in TOOL_REGISTRY.items():
        if allowed_tools is not None and name not in allowed_tools:
            continue
        if name == "execute_python" and not env_flag("ASTUN_ENABLE_UNSANDBOXED_PYTHON"):
            continue
        declarations.append(types.FunctionDeclaration(
            name=name, description=meta["description"],
            parameters={"type":"object", "properties":meta["parameters"],
                        "required":[key for key in meta["parameters"] if not (name == "ensure_adb_connected" and key == "address") and not (name == "describe_webcam" and key == "question")]}
        ))
    return [types.Tool(function_declarations=declarations)] if declarations else []

class ToolTurnError(RuntimeError):
    """An action was attempted; do not retry the user request with another model."""

def _get_gemini_response(messages, system_instruction, confirm_callback=None, allowed_tools=None, should_cancel=None):
    global _gemini_client
    from google import genai
    from google.genai import types
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Gemini API key not configured")
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=20000))
    history = [types.Content(role="model" if m["role"]=="assistant" else "user",
                             parts=[types.Part.from_text(text=m["content"])]) for m in messages[:-1]]
    chat = _gemini_client.chats.create(model=GEMINI_MODEL, history=history,
        config=types.GenerateContentConfig(system_instruction=system_instruction,
             tools=_build_gemini_tools(types, allowed_tools),
             automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
    attempted = False
    try:
        response = chat.send_message(messages[-1]["content"])
        for iteration in range(6):
            if should_cancel and should_cancel():
                raise TimeoutError("Request expired")
            candidates = response.candidates or []
            parts = candidates[0].content.parts if candidates and candidates[0].content else []
            calls = [p.function_call for p in (parts or []) if p.function_call]
            if not calls:
                return (response.text or "I couldn't form a response, sir.").strip()
            if iteration == 5:
                return "I reached the tool-call limit, sir. Some actions may already have completed; please check before retrying."
            results = []
            for call in calls:
                if should_cancel and should_cancel():
                    raise TimeoutError("Request expired")
                attempted = True
                result = execute_tool(call.name, dict(call.args or {}), confirm_callback=confirm_callback,
                                      allowed_tools=allowed_tools, should_cancel=should_cancel)
                results.append(types.Part.from_function_response(name=call.name, response={"result":result}))
            response = chat.send_message(results)
    except Exception as exc:
        if attempted:
            raise ToolTurnError("A tool was attempted but the final response failed. Check the action before retrying.") from exc
        raise

def _get_ollama_response(messages, system_instruction, model=OLLAMA_MODEL):
    import requests
    payload = [{"role":"system","content":system_instruction +
                "\nLocal mode is text-only. Never claim to have used tools or performed actions."}] + messages
    response = requests.post(f"{OLLAMA_BASE_URL}/api/chat",
        json={"model":model,"messages":payload,"stream":False,"keep_alive":OLLAMA_KEEP_ALIVE},
        timeout=(5,90))
    response.raise_for_status()
    return response.json().get("message",{}).get("content","").strip() or "No local model response."

def get_llm_response(messages, system_instruction, mode="auto", confirm_callback=None, allowed_tools=None, should_cancel=None):
    if mode not in {"auto","cloud","local"}:
        raise ValueError("Invalid LLM mode")
    if should_cancel and should_cancel():
        raise TimeoutError("Request expired")
    if mode == "local":
        return _get_ollama_response(messages, system_instruction)
    try:
        return _get_gemini_response(messages, system_instruction, confirm_callback, allowed_tools, should_cancel)
    except ToolTurnError as exc:
        return str(exc)
    except Exception as exc:
        if mode == "cloud" or (should_cancel and should_cancel()):
            raise
        print(f"[ASTUN] Cloud unavailable ({type(exc).__name__}); trying Ollama.")
        try:
            return _get_ollama_response(messages, system_instruction)
        except Exception as local_exc:
            raise RuntimeError("Neither Gemini nor Ollama is available. Check configuration and connectivity.") from local_exc
