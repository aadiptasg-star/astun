def main():
    from faster_whisper import WhisperModel
    
    # Model downloads automatically on first run and caches locally
    model = WhisperModel("small", device="cpu", compute_type="int8")
    
    print("Loading model and transcribing test audio...")
    
    # For now, test with a short recording you already have, or we'll wire mic capture next
    segments, info = model.transcribe("test_audio.wav", beam_size=5)
    
    print(f"Detected language: {info.language} (probability: {info.language_probability:.2f})")
    for segment in segments:
        print(f"[{segment.start:.2f}s -> {segment.end:.2f}s] {segment.text}")


if __name__ == "__main__":
    main()
