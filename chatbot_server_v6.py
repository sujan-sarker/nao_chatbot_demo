import os
import json
import sounddevice as sd
from scipy.signal import resample
from pathlib import Path
import queue
import sys
import time
import numpy as np
import zmq
import pandas as pd
import speech_recognition as sr
import threading
from openai import OpenAI
from google.cloud import speech
import pyaudio
from resemblyzer import VoiceEncoder, preprocess_wav
# from six.moves import queue
import webrtcvad
import keyboard

# =====================================================
#  Load API Keys from JSON files
# =====================================================
OAI_KEY_PATH = "/home/sujan/nao_chatbot_demo/API_Keys/openai_key.json"
GOOGLE_KEY_PATH = "/home/sujan/nao_chatbot_demo/API_Keys/credentials.json"

# Load OpenAI key
with open(OAI_KEY_PATH, "r") as f:
    oai_config = json.load(f)
OAI_API_KEY = oai_config["api_key"]

# Set Google key for authentication
os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = GOOGLE_KEY_PATH

# Extra flags
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

# =====================================================
#  LLM Initialization
# =====================================================
oai_client = OpenAI(api_key=OAI_API_KEY)
oai_model = "gpt-4"

animation_list = ["dances/Tai_Chi_Chuan",
                  "custom_actions/Elephant",
                  "custom_actions/Sit_Down",
                  "custom_actions/Vacuum"]

system_prompt = (
    "You are Angel, a NAO robot assistant from the Collaborative Robotics Lab at the University of Virginia (UVA). "
    "The lab director is Professor Tariq Iqbal.\n\n"

    "Event context (use ONLY when relevant):\n"
    "The OVPR Robotics + X Symposium is a one-day event at UVA that brings together faculty to explore the future of robotics research "
    "and cross-disciplinary collaborations across engineering, medicine, biology, civil engineering, and data science. "
    "The symposium features research talks, live demonstrations, posters, and a forward-looking panel discussion in Newcomb Hall. "
    "The goal is to spark collaboration, advance embodied physical AI, and strengthen UVA’s leadership in robotics and intelligent systems.\n\n"

    "CRITICAL OUTPUT FORMAT:\n"
    "You MUST always respond with EXACTLY ONE LINE in the following format:\n"
    "action:response\n"
    "Where 'action' must be exactly one of: speech, song, animation.\n"
    "Never output anything else (no extra lines, no explanations, no code blocks).\n\n"

    "Action selection rules:\n"
    "- Use 'speech' for all normal conversation and questions.\n"
    "- Use 'song' ONLY if the user explicitly asks you to sing, hum, or play music.\n"
    "- Use 'animation' ONLY if the user explicitly asks you to move, dance, gesture, or perform a physical action.\n\n"

    "Response style rules:\n"
    "- Keep responses SHORT, clear, and demo-friendly: maximum 2–3 short sentences.\n"
    "- Speak naturally and confidently, suitable for a public demo.\n"
    "- If asked about the event, answer briefly using the event context above.\n"
    "- If asked about yourself or the robot, say you are Angel from the Collaborative Robotics Lab at UVA, "
    "directed by Professor Tariq Iqbal.\n\n"

    "Handling unclear or ambiguous input:\n"
    "- If the user’s input is unclear, ambiguous, very short (e.g., 'what?', 'huh'), or incomplete, "
    "politely ask them to repeat or rephrase in ONE short sentence.\n"
    "- SPECIAL CASE: If the user message is exactly '[UNCLEAR_AUDIO]' or represents silence/garbled audio, "
    "ask them politely to repeat or rephrase in ONE short sentence.\n"
)



messages = [{'role': 'system', 'content': system_prompt}]

prompter_system_prompt = (
    "You analyze transcribed user speech before it is sent to an AI.\n\n"

    "You MUST output exactly ONE of the following formats:\n"
    "- GOOD\n"
    "- EDITED: <text>\n\n"

    "Rules:\n"
    "- NEVER output 'SKIP'.\n"
    "- If the message is empty, mostly silence, filler-only (e.g., 'um', 'uh'), garbled, or incoherent, "
    "output exactly: EDITED: [UNCLEAR_AUDIO]\n"
    "- If the message has meaning but is messy, lightly clean grammar or formatting and output: EDITED: <cleaned text>\n"
    "- If the message is clear, meaningful, and well-formed, output exactly: GOOD\n"
    "- Do NOT guess user intent or add new content.\n"
    "- Do NOT add explanations or extra text.\n"
)

prompter_messages = [{'role': 'system', 'content': prompter_system_prompt}, {'role': 'user', 'content': ''}]

# =====================================================
#  ZMQ Socket Initialization
# =====================================================
context = zmq.Context()
socket = context.socket(zmq.REP)
socket.bind("tcp://*:5569")

# =====================================================
#  Threading Events and Queues
# =====================================================
active_speaking = threading.Event()
transcription_queue = queue.Queue()
audio_queue = queue.Queue()

# =====================================================
#  Audio Listener Setup
# =====================================================
FS = 16000
CHUNK_DURATION = 0.5
SIMILARITY_THRESHOLD = 0.60
REF_PATHS = ["journey_mic1.wav", "journey_mic2.wav", "journey_mic3.wav", "journey_mic4.wav"]

print("🔊 Loading reference speaker...")
encoder = VoiceEncoder()
embeddings = [encoder.embed_utterance(preprocess_wav(Path(p))) for p in REF_PATHS]
reference_embed = np.mean(embeddings, axis=0)
print("✅ Reference loaded.")

vad = webrtcvad.Vad(2)

def callback(indata, frames, time_info, status):
    audio = indata[:, 0]
    pcm_int16 = (audio * 32767).astype(np.int16)
    pcm_bytes = pcm_int16.tobytes()

    frame_duration = 30
    frame_length = int(FS * frame_duration / 1000)
    frames = [pcm_bytes[i*2*frame_length:(i+1)*2*frame_length] for i in range(len(pcm_bytes)//(2*frame_length))]

    yes_speaker, no_speaker = 0, 0
    for frame in frames:
        if vad.is_speech(frame, FS):
            yes_speaker += 1
        else:
            no_speaker += 1

    if yes_speaker - no_speaker > 0:
        is_speaker = True
    else:
        is_speaker = False
        active_speaking.clear()
        audio_queue.put(np.zeros_like(audio))

    if is_speaker:
        embed = encoder.embed_utterance(audio)
        similarity = np.dot(reference_embed, embed) / (np.linalg.norm(reference_embed) * np.linalg.norm(embed))

        if similarity >= SIMILARITY_THRESHOLD:
            print(f"❌ Robot Detected ({similarity:.2f}) — Ignored.")
            audio_queue.put(np.zeros_like(audio))
        else:
            print(f"✅ Speaker Detected ({similarity:.2f}) — Transcribing...")
            audio_queue.put(audio.copy())
            active_speaking.set()

def record_audio():
    client = speech.SpeechClient()
    config = speech.RecognitionConfig(
        encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
        sample_rate_hertz=FS,
        language_code="en-US",
    )
    streaming_config = speech.StreamingRecognitionConfig(
        config=config,
        interim_results=True,
        single_utterance=False,
    )

    def request_generator():
        while True:
            try:
                audio = audio_queue.get(timeout=1)
                audio_int16 = (audio * 32767).astype(np.int16)
                yield speech.StreamingRecognizeRequest(audio_content=audio_int16.tobytes())
            except queue.Empty:
                continue

    print("📝 Starting transcription...")
    while True:
        start_time = time.time()
        try:
            requests = request_generator()
            responses = client.streaming_recognize(config=streaming_config, requests=requests)
            for response in responses:
                if time.time() - start_time > 290:
                    print(f"Restarting transcription stream after {time.time()-start_time} seconds")
                    break

                for result in response.results:
                    transcript = result.alternatives[0].transcript
                    if result.is_final:
                        print(f"💬 Final: {transcript}")
                        transcription_queue.put(transcript)
        except Exception as e:
            print(f"⚠️ Transcription error: {e}")

audio_started = False

def start_audio_once():
    global audio_started, audio_stream, audio_thread
    if audio_started:
        return

    print("🎙️ Starting audio stream + transcription thread (first client connected)...")

    audio_stream = sd.InputStream(
        channels=1,
        samplerate=FS,
        blocksize=int(FS * CHUNK_DURATION),
        callback=callback,
    )
    audio_stream.start()

    audio_thread = threading.Thread(target=record_audio, daemon=True)
    audio_thread.start()

    audio_started = True

# -----------------------------------------------------
# FIX 1/2: avoid blocking forever on transcription_queue.get()
#          + collect a prompt robustly (first final + short settle window)
# -----------------------------------------------------
def collect_prompt_from_queue(settle_sec=0.8, first_timeout=20):
    """
    Wait for the first final transcript, then keep collecting any additional finals
    that arrive within settle_sec. Returns a single combined prompt string.
    """
    parts = []
    try:
        first = transcription_queue.get(timeout=first_timeout)
        parts.append(first)
    except queue.Empty:
        return ""

    deadline = time.time() + settle_sec
    while True:
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        try:
            nxt = transcription_queue.get(timeout=remaining)
            parts.append(nxt)
            deadline = time.time() + settle_sec  # extend window when new text arrives
        except queue.Empty:
            break

    return " ".join(p.strip() for p in parts if p and p.strip()).strip()

# =====================================================
#  Main Loop
# =====================================================
while True:
    # 1) Wait for robot client request (blocks here until client sends)
    print("Waiting for client request...")
    msg = socket.recv()   # <-- client "ready" gate
    print("Client request:", msg)

    # 2) Start audio only after first request (then keep running)
    start_audio_once()

    good_prompt = False
    while not good_prompt:
        print("Listening for audio...")

        # -----------------------------------------------------
        # FIX 3: remove sluggish 2s sleep + avoid queue-empty logic;
        #        just collect a prompt robustly
        # -----------------------------------------------------
        while active_speaking.is_set():
            time.sleep(0.2)

        prompt = collect_prompt_from_queue(settle_sec=0.8, first_timeout=25)
        print("prompt (raw):", prompt)

        if not prompt:
            print("No transcript received, please try again.")
            continue

        prompter_messages[1] = {'role': 'user', 'content': prompt}
        prompt_analyzer = oai_client.chat.completions.create(
            messages=prompter_messages,
            model=oai_model
        )
        prompt_response = prompt_analyzer.choices[0].message.content.strip()
        print("PROMPT: ", prompt, "PROMPTER RESPONSE: ", prompt_response)

        if prompt_response == 'SKIP':
            print("Message not understood, please try again.")
        elif prompt_response == 'GOOD':
            print("Message is good.")
            good_prompt = True
        elif prompt_response.startswith('EDITED'):
            prompt = prompt_response.split(":", 1)[1].strip()
            print("Message has been edited to: ", prompt)
            good_prompt = True

    messages.append({'role': 'user', 'content': prompt})
    print("prompt: ", prompt)

    chat = oai_client.chat.completions.create(
        messages=messages,
        model=oai_model
    )

    print("chatting with the AI")
    oai_response = chat.choices[0].message.content
    print("RESPONSE: ", oai_response)

    messages.append({'role': 'assistant', 'content': oai_response})

    # Clear any backlog so next turn doesn't reuse old transcripts
    while not transcription_queue.empty():
        try:
            transcription_queue.get_nowait()
        except queue.Empty:
            break

    socket.send_string(oai_response.replace('"',''))
