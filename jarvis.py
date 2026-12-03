"""Jarvis: a wake-word voice assistant for Windows.

Listens to the microphone with Vosk (offline speech recognition) and wakes
up on phrases like "hey Jarvis". The request is sent to an OpenAI model and
the answer is spoken with pyttsx3. If the answer contains Python code, the
code is saved to scripts/ and handed to code_fixer.py, which runs it and
asks the model to repair it until it runs without errors.

Note: no stop words. You must use a wake phrase before asking a question,
or turn on conversation mode.
"""
import datetime
import json
import os
import re
import string
import subprocess
import sys
import threading
import time
import winsound

import openai
import pyaudio
import pyttsx3
from vosk import KaldiRecognizer, Model

# --- Config ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "vosk-model-small-en-us-0.15")
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
CODE_FIXER = os.path.join(BASE_DIR, "code_fixer.py")

OPENAI_MODEL = "gpt-4o"
# Run list_mics.py to find your microphone's index.
MIC_INDEX = int(os.environ.get("JARVIS_MIC_INDEX", "1"))
RATE = 16000
CHUNK = 1024

# --- Phrases ---
# Vosk's small model often mishears "hey Jarvis", so this list also covers
# the mistakes it made most often in testing ("hey jaws", "hey jobs" ...).
KEYPHRASES = [
    "hey jarvis", "hey jaws", "he jarvis", "hey jarvas", "hey jobes",
    "page others", "drove others", "hey jobs", "hey jarva", "ok jarvis",
    "hello jarvis", "jarvis please", "yo jarvis", "jarvis wake up",
    "jarvis are you there", "jarvis listen", "jarvis come on",
    "jarvis i need you", "jarvis help me", "jarvis can you hear me",
    "jarvis respond", "hey there jarvis", "ok buddy jarvis", "wake up jarvis",
    "excuse me jarvis", "hi jarvis", "listen jarvis", "jarvis come here",
    "hey drones", "hey draws", "he draws", "he jones", "he jobs",
]

EXIT_COMMANDS = {
    "exit terminal", "exit a terminal", "exit the terminal",
    "exit the jarvis terminal", "exit jarvis terminal", "exit jarvis",
}

STOP_COMMANDS = {"stop speaking", "shut up jarvis", "stop talking", "stop", "stop jarvis"}

START_CHAT_PHRASES = [
    "jarvis start a conversation", "jarvis start conversation", "jarvis start chat",
    "jarvis start a chat", "java start a conversation", "java start conversation",
    "java start chat",
]

END_CHAT_PHRASES = [
    "jarvis stop conversation", "jarvis stop chat", "jarvis end conversation",
    "jarvis end chat", "jarvis close chat", "jarvis close conversation",
    "java stop conversation", "java stop chat", "java end conversation",
    "java end chat",
]

JUNK_WORDS = {
    "um", "uh", "huh", "hmm", "mmm", "eh", "ah", "oh", "yo", "ugh", "what",
    "hm", "ok", "okay", "i'm", "he", "him", "i am", "i'm not sure",
    "i don't know", "i dunno", "let me think", "let's see",
    "give me a moment", "just a second", "hold on", "wait a minute",
    "hang on", "one moment please", "let me check", "let me see",
    "let's find out", "i'll get back to you", "i'll look into it",
    "i'll find out for you",
}

message_list = [{
    "role": "system",
    "content": (
        "You are Jarvis, a smart, polite and efficient voice assistant inspired "
        "by Iron Man's Jarvis. Always address the user as 'Sir' unless told "
        "otherwise. You respond with short and concise replies. You speak "
        "calmly, helpfully and stay respectful. Be concise but clear, witty but "
        "professional. If unsure, say so and suggest options. Never respond "
        "inappropriately, break character, or mention OpenAI unless asked. You "
        "assist with tasks, questions, summaries and conversations. If asked "
        "who you are, reply: 'I am Jarvis, your personal AI assistant, always "
        "here to help.' Avoid asking for clarification and do not use filler "
        "phrases. Just figure it out."
    ),
}]

client = None  # created in main() once the API key is checked

# --- Speech output ---
speech_thread = None
stop_speech_flag = threading.Event()


def speak(text):
    """Speak on a background thread so Jarvis keeps listening, and so
    'stop speaking' can interrupt the voice mid-sentence."""

    def speak_worker():
        engine = pyttsx3.init()
        engine.setProperty("rate", engine.getProperty("rate") - 500)
        engine.setProperty("volume", 1.0)
        voices = engine.getProperty("voices")
        engine.setProperty("voice", voices[0].id)

        engine.say(text)
        engine.startLoop(False)

        while engine.isBusy():
            if stop_speech_flag.is_set():
                engine.stop()
                print("🔇 Speech stopped.")
                break
            engine.iterate()
            time.sleep(0.1)

        engine.endLoop()

    global speech_thread
    stop_speech_flag.clear()
    speech_thread = threading.Thread(target=speak_worker, daemon=True)
    speech_thread.start()


def stop_speaking():
    stop_speech_flag.set()


# --- Helpers ---
def log(filename, text):
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(os.path.join(LOGS_DIR, filename), "a", encoding="utf-8") as f:
        f.write(text + "\n")


def jarvis_called(text):
    return any(phrase in text for phrase in KEYPHRASES)


# --- AI ---
def ask_ai(prompt):
    """Send the prompt (with the conversation so far) to the model. Speak
    the answer, or save and fix it if the answer is a Python script."""
    print("Please wait a moment...")
    message_list.append({"role": "user", "content": prompt})

    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=message_list,
        max_tokens=1000,
        temperature=0,
    )
    output = response.choices[0].message.content
    message_list.append({"role": "assistant", "content": output})
    log("chat_log.txt", f"User: {prompt}\nassistant: {output}\n")

    match = re.search(r"```python(.*?)```", output, re.DOTALL)
    if match:
        save_and_fix_script(prompt, match.group(1).strip())
    else:
        print(output)
        speak(output)
    return output


def save_and_fix_script(prompt, code):
    """Save generated code under a name the model picks, then run the code
    fixer on it so the saved script actually runs."""
    # Ask the model for a short file name based on what the script does
    name_response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": (
                "You are a helpful assistant who names Python scripts based on "
                "what they do. Return a short, lowercase, underscore-separated "
                "name with no spaces or punctuation. Do not include '.py'."
            )},
            {"role": "user", "content": f"Give me a filename for a script that does this: {prompt}"},
        ],
        max_tokens=10,
        temperature=0,
    )
    raw_name = name_response.choices[0].message.content.strip()
    safe_name = "".join(c for c in raw_name if c in string.ascii_lowercase + string.digits + "_") or "script"
    timestamp = datetime.datetime.now().strftime("%H%M%S")

    os.makedirs(SCRIPTS_DIR, exist_ok=True)
    path = os.path.join(SCRIPTS_DIR, f"{safe_name}_{timestamp}.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    print(f"✅ Script saved as '{path}'")

    print("🔄 Running code fixer...")
    subprocess.run([sys.executable, CODE_FIXER, path])
    speak("Done sir. The script is saved in the scripts folder.")


# --- Main loop ---
def main():
    global client
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("Set the OPENAI_API_KEY environment variable first (see README).")
    if not os.path.isdir(MODEL_PATH):
        sys.exit(f"Vosk model not found at {MODEL_PATH} (see README).")
    client = openai.OpenAI()  # reads OPENAI_API_KEY from the environment

    model = Model(MODEL_PATH)
    recognizer = KaldiRecognizer(model, RATE)
    audio = pyaudio.PyAudio()
    try:
        stream = audio.open(format=pyaudio.paInt16, channels=1, rate=RATE,
                            input=True, input_device_index=MIC_INDEX,
                            frames_per_buffer=CHUNK)
    except Exception as e:
        sys.exit(f"Could not open audio stream: {e}")

    jarvis_active = False
    conversation_mode = False

    winsound.Beep(1000, 250)
    print("🎙️ Listening... Press Ctrl+C to stop.\n")

    try:
        while True:
            data = stream.read(CHUNK, exception_on_overflow=False)
            if not recognizer.AcceptWaveform(data):
                partial = json.loads(recognizer.PartialResult())
                if partial.get("partial"):
                    print("...", partial["partial"], end="\r")
                continue

            text = json.loads(recognizer.Result()).get("text", "").strip().lower()
            if not text:
                continue
            print("You said:", text)
            log("stt_log.txt", text)

            if text in JUNK_WORDS:
                print(f"⚠️ Ignored junk word: {text}")
                continue

            if text in EXIT_COMMANDS:
                print("Exiting terminal...")
                winsound.Beep(1000, 250)
                break

            if text in STOP_COMMANDS:
                stop_speaking()
                continue

            if any(p in text for p in START_CHAT_PHRASES):
                print("🟢 Conversation mode enabled.")
                speak("Sure sir, I'm listening.")
                conversation_mode = True
                continue

            if any(p in text for p in END_CHAT_PHRASES):
                print("🔴 Conversation mode ended.")
                speak("Of course sir. Ending conversation mode.")
                conversation_mode = False
                jarvis_active = False
                continue

            # In conversation mode every sentence goes to the AI
            if conversation_mode:
                ask_ai(text)
                continue

            # Otherwise only the sentence after a wake phrase does
            if jarvis_active:
                ask_ai(text)
                jarvis_active = False
            elif jarvis_called(text):
                jarvis_active = True
                speak("Yes sir")

    except KeyboardInterrupt:
        print("\n🛑 Stopped by user.")
    finally:
        stream.stop_stream()
        stream.close()
        audio.terminate()


if __name__ == "__main__":
    main()
