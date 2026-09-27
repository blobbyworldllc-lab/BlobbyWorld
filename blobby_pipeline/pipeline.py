import os
import json
import uuid
import asyncio
import subprocess
from pathlib import Path
import boto3
import edge_tts
from dotenv import load_dotenv
from google.genai import types
from key_rotator import rotator

# Ensure environment is loaded from script directory
SCRIPT_DIR = Path(__file__).resolve().parent
env_path = SCRIPT_DIR / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

WORK_DIR = os.path.join(str(SCRIPT_DIR), "workspace")
os.makedirs(WORK_DIR, exist_ok=True)

def generate_storyboard(prompt_idea: str) -> dict:
    def _call(client):
        system_instruction = """
        You are the head creative writer for the 'Blobby World Official' kids channel.
        Characters: Recurring Mom (loving, energetic) and Boy (curious, playful).
        Goal: 1M+ views retention loop. Tone: Cheerful, fast-paced, educational.
        Output MUST be pure JSON with:
        {
          "title": "Engaging YouTube Title",
          "description": "SEO optimized description with #KidsSongs #Cartoon tags",
          "voiceover_script": "30-40 second rhythmic, punchy narration",
          "scenes": [
            "Prompt 1: 3D Pixar style, cute boy and smiling mom exploring...",
            "Prompt 2: 3D Pixar style...",
            "Prompt 3: 3D Pixar style...",
            "Prompt 4: 3D Pixar style..."
          ]
        }
        """
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt_idea,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json"
            )
        )
        return json.loads(response.text)

    return rotator.execute_with_failover(_call)

async def generate_audio(text: str, output_path: str):
    # Free high-energy kid voice (en-US-AnaNeural)
    communicate = edge_tts.Communicate(text, "en-US-AnaNeural", rate="+8%")
    await communicate.save(output_path)

def generate_scene_image(image_prompt: str, output_path: str):
    def _call(client):
        result = client.models.generate_images(
            model='imagen-3.0-generate-002',
            prompt=image_prompt + ", 3D stylized animation, vibrant lighting, 8k, soft storybook style",
            config=dict(number_of_images=1, aspect_ratio="16:9")
        )
        for img in result.generated_images:
            with open(output_path, "wb") as f:
                f.write(img.image.image_bytes)
    rotator.execute_with_failover(_call)

def render_25d_clip(image_path: str, duration: float, output_path: str):
    # Ken Burns smooth zoom-in; uses low-overhead CPU preset
    total_frames = int(duration * 25)
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", image_path,
        "-vf", f"scale=1920:1080,zoompan=z='min(zoom+0.0012,1.2)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1920x1080:fps=25",
        "-t", str(duration), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", output_path
    ]
    subprocess.run(cmd, check=True)

def assemble_final_video(scene_clips: list, audio_path: str, intro_path: str, output_mp4: str):
    # 1. Concat dynamic scenes
    concat_txt = os.path.join(WORK_DIR, "scenes.txt")
    with open(concat_txt, "w") as f:
        for clip in scene_clips:
            # Use forward slashes for ffmpeg concat safety on Windows
            safe_clip = os.path.abspath(clip).replace("\\", "/")
            f.write(f"file '{safe_clip}'\n")

    temp_body = os.path.join(WORK_DIR, "temp_body.mp4")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", temp_body], check=True)

    # 2. Add Audio track
    body_with_audio = os.path.join(WORK_DIR, "body_audio.mp4")
    subprocess.run(["ffmpeg", "-y", "-i", temp_body, "-i", audio_path, "-c:v", "copy", "-c:a", "aac", "-shortest", body_with_audio], check=True)

    # 3. Prepend Trademark Intro
    if os.path.exists(intro_path):
        final_join_txt = os.path.join(WORK_DIR, "join.txt")
        with open(final_join_txt, "w") as f:
            f.write(f"file '{os.path.abspath(intro_path).replace('\\', '/')}'\n")
            f.write(f"file '{os.path.abspath(body_with_audio).replace('\\', '/')}'\n")

        try:
            subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", final_join_txt, "-c", "copy", output_mp4], check=True)
        except subprocess.CalledProcessError:
            print("[*] Stream mismatch in copy concat; falling back to re-encode join...")
            subprocess.run([
                "ffmpeg", "-y", "-i", intro_path, "-i", body_with_audio,
                "-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]",
                "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", output_mp4
            ], check=True)
    else:
        import shutil
        shutil.copyfile(body_with_audio, output_mp4)

def upload_to_r2(local_file: str, filename: str) -> str:
    account_id = os.getenv("CF_ACCOUNT_ID", "")
    access_key = os.getenv("CF_R2_ACCESS_KEY", "")
    secret_key = os.getenv("CF_R2_SECRET_KEY", "")
    bucket = os.getenv("CF_BUCKET_NAME", "blobby-previews")
    domain = os.getenv("CF_PUBLIC_DOMAIN", "")

    if not account_id or "your_" in account_id or "xxxx" in domain:
        print("[*] Cloudflare R2 credentials not set or using placeholder. Using local file URI.")
        return f"file:///{os.path.abspath(local_file).replace(os.sep, '/')}"

    try:
        s3 = boto3.client(
            's3',
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key
        )
        s3.upload_file(local_file, bucket, filename, ExtraArgs={'ContentType': 'video/mp4'})
        return f"{domain}/{filename}"
    except Exception as e:
        print(f"[!] R2 upload failed ({e}). Falling back to local file URI.")
        return f"file:///{os.path.abspath(local_file).replace(os.sep, '/')}"

def build_video_job(idea: str):
    job_id = str(uuid.uuid4())[:8]
    print(f"\n🚀 Starting Pipeline Job: {job_id} for prompt: '{idea}'")

    storyboard = generate_storyboard(idea)
    audio_file = os.path.join(WORK_DIR, f"{job_id}_voice.mp3")
    asyncio.run(generate_audio(storyboard["voiceover_script"], audio_file))

    scene_clips = []
    duration_per_scene = 7.0  # seconds
    for idx, prompt in enumerate(storyboard["scenes"]):
        img_path = os.path.join(WORK_DIR, f"{job_id}_img_{idx}.png")
        clip_path = os.path.join(WORK_DIR, f"{job_id}_clip_{idx}.mp4")
        generate_scene_image(prompt, img_path)
        render_25d_clip(img_path, duration_per_scene, clip_path)
        scene_clips.append(clip_path)

    final_mp4 = os.path.join(WORK_DIR, f"final_{job_id}.mp4")
    intro_mp4 = os.path.join(str(SCRIPT_DIR), "assets", "intro_master.mp4")
    assemble_final_video(scene_clips, audio_file, intro_mp4, final_mp4)

    preview_url = upload_to_r2(final_mp4, f"draft_{job_id}.mp4")
    
    # Save manifest for Telegram approval & YouTube publish
    meta_path = os.path.join(WORK_DIR, f"job_{job_id}.json")
    with open(meta_path, "w") as f:
        json.dump({
            "job_id": job_id,
            "title": storyboard["title"],
            "description": storyboard["description"],
            "file_path": final_mp4,
            "preview_url": preview_url
        }, f, indent=2)

    print(f"✅ Job Complete! Draft streaming link: {preview_url}")
    return job_id, preview_url, storyboard["title"]

if __name__ == "__main__":
    import sys
    user_idea = sys.argv[1] if len(sys.argv) > 1 else "Mom and boy discover baby farm animals looking for a nap"
    build_video_job(user_idea)
