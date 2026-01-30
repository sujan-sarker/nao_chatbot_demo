#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
NAO performs a random song:
- Animated intro speech
- Cute cough
- Sings with gentle looping gestures until song ends
- Ends naturally (no forced return to idle)
"""

from naoqi import ALProxy
import time
import sys
import random

# ==========================================
# 🔧 Configuration
# ==========================================
ROBOT_IP = "192.168.1.35"
PORT = 9559

SONG_FILES = [
    "enu_music_song_01.ogg",
    "enu_music_song_lyrics_01.ogg",
    "enu_music_song_02.ogg",
    "enu_music_song_lyrics_02.ogg",
    "enu_music_song_03.ogg",
    "enu_music_song_lyrics_03.ogg",
    "enu_music_song_04.ogg",
    "enu_music_song_05.ogg",
    "enu_music_song_06.ogg"
]

SOUND_DIR = "/data/home/nao/.local/share/PackageManager/apps/dialog_sing/sounds/"
COUGH_FILE = SOUND_DIR + "enu_ono_cough_embarrased_03.ogg"

SAFE_GESTURES = [
    "animations/Stand/Gestures/CalmDown_1",
    "animations/Stand/Gestures/Explain_1",
    "animations/Stand/Gestures/You_1"
]

# ==========================================
# 🚀 Connect to robot
# ==========================================
try:
    tts       = ALProxy("ALAnimatedSpeech", ROBOT_IP, PORT)
    audio     = ALProxy("ALAudioPlayer", ROBOT_IP, PORT)
    anim      = ALProxy("ALAnimationPlayer", ROBOT_IP, PORT)
    audio_dev = ALProxy("ALAudioDevice", ROBOT_IP, PORT)
except Exception as e:
    print("❌ Could not connect to robot:", e)
    sys.exit(1)

try:
    audio_dev.setOutputVolume(80)
except Exception:
    pass

# ==========================================
# 🎲 Step 0 — Randomly choose a song
# ==========================================
INDEX = random.randint(0, len(SONG_FILES) - 1)
MAIN_SONG = SOUND_DIR + SONG_FILES[INDEX]

print("\n🎵 Starting performance...")
print("🎶 Selected Song:", SONG_FILES[INDEX])

# ==========================================
# 🗣️ Step 1 — Animated intro speech
# ==========================================
intro_text = (
    "Hello everyone! ^start(animations/Stand/Gestures/Explain_1) "
    "I'm not very good at singing, but I will try my best. "
    "^wait(animations/Stand/Gestures/Explain_1) "
    "give me a second!"
)
tts_config = {"bodyLanguageMode": "contextual"}
tts.say(intro_text, tts_config)

# ==========================================
# 😅 Step 2 — Play embarrassed cough sound
# ==========================================
print("😅 Playing embarrassed cough...")
cough_id = audio.post.playFile(COUGH_FILE)
while audio.isRunning(cough_id):
    time.sleep(0.2)

# ==========================================
# 🎤 Step 3 — Sing with continuous gestures
# ==========================================
print("🎵 Singing with gentle gestures...")
sound_id = audio.post.playFile(MAIN_SONG)

# Keep looping gestures while the song is playing
gesture_index = 0
while audio.isRunning(sound_id):
    current_gesture = SAFE_GESTURES[gesture_index]
    print("💃 Performing gesture:", current_gesture)
    anim.run(current_gesture)
    time.sleep(0.3)
    # Move to next gesture, loop back at end
    gesture_index = (gesture_index + 1) % len(SAFE_GESTURES)

# ==========================================
# 🎬 Step 4 — Outro (no posture reset)
# ==========================================
outro_text = (
    "Phew! That was fun. "
    "^start(animations/Stand/Gestures/CalmDown_1) "
    "I hope you enjoyed my little performance!"
)
tts.say(outro_text, tts_config)

print("✅ Performance complete — ending naturally after the song.")
