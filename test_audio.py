import speech_recognition as sr

def main():
    recognizer = sr.Recognizer()

    with sr.Microphone(sample_rate=16000) as source:
        print("Please speak something...")
        audio = recognizer.listen(source, timeout=5, phrase_time_limit=5)

    print("Recognizing...")
    try:
        text = recognizer.recognize_sphinx(audio)
        print("You said:", text)
    except sr.UnknownValueError:
        print("Could not understand audio")
    except sr.RequestError as e:
        print("Recognition error; {0}".format(e))

if __name__ == "__main__":
    main()
