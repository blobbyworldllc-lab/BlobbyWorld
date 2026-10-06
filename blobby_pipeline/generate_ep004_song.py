import os
import sys
import json
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from key_rotator import rotator

PROMPT = """
You are a world-class children's music composer and executive producer for YouTube hits like CoComelon, Super Simple Songs, and Danny Go!.

Compose an ultra-infectious, high-energy, thumping educational action song for:
Show: "Blobby World"
Episode 4: "Rescue Team Go! 🚒 (Fire Truck, Ambulance & Police Car Freeze Dance)"
Target Audience: Toddlers (2-5 years) & Parents (who love wholesome values: teamwork, safety, listening, staying calm, and helping others).
Tempo: 128 BPM (driving, punchy 4-on-the-floor beat, heavy synth bass, crisp claps, bouncy brass, playful sound effects).
Total Target Length: ~2 minutes 15 seconds.

Characters:
- Viv: 4-year-old energetic boy wearing emerald-green shirt (#0D7B5F) and a shiny yellow firefighter helmet.
- Mom: Loving South Asian mother wearing emerald-green shirt, gentle, acts as the rescue dispatcher / ambulance driver.
- Zoombot: Friendly Pixar-style rounded white/silver robot companion with glowing cyan scanner eyes, zooming on wheels.
- Pastel Blobs: Cute, harmless bouncy jelly friends needing gentle help.

Musical & Lyrical Requirements:
1. Pure earworm melody: Short, punchy 3-4 word phrases with rhyming couples that 2-year-olds can sing immediately.
2. Built-in physical actions: Steer the wheel, stomp your feet, spray the water hose, siren dance, and the famous FREEZE DANCE mechanic ("STOP AND FREEZE!").
3. Wholesome parent approval: Emphasizes kindness, helping friends in need, staying safe, listening to Mom/helpers, and celebrating teamwork.
4. Structured into:
   - Snappy Hook (0:00 - 0:10)
   - Verse 1: Fire Truck Viv (0:10 - 0:35)
   - Chorus: The Rescue Siren Dance (0:35 - 0:55)
   - Verse 2: Zoombot Drone Scout & Scanner (0:55 - 1:20)
   - Chorus: The Rescue Siren Dance (1:20 - 1:40)
   - Bridge: The Big Freeze Dance Challenge! (1:40 - 2:00)
   - Outro: Mission Accomplished & Big Hug (2:00 - 2:15)

Include production notes: instruments, sound effects (SFX), tempo markers, choreography cues for kids, and 11 distinct visual beat storyboard prompts anchored to 'Blobby World.png' continuity.

Output as clean, formatted text.
"""

def generate():
    def _call(client):
        # Try gemini-2.5-pro or gemini-2.5-flash
        for model in ["gemini-3.5-flash", "gemini-3.5-flash-lite"]:
            try:
                print(f"[*] Querying Gemini model {model}...")
                resp = client.models.generate_content(
                    model=model,
                    contents=PROMPT
                )
                return resp.text
            except Exception as e:
                print(f"[!] Model {model} attempt: {e}")
        raise RuntimeError("All model attempts failed.")

    content = rotator.execute_with_failover(_call)
    
    out_dir = Path(__file__).resolve().parent.parent / "pipeline" / "episodes" / "ep004"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "rescue_team_song_spec.md"
    out_file.write_text(content, encoding="utf-8")
    print(f"✅ Generated master song & production spec at: {out_file}")
    print("\n--- PREVIEW ---\n")
    print(content[:1500])

if __name__ == "__main__":
    generate()
