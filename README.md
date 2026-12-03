# Jarvis Voice Assistant

A hands-free voice assistant for Windows inspired by Iron Man's Jarvis. Say **"hey Jarvis"** and ask a question. Jarvis answers out loud. Ask it to write a program and it saves the script, runs it and **fixes its own errors** until the script works.

This is version 2 of a personal assistant I have been rebuilding since 2025. It taught me a lot about speech pipelines and AI tool use, and it led to my newer [Claude Tray Agent](https://github.com/Leo-deSwardt/claude-tray-agent).

## Features

- **Offline wake word.** Speech recognition runs locally with Vosk, so Jarvis only sends text to the AI after it hears a wake phrase.
- **Tuned for real misheard words.** I logged what the speech model actually heard and added the common mistakes ("hey jaws", "hey jobs") to the wake phrase list.
- **Spoken answers you can interrupt.** Speech runs on its own thread so saying "stop" cuts it off mid-sentence.
- **Conversation mode.** Say "Jarvis start a conversation" to talk freely without a wake phrase each time.
- **Self-healing code generation.** When the answer is Python code, Jarvis names the file, saves it and passes it to `code_fixer.py`. The fixer runs the script, sends any error back to the model and repeats until it runs (up to 10 tries). It can also install missing libraries.
- **Logs.** Everything heard and every chat is saved to `logs/` for debugging.

## How it works

```mermaid
flowchart LR
    Mic["Microphone"] --> Vosk["Vosk speech to text<br/>(offline)"]
    Vosk --> Logic{"Wake phrase or<br/>conversation mode?"}
    Logic -- no --> Mic
    Logic -- yes --> GPT["OpenAI model"]
    GPT -- "plain answer" --> TTS["pyttsx3<br/>text to speech"]
    GPT -- "Python code" --> Save["Save to scripts/"]
    Save --> Fixer["code_fixer.py"]
    Fixer -- "run it" --> Run{"Errors?"}
    Run -- yes --> GPT2["Model fixes the code"] --> Fixer
    Run -- no --> Done["Done sir"]
```

## Voice commands

| Say | What happens |
| --- | --- |
| "Hey Jarvis" then your question | One question and answer |
| "Jarvis start a conversation" | Every sentence goes to Jarvis |
| "Jarvis end conversation" | Back to wake phrase mode |
| "Stop" or "stop talking" | Stops speaking |
| "Exit Jarvis" | Closes the program |

## Setup

Requirements: Windows, Python 3.10+, a microphone and an OpenAI API key.

1. Clone the repo and install the packages:
   ```
   git clone https://github.com/Leo-deSwardt/jarvis-voice-assistant.git
   cd jarvis-voice-assistant
   pip install -r requirements.txt
   ```
2. Download the small English model **vosk-model-small-en-us-0.15** from the [Vosk models page](https://alphacephei.com/vosk/models) and unzip it into this folder.
3. Set your API key (then open a new terminal):
   ```
   setx OPENAI_API_KEY "your-key-here"
   ```
4. Find your microphone's index and set it if it is not 1:
   ```
   python list_mics.py
   setx JARVIS_MIC_INDEX 2
   ```
5. Run it with `run_jarvis.bat` or `python jarvis.py`. You will hear a beep when Jarvis is listening.

## Safety note

The code fixer **runs code written by an AI on your computer** and can install packages from pip. Only use it on your own machine and read generated scripts before you trust them.

## What I would improve next

- Run generated code inside a sandbox or virtual environment.
- Replace the fixed phrase lists with a proper wake word model.
- Let the AI call tools directly instead of only writing scripts. This is the direction I took in Claude Tray Agent.

## Project structure

```
jarvis.py         main loop: listen, wake word, AI, speech
code_fixer.py     runs a script and asks the model to fix errors
list_mics.py      lists microphones and their index numbers
run_jarvis.bat    double-click launcher
```

## Built with

Python, Vosk, PyAudio, pyttsx3 and the OpenAI API.

## Author

**Leo de Swardt** · Robotics and AI graduate · [GitHub](https://github.com/Leo-deSwardt) · [LinkedIn](https://www.linkedin.com/in/leo-de-swardt-14a83b422)
