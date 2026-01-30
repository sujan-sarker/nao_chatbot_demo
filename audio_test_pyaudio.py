import speech_recognition as sr

r = sr.Recognizer()
mic = sr.Microphone(sample_rate=16000)

print("🎙️ Ready. Speak something... (Ctrl+C to exit)")

while True:
    try:
        with mic as source:
            r.adjust_for_ambient_noise(source, duration=0.5)
            audio = r.listen(source)

        print("🧠 Transcribing...")
        text = r.recognize_google(audio)
        print("💬 You said:", text)

    except sr.UnknownValueError:
        print("❌ Could not understand audio")
    except KeyboardInterrupt:
        print("\n👋 Exiting")
        break
    except Exception as e:
        print("⚠️ Error:", e)
