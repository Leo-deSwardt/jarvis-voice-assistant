"""Prints every input device with its index. Put the right index in the
JARVIS_MIC_INDEX environment variable (default is 1)."""
import pyaudio

audio = pyaudio.PyAudio()
for i in range(audio.get_device_count()):
    info = audio.get_device_info_by_index(i)
    if info.get("maxInputChannels", 0) > 0:
        print(f"Microphone with index {i}: {info['name']}")
audio.terminate()
