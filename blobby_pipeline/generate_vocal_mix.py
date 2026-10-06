import asyncio
import edge_tts
import subprocess
from pathlib import Path

# Characters:
# Viv: en-US-AnaNeural (cute child voice) or en-US-GuyNeural with pitch shift
# Mom: en-US-JennyNeural (warm, loving female voice)
# Singer: en-US-AriaNeural (expressive)

LINES = [
    ("singer", "Are you ready to help? Rescue Team, GO!"),
    ("viv", "I can help! Put your yellow helmet on!"),
    ("singer", "Steer the wheel left! Steer the wheel right!"),
    ("viv", "Spray the water hose, swoosh swoosh swoosh!"),
    ("singer", "Wooo ooo ooo, hear the siren blow! Rescue Team, GO!"),
    ("mom", "Mommy drives the ambulance, safe and very slow!"),
    ("singer", "Listen to the helpers, listen to the sound... when the siren stops, don't you move around!"),
    ("singer", "STOP AND FREEZE!"),
    ("singer", "UNFREEZE! DANCE!"),
    ("viv", "Mission is done! Everyone is safe, time to shout hooray!"),
    ("mom", "Give a big hug! We're a happy team!")
]

VOICES = {
    "singer": "en-US-AriaNeural",
    "mom": "en-US-JennyNeural",
    "viv": "en-US-AnaNeural"
}

async def generate_vocals():
    out_dir = Path("pipeline/episodes/ep004/vocals_temp")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    audio_files = []
    for idx, (char, text) in enumerate(LINES):
        v = VOICES[char]
        f_path = out_dir / f"line_{idx:02d}_{char}.mp3"
        comm = edge_tts.Communicate(text, v, rate="+10%")
        await comm.save(str(f_path))
        audio_files.append(str(f_path))
        print(f"[*] Generated voice line {idx}: {char} -> {text[:30]}...")

    # Concatenate vocal files
    concat_txt = out_dir / "concat_vocals.txt"
    with open(concat_txt, "w", encoding="utf-8") as out_handle:
        for audio_f in audio_files:
            p = Path(audio_f).resolve().as_posix()
            out_handle.write(f"file '{p}'\n")
    
    vocals_joined = out_dir / "vocals_joined.mp3"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(vocals_joined)], check=True)
    
    # Mix with synthesized instrumental backing track
    bgm_path = "pipeline/episodes/ep004/rescue_soundtrack_128bpm.wav"
    output_mix = "pipeline/episodes/ep004/version_A_synthetic_tts_mix.mp3"
    
    cmd_mix = [
        "ffmpeg", "-y",
        "-i", bgm_path,
        "-i", str(vocals_joined),
        "-filter_complex",
        "[0:a]volume=0.6[bgm];[1:a]volume=1.4[vox];[bgm][vox]amix=inputs=2:duration=first:dropout_transition=2[aout]",
        "-map", "[aout]",
        "-c:a", "libmp3lame", "-b:a", "320k",
        output_mix
    ]
    subprocess.run(cmd_mix, check=True)
    print(f"✅ Generated Version A (TTS + Synthetic Track): {output_mix}")
    return output_mix

if __name__ == "__main__":
    asyncio.run(generate_vocals())
