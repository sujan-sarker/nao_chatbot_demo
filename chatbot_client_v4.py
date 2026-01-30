# -*- coding: utf-8 -*-

import zmq
import time
from naoqi import ALProxy
from unidecode import unidecode

DESTINY = "192.168.1.69"
SAM = "192.168.1.35"
JOURNEY = "192.168.1.55"
ANGEL = "192.168.1.35"

ROBOT_IP = ANGEL
PORT = 9559

context = zmq.Context()

print("Connecting to hello world server...")
socket = context.socket(zmq.REQ)
socket.connect("tcp://localhost:5570")

poller = zmq.Poller()
poller.register(socket, zmq.POLLIN)

tts = ALProxy("ALAnimatedSpeech", ROBOT_IP, PORT)

cancel = False

# =====================================================
#  NAOqi-safe string helper (Python2)
# =====================================================
def nao_str(x):
    """
    Return a Python2 'str' (bytes) safe for NAOqi.
    - If unicode -> encode utf-8
    - If str -> return as-is
    - Else -> stringify
    """
    if x is None:
        return "Okay."
    try:
        if isinstance(x, unicode):          # Python2 unicode
            return x.encode("utf-8", "ignore")
        elif isinstance(x, str):            # Python2 bytes
            return x
        else:
            return str(x)
    except Exception:
        return "Okay."

# =====================================================
#  PLACEHOLDERS — implement later
# =====================================================
def handle_song(text):
    print("[SONG] Placeholder | text = {}".format(text))
    # TODO: Implement music playing or humming here
    pass


def handle_animation(text):
    print("[ANIMATION] Placeholder | text = {}".format(text))
    # TODO: Implement animation or gesture playing here
    pass


# =====================================================
#  MAIN LOOP WITH SERVER SYNC
# =====================================================
while not cancel:

    try:
        # Send request only when socket is ready to send (ZMQ REQ socket requires send-recv pattern)
        print("Sending request ...")
        socket.send_string("Continue")

        # Poll socket for incoming reply with timeout (ms)
        while True:
            events = dict(poller.poll(500))  # wait up to 500ms for reply

            if socket in events and events[socket] == zmq.POLLIN:
                raw = socket.recv()
                print("Received raw:", raw)

                # Decode safely
                try:
                    decoded = raw.decode("utf-8", "ignore")
                except Exception:
                    decoded = raw  # fallback if decoding fails

                decoded = decoded.strip()
                print("Decoded clean message:", decoded)

                # Parse action:response format
                if ":" in decoded:
                    action, response_text = decoded.split(":", 1)
                    action = action.strip()
                    response_text = response_text.strip()
                else:
                    action = "speech"
                    response_text = decoded.strip()

                print("Action:", action)
                print("Response Text:", response_text)

                # ROUTING
                if action == "speech":
                    clean_text = response_text.strip()
                    if clean_text == "":
                        clean_text = "Okay."

                    # Convert to ASCII-like bytes safe for NAOqi
                    clean_text = unidecode(clean_text)
                    clean_text = nao_str(clean_text)

                    print("[SPEAK] Saying:", clean_text)
                    tts.say(clean_text)

                elif action == "song":
                    handle_song(response_text)

                elif action == "animation":
                    handle_animation(response_text)

                else:
                    # Fallback to speech if unknown action
                    clean_text = unidecode(response_text.strip())
                    clean_text = nao_str(clean_text)
                    print("[SPEAK-FALLBACK] Saying:", clean_text)
                    tts.say(clean_text)

                # After handling one message, break inner poll loop to send next request
                break

            else:
                # No message yet — can add small sleep or continue polling
                # This prevents CPU spinning
                time.sleep(0.1)

    except KeyboardInterrupt:
        print("Cancelled by user.")
        cancel = True

    except zmq.ZMQError as e:
        print("ZMQ Error: {}. Retrying in 1 second...".format(e))
        time.sleep(1)

    except Exception as e:
        print("Unexpected error: {}. Continuing...".format(e))

print("Client terminated gracefully.")
