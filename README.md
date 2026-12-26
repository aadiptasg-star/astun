# ASTUN

**A modular, voice-enabled, agentic personal AI assistant for Windows.**

ASTUN combines natural-language interaction, cloud and local LLM inference, retrieval-augmented generation (RAG), persistent user facts, computer vision, and cross-device automation. Unlike a conventional chatbot, ASTUN can translate natural-language requests into tool calls, execute supported actions, and report their results through a voice-driven desktop interface.

Developed by **Aadipta Sengupta** as a personal AI engineering project.

> **Project status:** Advanced personal-use prototype. ASTUN is designed for trusted local environments; it is not a production-grade remote administration service.

## Features

| Capability | Implementation |
| --- | --- |
| Speech recognition | Faster-Whisper with NVIDIA CUDA/FP16 acceleration and CPU fallback |
| Voice synthesis | Microsoft Edge TTS neural speech, including playback interruption |
| AI reasoning | Google Gemini, with an optional Ollama text-only fallback |
| Agentic execution | 24 registered tools, structured tool calls and permission checks |
| Persistent memory | SQLite storage for user-defined facts |
| Personal knowledge | PDF/TXT ingestion, embeddings, ChromaDB semantic retrieval and grounded responses |
| Desktop automation | Launch applications, request application closure, capture screenshots |
| Computer vision | OpenCV webcam snapshots analyzed by Gemini |
| Android automation | ADB-based device diagnostics, contact lookup and supported actions |
| Smart television control | Amazon Fire TV and compatible Panasonic Viera devices |
| Desktop interface | PyQt5 animated state indicator, transcripts, subtitles and execution preview |
| Mobile backend | Authenticated FastAPI endpoints for text-based interaction and selected diagnostics |

The desktop assistant supports voice conversations and tool execution. The mobile backend is implemented separately and does not require the desktop GUI or speech-processing stack to be running. A dedicated mobile frontend is not included.

## Architecture

```mermaid
flowchart TD
    Mic[Microphone] --> STT[Faster-Whisper]
    STT --> Core[Desktop assistant worker]
    Core --> GUI[PyQt5 interface]
    Core --> TTS[Edge TTS]
    TTS --> Audio[Audio playback]
    Client[Trusted remote client] --> API[FastAPI + bearer authentication]
    API --> Bridge[Mobile bridge]
    Core --> Memory[(SQLite facts)]
    Bridge --> Memory
    Core --> RAG[Knowledge retrieval]
    Bridge --> RAG
    RAG --> Vector[(ChromaDB)]
    RAG --> Embed[Gemini embeddings]
    Core --> Router[LLM routing]
    Bridge --> Cloud[Gemini]
    Router --> Cloud
    Router --> Local[Ollama text-only]
    Cloud --> Registry[Tool registry and permission checks]
    Registry --> Tools[File operations / Android / TV / Webcam]
    Core --> Desktop[Allowlisted desktop commands]
```

The Qt worker runs independently of the graphical interface and communicates through signals. Cloud function calls are handled explicitly rather than delegated to unrestricted automatic function execution. The desktop routing layer supports cloud, local and automatic fallback modes; remote chat currently uses Gemini.

## Technology stack

- **Language:** Python
- **Generative AI:** Google GenAI SDK, Gemini, Ollama
- **Speech:** Faster-Whisper, CTranslate2, SpeechRecognition, PyAudio, Edge TTS, Pygame
- **Data:** SQLite, ChromaDB, pypdf
- **Vision:** OpenCV; an experimental YOLO script is included separately
- **Desktop:** PyQt5, PyAutoGUI, Windows process controls
- **Device integration:** Android Debug Bridge (ADB), Panasonic Viera remote-control library
- **Backend:** FastAPI, Uvicorn, Pydantic
- **Configuration and testing:** python-dotenv, Python unittest

## Registered tools

The LLM tool registry contains 24 functions. Desktop shortcuts are handled separately.

| Category | Tools |
| --- | --- |
| General and file operations | `get_current_time`, `execute_python`, `read_file`, `write_file`, `undo_last_change` |
| Vision | `describe_webcam` |
| Android | `search_contacts`, `place_call`, `get_battery_status`, `get_network_status`, `get_foreground_app`, `set_bluetooth`, `list_adb_devices`, `cleanup_stale_adb_sessions`, `ensure_adb_connected` |
| Fire TV | `control_tv_power`, `launch_tv_app`, `control_tv_volume`, `navigate_tv`, `search_netflix`, `search_spotify`, `open_netflix_and_search` |
| Panasonic Viera | `control_viera_power`, `control_viera_volume` |

Some tools require local confirmation, configured hardware, or enabled permissions. Netflix and Spotify search functions navigate to search results; they do not guarantee automatic playback. Arbitrary Python execution is disabled by default and is not sandboxed when enabled.

## Getting started

### Prerequisites

- Windows 11 or a compatible Windows environment
- Python 3.13 (the development environment used Python 3.13.14)
- A microphone and audio output device for voice interaction
- Internet access and a Gemini API key for cloud AI
- An NVIDIA GPU and compatible CUDA/cuDNN libraries for GPU inference (optional CPU fallback)
- Ollama and a downloaded model for local text inference (optional)
- Android Platform Tools and authorized devices for ADB integrations (optional)
- Compatible network-connected TVs for television control (optional)

ASTUN was developed on an ASUS TUF A15 with an NVIDIA RTX 3050 Laptop GPU (4 GB VRAM). Other hardware configurations have not been comprehensively verified.

### 1. Clone the repository

From the repository page, copy the HTTPS clone URL. In PowerShell:

```powershell
git clone <repository-url>
cd ASTUN
```

### 2. Create the virtual environment

For a new installation:

```powershell
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m pip install -r requirements_mobile.txt
.\venv\Scripts\python.exe -m pip check
```

The mobile requirements are needed only for the optional REST API. For an existing working installation, retain the environment and update only missing or incompatible dependencies. GPU users must ensure the appropriate NVIDIA runtime DLLs are available; the Windows launcher supports the pip-installed CUDA library directories when present. The first Whisper run may download model files.

### 3. Configure environment variables

```powershell
Copy-Item .env.example .env
notepad .env
```

Use the supplied template. Set only what is required for your environment; **never commit the populated `.env`**.

| Environment variable | Purpose / default |
| --- | --- |
| `GEMINI_API_KEY` | Gemini cloud API credential |
| `ASTUN_LLM_MODE` | `auto`, `cloud` or `local`; desktop default is `auto` |
| `GEMINI_MODEL` | `gemini-flash-latest` |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` |
| `OLLAMA_MODEL` | `phi3` |
| `WHISPER_MODEL` | `small` |
| `WHISPER_DEVICE` | `cuda` or `cpu` |
| `WHISPER_COMPUTE_TYPE` | `float16` for CUDA, `int8` for CPU |
| `KB_FOLDER` | Local document directory; default `knowledge_base` |
| `ASTUN_ALLOWED_ROOTS` | Semicolon-separated approved absolute folder paths; default `workspace` |
| `ASTUN_ENABLE_UNSANDBOXED_PYTHON` | `0` by default; leave disabled unless explicitly accepting the risks |
| `ADB_PATH` | ADB executable or `adb` on PATH |
| `ASTUN_PHONE_SERIAL` | Optional explicit Android device identifier |
| `FIRE_TV_ADDRESS` | Optional Fire TV ADB endpoint |
| `VIERA_TV_IP` | Optional Panasonic Viera address |
| `ASTUN_API_TOKEN` | Private mobile API bearer token, at least 32 characters |
| `ASTUN_CHAT_TIMEOUT` | Mobile request timeout in seconds; default `30` |

For CPU-only speech recognition, set both `WHISPER_DEVICE=cpu` and `WHISPER_COMPUTE_TYPE=int8`. For Android integrations, authorize your own device and verify it using `adb devices`; specify the phone serial if multiple devices are connected.

### 4. Launch ASTUN

```powershell
.\venv\Scripts\python.exe main.py
```

Or use `Launch_Astun.bat`.

Wait for the greeting to finish before speaking. Remain quiet during microphone calibration. For a text-only diagnostic interface:

```powershell
.\venv\Scripts\python.exe test_chat.py
```

### Example voice commands

- "What time is it?"
- "Remember that my favourite instrument is guitar."
- "What is my favourite instrument?"
- "Open Notepad."
- "Take a screenshot."
- "What is the battery level of my phone?"
- "Describe what you can see."
- "Launch YouTube on the TV."
- "Exit."

Hardware-specific requests depend on device connectivity and permissions. Sensitive actions prompt for approval; answer clearly or decline. Use headphones where possible to reduce speaker-to-microphone feedback.

## Personal knowledge base (RAG)

Create the folder configured by `KB_FOLDER` and add PDF or plain-text documents that you are authorized to process. Build the index:

```powershell
New-Item -ItemType Directory -Force knowledge_base
.\venv\Scripts\python.exe build_kb.py
```

ASTUN extracts text, splits it into 500-word chunks with a 50-word overlap, generates Gemini embeddings and stores them in a persistent ChromaDB collection. The assistant retrieves up to three relevant chunks for a query. Rebuilds stage a new collection before switching the active index; previous collections are retained, so disk use may grow.

Document excerpts and embedding inputs may be sent to Gemini. Do not index confidential documents unless you accept that data flow.

## Local model inference

Install and start Ollama, then download the model configured in `.env` (the default is `phi3`):

```powershell
ollama pull phi3
ollama serve
```

If Ollama is already running, do not start a second server. Set `ASTUN_LLM_MODE=local` for local text generation or `auto` for cloud-first fallback.

Local mode supports conversation, not the Gemini function-calling workflow. Edge TTS, cloud embeddings and Gemini vision still need internet access. ASTUN is **not** a fully offline assistant.

## Mobile REST API

Start the private backend from the project root:

```powershell
.\venv\Scripts\python.exe -m uvicorn mobile_api.server:app --host 127.0.0.1 --port 8000
```

Or run `Start_Mobile_API.bat`.

| Method | Endpoint | Authentication | Description |
| --- | --- | --- | --- |
| GET | `/health` | None | API liveness |
| GET | `/status` | Bearer token | Core readiness, version and active conversation count |
| POST | `/chat` | Bearer token | Model response and conversation identifier |

Generate a random token locally if you have not configured one:

```powershell
.\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Store it only in the private `.env` as `ASTUN_API_TOKEN`. Then start or restart the API. In a second PowerShell window:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
$token = Read-Host "Enter ASTUN API token"
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod http://127.0.0.1:8000/status -Headers $headers
$result = Invoke-RestMethod -Method Post `
    -Uri http://127.0.0.1:8000/chat `
    -Headers $headers -ContentType "application/json" `
    -Body (@{ message = "What time is it?" } | ConvertTo-Json)
$result
Remove-Variable token, headers
```

Reuse the returned `conversation_id` in a later JSON request to retain context during the server's lifetime. The API accepts messages up to 4,000 characters, maintains up to 20 in-memory conversations, and limits tools to low-risk diagnostics. Its shared-memory command remains available. The API is not a multi-user isolation layer, and interactive API docs are disabled by design.

Keep the server bound to localhost. Only use a trusted, authenticated private network and encrypted transport if remote access is required. Do not expose it directly to the public internet.

## Safety and privacy

ASTUN implements a permission-aware tool dispatcher, explicit approval for sensitive and modifying actions, restricted file roots, backup and integrity-aware undo for tracked writes, and redacted action logs. It also blocks fallback replay after a tool has been attempted and restricts mobile tool access.

These safeguards are not a sandbox or a formal security guarantee. A user-approved Python subprocess, if enabled, runs with the permissions of the Windows user. The repository should never contain private credentials, personal memory, indexed documents, backups, action histories or real home-network configuration. Review [SECURITY.md](SECURITY.md) before enabling device or filesystem access.

## Project layout

```text
ASTUN/
├── main.py                 # Desktop entry point and Qt threading
├── assistant.py            # Voice loop and command orchestration
├── visual.py               # PyQt5 interface
├── voice.py                # Speech recognition and synthesis
├── voice_google.py         # Earlier speech implementation
├── llm_interface.py        # Gemini/Ollama routing and function calls
├── tools.py                # Registry, permissions and device integrations
├── desktop.py              # Allowlisted desktop actions
├── personality.py          # Personality and system instructions
├── astun_config.py         # Environment-based configuration
├── command_utils.py        # Command parsing
├── memory.py               # SQLite facts
├── knowledge.py            # RAG pipeline
├── build_kb.py             # Knowledge-base indexing entry point
├── mobile_api/             # REST API, auth, schemas and bridge
├── tests/                 # Isolated maintenance regression tests
├── test_chat.py            # Interactive text smoke-test script
├── requirements.txt
├── requirements_mobile.txt
├── Launch_Astun.bat
├── Start_Mobile_API.bat
├── .env.example
├── .gitignore
├── SECURITY.md
└── README.md
```

## Testing

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
.\venv\Scripts\python.exe -m pip check
```

The maintenance suite contains 14 isolated regression tests for parsing, memory, file boundaries, undo, tool permissions, model fallback and basic retrieval behavior. It does not exercise actual devices, API quotas, GPU drivers or the microphone. Hardware and live-service smoke tests must be performed on the target machine. The separate `test_vision.py`, `test_whisper.py` and `test_tools.py` are manual diagnostics, not a complete automated integration suite.

## Known limitations and roadmap

- Improve speech onset detection and barge-in capture; interruption currently stops playback without preserving the triggering audio.
- Improve end-to-end device reliability and add hardware integration tests.
- Add offline speech synthesis, local embeddings and compatible local-model tool calling.
- Persist chat history separately from user facts.
- Add a dedicated mobile frontend and a secure remote approval workflow.
- Strengthen filesystem isolation and replace unsandboxed execution with a properly isolated runner.
- Gradually split the tool module into focused integrations as the system grows.

## Author

**Aadipta Sengupta** — B.Tech Computer Science and Engineering

ASTUN is an independently developed personal AI assistant and a portfolio project demonstrating applied generative AI, agentic systems, speech processing, RAG, desktop software and backend engineering.
