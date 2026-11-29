# Local wake standby

Enable **Local wake standby when JARVIS is hidden** and **Keep JARVIS running in the system tray** in Settings. Closing the window keeps local fixed-phrase recognition active. Say “Jarvis” or “Hey Jarvis” to display only the M hologram. With existing microphone and Gemini consent, a short Gemini conversation starts; after inactivity it returns to local standby. The shortcut or tray Show action restores the full window. Microphone mute, permission removal, Emergency Stop and Exit still stop listening.

Standby does not stream microphone audio to Gemini. The application and saved schedules remain available; this is not a claim that the entire desktop process uses no memory. The optional Vosk small English model uses roughly 300 MB at runtime, according to the [official model page](https://alphacephei.com/vosk/models).

Windows can use its installed English recognizer. For a PC without that component, set up the offline fixed-phrase model explicitly from the source directory:

```cmd
.venv\Scripts\python.exe -m pip install -r requirements-wake.txt
.venv\Scripts\python.exe scripts\setup_wake.py
```

The model download is from the official Vosk distribution and is not part of the source archive. No download happens automatically while listening. Wake recognition uses the Windows default microphone; Gemini conversation and its playback continue to use the saved audio-device choices. The default mic should match the desired wake input.
