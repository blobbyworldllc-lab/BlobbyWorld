import subprocess
import os
from pathlib import Path

video_src = r"output/Episode 6/BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p.mp4"
song_src = r"output/Episode 6/ep006_official_gemini_soundtrack.wav"
out_dir = Path(r"output/Episode 6")
final_out = out_dir / "BlobbyWorld_Episode6_True_Final_Master_1080p.mp4"
work_dir = Path(r"pipeline/episodes/ep006/master_gemini_sync")
work_dir.mkdir(parents=True, exist_ok=True)

print("Building customized soundtrack with dialogue pauses...")

# 1. Slice Song:
# Part 1: Morning & Practice (0.00s to 44.00s)
part1_wav = work_dir / "song_part1_morning.wav"
subprocess.run([
    "ffmpeg", "-y", "-i", song_src,
    "-ss", "0.0", "-t", "44.0",
    "-c:a", "pcm_s16le", "-ar", "48000", str(part1_wav)
], check=True, capture_output=True)

# Part 2: Race Countdown to Finish (44.00s to 145.50s, length 101.50s)
part2_wav = work_dir / "song_part2_race.wav"
subprocess.run([
    "ffmpeg", "-y", "-i", song_src,
    "-ss", "44.0", "-t", "101.5",
    "-c:a", "pcm_s16le", "-ar", "48000", str(part2_wav)
], check=True, capture_output=True)

# 2. Extract Native Video Dialogue & SFX Audio:
video_audio_wav = work_dir / "video_native_audio.wav"
subprocess.run([
    "ffmpeg", "-y", "-i", video_src,
    "-vn", "-c:a", "pcm_s16le", "-ar", "48000", str(video_audio_wav)
], check=True, capture_output=True)

print("Part 1, Part 2, and Video Audio extracted successfully.")

# 3. Assemble Custom Music Track on 155.62s timeline:
# Timeline breakdown:
# 0.00 - 5.04: Intro master chime (silence in music track)
# 5.04 - 72.04: Part 1 music bed (44.0s of music stretched/padded gracefully across 67.0s)
# 72.04 - 81.54 (9.5s): Villain Scheme scene -> COMPLETE SILENCE in music track, dialogue plays!
# 81.54 - 155.62 (74.08s): Part 2 music bed ("3, 2, 1, GO!" race countdown -> finish -> outro)

# Let's construct the music bed using an FFmpeg filtergraph:
# [0] part1_wav (44s), [1] part2_wav (101.5s), [2] video_audio_wav (155.62s)
assembled_audio = work_dir / "final_assembled_soundtrack.wav"

# Filter complex:
# - delay Part 1 by 5.04s: adelay=5040|5040
# - Part 1 plays until 72.04s with a gentle 0.5s fade out at 71.5s
# - Silence from 72.04 to 81.54s for villain talking
# - Part 2 starts at EXACTLY 81.54s: adelay=81540|81540
# - Part 2 ducks by -16dB between 116.54s and 126.54s (haystack lesson)
# - Mix music bed with video native audio:
#   video native audio is muted except:
#   - 0.0 - 5.04s (brand chime): full volume
#   - 29.0 - 34.0s (Viv "Bleh!"): full volume
#   - 72.04 - 81.54s (Villain scheme): full volume (+1.5 dB)
#   - 95.0 - 99.5s (Villain fizzle): full volume
#   - 116.54 - 126.54s (Haystack redemption lesson): full volume (+1.0 dB)

filter_complex = (
    # Music Part 1: delayed by 5.04s, fades out at 71.5s
    "[0:a]adelay=5040|5040,apad=pad_dur=30,afade=t=out:st=71.5:d=0.5[m1];"
    # Music Part 2: delayed by 81.54s (81540ms), ducks during haystack lesson (116.54 to 126.54), fades out at 153.5s
    "[1:a]adelay=81540|81540,"
    "volume='if(between(t,116.5,126.5), 0.15, 1.0)':eval=frame,"
    "afade=t=out:st=153.5:d=2.0[m2];"
    # Combine Music Parts
    "[m1][m2]amix=inputs=2:duration=first:dropout_transition=0[music_bed];"
    # Process Video Native Audio (dialogue and chimes)
    "[2:a]volume='if(lt(t,5.04), 1.0, "
    "if(between(t,28.5,34.0), 1.0, "
    "if(between(t,72.0,81.54), 1.5, "
    "if(between(t,95.0,99.5), 1.0, "
    "if(between(t,116.5,126.54), 1.4, 0.04)))))':eval=frame[diag_sfx];"
    # Master Mix: Music Bed + Dialogues
    "[music_bed][diag_sfx]amix=inputs=2:duration=first:dropout_transition=0,volume=1.2[out_a]"
)

cmd = [
    "ffmpeg", "-y",
    "-i", str(part1_wav),
    "-i", str(part2_wav),
    "-i", str(video_audio_wav),
    "-filter_complex", filter_complex,
    "-map", "[out_a]",
    "-c:a", "pcm_s16le",
    "-ar", "48000",
    "-t", "155.62",
    str(assembled_audio)
]

print("Rendering master audio track...")
res = subprocess.run(cmd, capture_output=True, text=True)
if res.returncode == 0:
    print("SUCCESS! Master audio created:", assembled_audio)
else:
    print("Error creating master audio:", res.stderr[-500:])

# 4. Mux Video with Master Audio
print("Muxing video with final synchronized audio...")
mux_cmd = [
    "ffmpeg", "-y",
    "-i", video_src,
    "-i", str(assembled_audio),
    "-map", "0:v:0",
    "-map", "1:a:0",
    "-c:v", "copy",
    "-c:a", "aac",
    "-b:a", "256k",
    "-ar", "48000",
    "-movflags", "+faststart",
    str(final_out)
]

res_mux = subprocess.run(mux_cmd, capture_output=True, text=True)
if res_mux.returncode == 0:
    print("SUCCESS! Final Master Video assembled at:", final_out)
    print("File size:", final_out.stat().st_size)
else:
    print("Error muxing master video:", res_mux.stderr[-500:])
