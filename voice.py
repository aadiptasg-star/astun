import speech_recognition as sr
from faster_whisper import WhisperModel
import edge_tts
import asyncio
import pygame
import os
import re
import io
import time
import threading
import numpy as np
import pyaudio
import tempfile
from astun_config import ROOT


_whisper_model = None
_calibrated = False
recognizer = sr.Recognizer()
MIN_ENERGY_THRESHOLD = 700
recognizer.energy_threshold = MIN_ENERGY_THRESHOLD
recognizer.dynamic_energy_threshold = False
recognizer.pause_threshold = 0.6
recognizer.non_speaking_duration = 0.3

def _init_voice():
    global _whisper_model, _calibrated
    if _whisper_model is None:
        model = os.getenv("WHISPER_MODEL", "small")
        device = os.getenv("WHISPER_DEVICE", "cuda")
        compute = os.getenv("WHISPER_COMPUTE_TYPE", "float16" if device == "cuda" else "int8")
        try:
            candidate = WhisperModel(model, device=device, compute_type=compute)
            list(candidate.transcribe(np.zeros(16000, dtype=np.float32), beam_size=1)[0])
        except Exception:
            if device == "cpu":
                raise
            print("[ASTUN] CUDA Whisper unavailable; trying CPU/int8.")
            candidate = WhisperModel(model, device="cpu", compute_type="int8")
        _whisper_model = candidate
    if not _calibrated:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=1)
        recognizer.energy_threshold = max(recognizer.energy_threshold, MIN_ENERGY_THRESHOLD)
        _calibrated = True

# ---- Barge-in interruption support ----
INTERRUPT_THRESHOLD_MULTIPLIER = 3.0  # how much louder than ambient noise counts as "speaking"
INTERRUPT_CONSECUTIVE_CHUNKS_REQUIRED = 5  # require sustained volume, not a brief spike
INTERRUPT_GRACE_PERIOD_SECONDS = 0.6  # delay before monitoring starts, avoids false triggers right as playback begins
_interrupt_flag = threading.Event()


def _monitor_for_interruption(stop_event, sample_rate=16000, chunk_size=1024):
    """
    Runs on a background thread WHILE ASTUN is speaking. Continuously
    samples the microphone's raw volume level (not full transcription —
    just loudness) and sets _interrupt_flag if it detects the user has
    started talking, so speak() can stop playback immediately.
    """
    pa = pyaudio.PyAudio()
    stream = pa.open(
        format=pyaudio.paInt16, channels=1, rate=sample_rate,
        input=True, frames_per_buffer=chunk_size
    )

    threshold = recognizer.energy_threshold * INTERRUPT_THRESHOLD_MULTIPLIER
    consecutive_loud_chunks = 0

    try:
        while not stop_event.is_set():
            data = stream.read(chunk_size, exception_on_overflow=False)
            audio_data = np.frombuffer(data, dtype=np.int16)
            rms = np.sqrt(np.mean(audio_data.astype(np.float64) ** 2))

            if rms > threshold:
                consecutive_loud_chunks += 1
                if consecutive_loud_chunks >= INTERRUPT_CONSECUTIVE_CHUNKS_REQUIRED:
                    _interrupt_flag.set()
                    break
            else:
                consecutive_loud_chunks = 0
    finally:
        stream.stop_stream()
        stream.close()
        pa.terminate()


def listen():
    _init_voice()
    with sr.Microphone() as source:
        print("Listening...")
        try:
            audio = recognizer.listen(source, timeout=5, phrase_time_limit=10)
        except sr.WaitTimeoutError:
            print("Didn't hear anything.")
            return None

    wav_bytes = audio.get_wav_data()
    audio_buffer = io.BytesIO(wav_bytes)

    try:
        segments, info = _whisper_model.transcribe(
            audio_buffer,
            beam_size=1,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500)
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()

        if not text:
            print("Sorry, I didn't catch that.")
            return None

        print(f"You: {text}")
        return text

    except Exception as e:
        print(f"Whisper transcription failed: {e}")
        return None


async def _generate_speech(text, filename):
    await asyncio.wait_for(edge_tts.Communicate(text, "en-GB-RyanNeural").save(filename), timeout=20)

def speak(text, cancelled=None) -> bool:
    if not text or (cancelled and cancelled()):
        return False
    _interrupt_flag.clear()
    stop_monitor = threading.Event()
    monitor_thread = None
    fd, filename = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        asyncio.run(_generate_speech(text, filename))
        if cancelled and cancelled():
            return False
        pygame.mixer.init()
        pygame.mixer.music.load(filename)
        pygame.mixer.music.play()
        time.sleep(INTERRUPT_GRACE_PERIOD_SECONDS)
        monitor_thread = threading.Thread(target=_monitor_for_interruption, args=(stop_monitor,), daemon=True)
        monitor_thread.start()
        while pygame.mixer.music.get_busy():
            if _interrupt_flag.is_set() or (cancelled and cancelled()):
                pygame.mixer.music.stop()
                return False
            pygame.time.Clock().tick(10)
        return True
    finally:
        stop_monitor.set()
        if monitor_thread:
            monitor_thread.join(timeout=1)
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        try:
            os.remove(filename)
        except OSError:
            pass

def clean_for_speech(text):
    text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    text = re.sub(r'\*(.*?)\*', r'\1', text)
    text = re.sub(r'`(.*?)`', r'\1', text)
    text = re.sub(r'#+\s*', '', text)
    text = re.sub(r'^\s*[-*]\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r',\s*sir\b', ' sir', text, flags=re.IGNORECASE)

    pronunciation_fixes = {
        r'\bB\.Tech\b': 'B Tech',
        r'\bM\.Tech\b': 'M Tech',
        r'\bPh\.D\.?\b': 'P H D',
    }
    for pattern, replacement in pronunciation_fixes.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    return text