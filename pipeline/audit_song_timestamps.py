import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from blobby_pipeline.key_rotator import rotator

audio_path = Path("output/Epsidoe 4/Yellow_Helmet_On.mp3")

def run(client):
    print("Uploading audio to Gemini for precise timestamp analysis...")
    uploaded = client.files.upload(file=str(audio_path))
    prompt = """
Listen to this audio track carefully.
Provide the EXACT timestamp breakdown of the lyrics and sections from start to end (0:00 to end).
Include:
1. Exact timestamp of each sung lyric / spoken cue.
2. Specifically note:
   - "Yellow helmet on!"
   - "Steer the wheel left!"
   - "Steer the wheel right!"
   - "Spray the water hose!"
   - Chorus start and end
   - Verse 2 (Mommy drives the ambulance / Zoombot scouts ahead / scan to the left / scan to the right / bandage)
   - Chorus 2
   - Freeze challenge (Red light, blue light / 3, 2, 1 / STOP AND FREEZE / UNFREEZE DANCE!)
   - Outro (Mission is done / Hooray / Give a big hug / See you next time / ending music fade)
Format each line as:
[MM:SS.SS - MM:SS.SS] Lyric line
"""

    for model in ["gemini-2.5-flash", "gemini-3.5-flash", "gemini-2.5-pro"]:
        try:
            resp = client.models.generate_content(
                model=model,
                contents=[uploaded, prompt]
            )
            print("=== EXACT SONG TIMESTAMPS FROM GEMINI ===")
            print(resp.text)
            return resp.text
        except Exception as e:
            print(f"Error with {model}: {e}")
    raise RuntimeError("Failed all models")

if __name__ == "__main__":
    rotator.execute_with_failover(run)
