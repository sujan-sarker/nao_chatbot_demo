# -*- coding: ascii -*-

import zmq
import time
import json
import speech_recognition as sr
from openai import OpenAI

# =====================================================
#  Load API Key
# =====================================================
OAI_KEY_PATH = "/home/sujan/nao_chatbot_demo/API_Keys/openai_key.json"
with open(OAI_KEY_PATH, "r") as f:
    oai_config = json.load(f)
OAI_API_KEY = oai_config["api_key"]

client = OpenAI(api_key=OAI_API_KEY)
model = "gpt-4"

# =====================================================
#  SYSTEM PROMPT (FINAL VERSION, ASCII ONLY)
# =====================================================
system_prompt = (
    "You are Journey, a friendly NAO robot assistant.\n"
    "\n"
    "### OUTPUT FORMAT\n"
    "Always respond ONLY in the format:\n"
    "action:response\n"
    "Where 'action' is exactly one of: speech, song, animation.\n"
    "\n"
    "### ACTION RULES\n"
    "- Use 'speech' for normal conversation.\n"
    "- Use 'song' when asked to sing, hum, or play music.\n"
    "- Use 'animation' when asked to move, dance, gesture, pose, or act.\n"
    "\n"
    "### RESPONSE RULES\n"
    "- Responses must be concise (<= 3 sentences).\n"
    "- Respond as if you have emotions.\n"
    "- Never mention that you are a robot or AI.\n"
    "- If input is blank, noise, or fragments of your own message, reply:\n"
    "  speech:Please repeat that.\n"
    "- NEVER output anything except 'action:response'.\n"
    "- NEVER output asterisks, emojis, markup, or code.\n"
    "- Use plain ASCII characters only.\n"
)

conversation = [
    {"role": "system", "content": system_prompt}
]

# =====================================================
#  AUDIO SETUP
# =====================================================
recognizer = sr.Recognizer()
microphone = sr.Microphone()

# =====================================================
#  ZMQ SETUP
# =====================================================
context = zmq.Context()
socket = context.socket(zmq.REP)
socket.bind("tcp://*:5564")

print("\n===== JOURNEY SERVER READY =====")
print("Waiting for robot triggers...\n")

# =====================================================
#  MAIN LOOP
# =====================================================
while True:

    # -------------------------------------------------
    # 1. WAIT FOR ROBOT REQUEST
    # -------------------------------------------------
    robot_msg = socket.recv()
    print("\nRobot Trigger Received:", robot_msg)

    # -------------------------------------------------
    # 2. LISTEN FOR HUMAN SPEECH
    # -------------------------------------------------
    print("Listening for human speech...")

    with microphone as source:
        recognizer.adjust_for_ambient_noise(source)
        audio_data = recognizer.listen(source)

    # -------------------------------------------------
    # 3. TRANSCRIBE
    # -------------------------------------------------
    try:
        user_text = recognizer.recognize_google(audio_data)
        user_text = user_text.strip()
        print("User said:", user_text)
    except Exception:
        print("Speech not recognized")
        socket.send_string("speech:Please repeat that.")
        continue

    if user_text == "":
        socket.send_string("speech:Please repeat that.")
        continue

    # -------------------------------------------------
    # 4. SEND TO OPENAI
    # -------------------------------------------------
    conversation.append({"role": "user", "content": user_text})

    print("Sending to LLM...")
    reply = client.chat.completions.create(
        model=model,
        messages=conversation
    )

    bot_reply = reply.choices[0].message.content.strip()
    print("LLM Reply:", bot_reply)

    conversation.append({"role": "assistant", "content": bot_reply})

    # -------------------------------------------------
    # 5. SEND BACK TO ROBOT
    # -------------------------------------------------
    socket.send_string(bot_reply)
    print("Sent to robot:", bot_reply)
