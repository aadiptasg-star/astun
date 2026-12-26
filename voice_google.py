import speech_recognition as sr
import edge_tts
import asyncio
import pygame
import os
import re


recognizer = sr.Recognizer()

def listen():
    with sr.Microphone() as source:
        print("Listening...")
        recognizer.adjust_for_ambient_noise(source, duration=0.5)

        recognizer.pause_threshold = 1.2
        recognizer.non_speaking_duration = 0.5
        recognizer.dynamic_energy_threshold = False
        try:
            audio = recognizer.listen(source, timeout=8, phrase_time_limit=15)
        except sr.WaitTimeoutError:
            print("Didn't hear anything.")
            return None

    try:
        text = recognizer.recognize_google(audio)
        print(f"You: {text}")
        return text
    except sr.UnknownValueError:
        print("Sorry, I didn't catch that.")
        return None
    except sr.RequestError:
        print("Speech recognition service is unavailable.")
        return None

async def _generate_speech(text, filename="response.mp3"):
    voice = "en-GB-RyanNeural"  # ASTUN's voice — change if you want a different one
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(filename)

def speak(text):
    asyncio.run(_generate_speech(text))

    pygame.mixer.init()
    pygame.mixer.music.load("response.mp3")
    pygame.mixer.music.play()

    while pygame.mixer.music.get_busy():
        pygame.time.Clock().tick(10)

    pygame.mixer.quit()
    os.remove("response.mp3")

def clean_for_speech(text):
    text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)   # **bold**
    text = re.sub(r'\*(.*?)\*', r'\1', text)        # *italic* or bullets
    text = re.sub(r'`(.*?)`', r'\1', text)          # `code`
    text = re.sub(r'#+\s*', '', text)               # headers
    text = re.sub(r'^\s*[-*]\s+', '', text, flags=re.MULTILINE)  # leftover bullets
    text = re.sub(r',\s*sir\b', ' sir', text, flags=re.IGNORECASE)

    pronunciation_fixes = {
        r'\bB\.Tech\b': 'B Tech',
        r'\bM\.Tech\b': 'M Tech',
        r'\bPh\.D\.?\b': 'P H D',
    }
    for pattern, replacement in pronunciation_fixes.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    return text