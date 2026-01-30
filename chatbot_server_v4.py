"""
Journey NAO Robot Server with Local Speech Recognition

Features:
- Uses local microphone input with PyAudio and SpeechRecognition for transcription.
- Explicit listening control via ZMQ messages:
    * Robot sends "LISTEN" to start audio capture.
    * Robot sends "DONE" after completing its response.
- Audio captured only during listening mode; no continuous listening.
- Conversation history preserved and sent to OpenAI GPT-4 for context-aware responses.
- Responses strictly follow format: action:response (speech, song, animation).
- Structured JSONL logging of events (transcriptions, messages, socket commands) with timestamps.
- Multi-threaded design:
    * Audio capture and transcription thread (using Google Web Speech API locally).
    * ZMQ socket handler thread for robot commands.
    * Main loop for LLM interaction.
- Console prints for debugging and real-time event tracing:
    * Logs ZMQ messages received and sent.
    * Logs transcription results.
    * Logs prompts sent to LLM and LLM responses.
- Designed for clarity, minimal latency, and robust turn-taking in human-robot dialogue.

Requirements:
- OpenAI API key loaded from local JSON file.
- Python packages: speechrecognition, pyaudio, openai, zmq.

"""

import os
import json
import time
import queue
import threading
import zmq
import speech_recognition as sr
from openai import OpenAI

# =====================================================
# CONFIG
# =====================================================
LOG_PATH = "conversation_log.jsonl"

OAI_KEY_PATH = "/home/sujan/nao_chatbot_demo/API_Keys/openai_key.json"

# =====================================================
# ENV + KEYS
# =====================================================
with open(OAI_KEY_PATH) as f:
    OAI_API_KEY = json.load(f)["api_key"]

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

# =====================================================
# LOGGING (STRUCTURED)
# =====================================================
def log_event(event, payload):
    record = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "event": event,
        "payload": payload
    }
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")

# =====================================================
# OPENAI
# =====================================================
oai_client = OpenAI(api_key=OAI_API_KEY)
oai_model = "gpt-4"

system_prompt = (
    "You are Journey, a helpful NAO robot assistant. Always respond in the format:\n"
    "action:response\n"
    "Where 'action' must be exactly one of the following: speech, song, animation.\n"
    "\n"
    "Use the following rules:\n"
    "- If the user is asking to talk, answer normally → use action 'speech'.\n"
    "- If the user is asking you to sing, hum, or play music → use action 'song' and set response to something like 'sing a song'.\n"
    "- If the user is asking you to move, dance, perform an animation, gesture, stand, sit, act, or do a physical behavior → use action 'animation' and set response to something like 'perform the animation'.\n"
    "\n"
    "NEVER output anything outside this format. No extra text, no codes, no explanations.\n"
    "Your final output must ALWAYS be exactly:\n"
    "action:response\n"
    "\n"
    "Responses should be concise (max 3 sentences)."
)

messages = [{"role": "system", "content": system_prompt}]

# =====================================================
# ZMQ
# =====================================================
context = zmq.Context()
socket = context.socket(zmq.REP)
socket.bind("tcp://*:5570")

# =====================================================
# THREADING & QUEUES
# =====================================================
transcription_queue = queue.Queue()
listening_mode = threading.Event()

# =====================================================
# AUDIO LISTENER & TRANSCRIPTION (local PyAudio + speech_recognition)
# =====================================================
recognizer = sr.Recognizer()
mic = sr.Microphone(sample_rate=16000)

def listen_and_transcribe():
    with mic as source:
        recognizer.adjust_for_ambient_noise(source)
        print("🎧 Microphone ready, waiting for LISTEN command...")
        while True:
            listening_mode.wait()  # Wait until LISTEN command received
            print("🎙️ Listening for speech...")
            try:
                audio = recognizer.listen(source, timeout=10, phrase_time_limit=15)
                text = recognizer.recognize_google(audio)
                print(f"🗣️ Transcribed: {text}")
                log_event("transcription_final", {"text": text})
                transcription_queue.put(text)
                listening_mode.clear()  # Stop listening after phrase complete
            except sr.WaitTimeoutError:
                print("⌛ Listen timeout, no speech detected.")
                listening_mode.clear()
            except sr.UnknownValueError:
                print("❓ Could not understand audio.")
                transcription_queue.put("Please repeat that.")
                listening_mode.clear()
            except Exception as e:
                print(f"⚠️ Transcription error: {e}")
                log_event("transcription_error", {"error": str(e)})
                transcription_queue.put("Please repeat that.")
                listening_mode.clear()

# =====================================================
# ZMQ HANDLER
# =====================================================
def zmq_handler():
    print("🔌 ZMQ handler started, waiting for messages...")
    while True:
        msg = socket.recv_string()
        print(f"📥 Received ZMQ message: {msg}")
        log_event("zmq_received", {"msg": msg})

        if msg == "LISTEN":
            listening_mode.set()
            print("✅ Listening mode enabled.")
            socket.send_string("ACK")

        elif msg == "DONE":
            print("✅ Received DONE command.")
            socket.send_string("ACK")

        else:
            print(f"❓ Unknown command received: {msg}")
            socket.send_string("UNKNOWN")

# =====================================================
# MAIN LOOP
# =====================================================
def main_loop():
    print("🤖 Journey main loop started, waiting for transcriptions...")
    while True:
        text = transcription_queue.get()
        print(f"💬 User said: {text}")
        log_event("user_message", {"text": text})

        # Append user message to conversation history
        messages.append({"role": "user", "content": text})

        print("🔮 Sending prompt to LLM...")
        chat = oai_client.chat.completions.create(
            model=oai_model,
            messages=messages
        )

        response = chat.choices[0].message.content.strip()
        print(f"📝 LLM response: {response}")
        messages.append({"role": "assistant", "content": response})

        log_event("assistant_message", {"text": response})
        print("📤 Sending response back via ZMQ.")
        socket.send_string(response.replace('"', ''))

# =====================================================
# START THREADS AND MAIN LOOP
# =====================================================
threading.Thread(target=listen_and_transcribe, daemon=True).start()
threading.Thread(target=zmq_handler, daemon=True).start()

print("🤖 Journey server running with local speech recognition...")

main_loop()
