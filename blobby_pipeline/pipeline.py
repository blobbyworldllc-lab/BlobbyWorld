import os
import sys
import json
import uuid
import asyncio
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
import boto3
import edge_tts
from dotenv import load_dotenv
from google.genai import types
from key_rotator import rotator
import character_guard
import budget_guard
import viral_engine
import copyright_guard
import music_engine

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
        system_instruction = f"""
        You are the head creative writer for the 'Blobby World Official' kids channel.
        CANONICAL CHARACTERS (HARD RULE — ZERO DEVIATION):
        - Mom: Loving South Asian / Indian mother with warm golden-tan skin tone, sleek dark brown/black hair in a low ponytail, wearing signature emerald green t-shirt with circular emblem.
        - Boy (Viv): Curious, playful 4-year-old South Asian boy with matching warm golden-tan skin tone, messy dark hair, wearing matching emerald green t-shirt.
        - Blob Friends: Soft, kawaii pastel jelly blobs (pink, yellow, blue, mint, peach) with dot eyes and smiles.

        {copyright_guard.COPYRIGHT_FREE_SYSTEM_DIRECTIVE}

        Goal: 1M+ views retention loop. Tone: Cheerful, fast-paced, educational.
        Output MUST be pure JSON with:
        {{
          "title": "Engaging YouTube Title",
          "description": "SEO optimized description with #KidsSongs #Cartoon tags",
          "voiceover_script": "30-40 second rhythmic, punchy narration",
          "scenes": [
            "Scene 1: 3D Pixar style, South Asian Mom in green shirt and toddler Viv...",
            "Scene 2: 3D Pixar style...",
            "Scene 3: 3D Pixar style...",
            "Scene 4: 3D Pixar style..."
          ]
        }}
        """
        models = [
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.6-flash",
            "gemini-3.7-flash",
            "gemini-3.5-flash",
            "gemini-flash-latest",
            "gemini-3.8-flash",
        ]
        last_err = None
        for model_name in models:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt_idea,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        response_mime_type="application/json"
                    )
                )
                return json.loads(response.text)
            except Exception as e:
                last_err = e
                continue
        if last_err:
            raise last_err
        raise RuntimeError("No text model succeeded.")

    try:
        return rotator.execute_with_failover(_call)
    except Exception as e:
        print(f"[*] Gemini API unavailable ({e}). Generating template storyboard for idea: '{prompt_idea}'...")
        return {
            "title": f"Blobby World: {prompt_idea.title()[:50]}",
            "description": f"Join Mom and Boy in Blobby World! {prompt_idea}. #KidsSongs #Cartoon #BlobbyWorld",
            "voiceover_script": f"Welcome to Blobby World! Today, Mom and Boy are on a wonderful adventure: {prompt_idea}! Look at all the happy smiles and playful moments. Learning and growing together is so much fun!",
            "scenes": [
                f"3D stylized animation, Mom and boy happily starting their adventure with {prompt_idea}, cheerful atmosphere",
                f"3D stylized animation, curious boy discovering exciting surprises related to {prompt_idea}",
                f"3D stylized animation, Mom smiling warmly and helping boy explore {prompt_idea}",
                f"3D stylized animation, joyful celebration with Mom, boy, and cute pastel blob mascots in Blobby World"
            ]
        }

async def generate_audio(text: str, output_path: str):
    # Free high-energy kid voice (en-US-AnaNeural)
    communicate = edge_tts.Communicate(text, "en-US-AnaNeural", rate="+8%")
    await communicate.save(output_path)

def _create_fallback_scene_image(image_prompt: str, output_path: str):
    """Fallback compositor using canonical assets if online image model quota is 0."""
    char_path = SCRIPT_DIR / "assets" / "char_mom.png"
    w, h = 1920, 1080
    bg = Image.new("RGB", (w, h), color=(255, 248, 240)) # Warm pastel warmth
    draw = ImageDraw.Draw(bg)

    if char_path.exists():
        try:
            char_img = Image.open(char_path).convert("RGBA")
            # Fit character image
            char_img.thumbnail((w, h), Image.Resampling.LANCZOS)
            cx = (w - char_img.width) // 2
            cy = (h - char_img.height) // 2
            bg.paste(char_img, (cx, cy), char_img)
        except Exception as e:
            print(f"[!] Error loading character image: {e}")

    # Add scene text banner
    draw.rectangle([(0, h - 140), (w, h)], fill=(74, 144, 226, 220))
    prompt_snippet = image_prompt[:110] + ("..." if len(image_prompt) > 110 else "")
    try:
        font = ImageFont.truetype("arial.ttf", 34)
    except Exception:
        font = ImageFont.load_default()
    draw.text((40, h - 90), f"Blobby World — {prompt_snippet}", fill=(255, 255, 255), font=font)

    bg.save(output_path)

def generate_scene_image(image_prompt: str, output_path: str):
    # Enforce strict canonical character continuity on every single scene prompt
    enforced_prompt = character_guard.enforce_prompt_continuity(image_prompt)
    def _call(client):
        # Try image generation models
        for model_name in ["gemini-3.1-flash-lite-image", "gemini-2.5-flash-image", "gemini-3.1-flash-image", "gemini-3-pro-image"]:
            try:
                if "imagen" in model_name:
                    result = client.models.generate_images(
                        model=model_name,
                        prompt=enforced_prompt,
                        config=dict(number_of_images=1, aspect_ratio="16:9")
                    )
                    for img in result.generated_images:
                        with open(output_path, "wb") as f:
                            f.write(img.image.image_bytes)
                        character_guard.validate_generated_scene(output_path)
                        return True
                else:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=enforced_prompt,
                        config=types.GenerateContentConfig(response_modalities=["IMAGE"])
                    )
                    for part in response.candidates[0].content.parts:
                        if part.inline_data:
                            with open(output_path, "wb") as f:
                                f.write(part.inline_data.data)
                            character_guard.validate_generated_scene(output_path)
                            return True
            except Exception as e:
                err_msg = str(e).lower()
                if "429" in err_msg or "quota" in err_msg or "resource_exhausted" in err_msg:
                    raise e
                continue
        raise RuntimeError("No image model succeeded on this client.")

    try:
        rotator.execute_with_failover(_call)
    except Exception as e:
        print(f"[*] API image generation quota unavailable ({e}). Using canonical visual composer.")
        _create_fallback_scene_image(enforced_prompt, output_path)

    character_guard.validate_generated_scene(output_path)

def render_25d_clip(image_path: str, duration: float, output_path: str):
    # Ken Burns smooth zoom-in; uses low-overhead CPU preset with threads limit for stability
    total_frames = int(duration * 25)
    cmd = [
        "ffmpeg", "-y", "-threads", "2", "-loop", "1", "-i", image_path,
        "-vf", f"scale=1920:1080,zoompan=z='min(zoom+0.0012,1.2)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1920x1080:fps=25",
        "-t", str(duration), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", output_path
    ]
    subprocess.run(cmd, check=True)

def assemble_final_video(scene_clips: list, audio_path: str, bgm_path: str, intro_path: str, output_mp4: str):
    # 1. Concat dynamic scenes
    concat_txt = os.path.join(WORK_DIR, "scenes.txt")
    with open(concat_txt, "w") as f:
        for clip in scene_clips:
            safe_clip = os.path.abspath(clip).replace("\\", "/")
            f.write(f"file '{safe_clip}'\n")

    temp_body = os.path.join(WORK_DIR, "temp_body.mp4")
    subprocess.run(["ffmpeg", "-y", "-threads", "2", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", temp_body], check=True)

    # 2. Add Audio track: Mix Voice narration + 100% Original Synthetic BGM
    body_with_audio = os.path.join(WORK_DIR, "body_audio.mp4")
    if bgm_path and os.path.exists(bgm_path):
        subprocess.run([
            "ffmpeg", "-y", "-threads", "2",
            "-i", temp_body, "-i", audio_path, "-i", bgm_path,
            "-filter_complex",
            "[1:a]volume=1.0[v_voice];[2:a]volume=0.18[v_bgm];[v_voice][v_bgm]amix=inputs=2:duration=first:dropout_transition=2,aformat=sample_rates=44100:channel_layouts=stereo[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", body_with_audio
        ], check=True)
    else:
        subprocess.run([
            "ffmpeg", "-y", "-threads", "2",
            "-i", temp_body, "-i", audio_path,
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-shortest", body_with_audio
        ], check=True)

    # 3. Prepend Trademark Intro with filter_complex to ensure synchronized timestamps and identical sample rates
    if os.path.exists(intro_path):
        subprocess.run([
            "ffmpeg", "-y", "-threads", "2",
            "-i", intro_path, "-i", body_with_audio,
            "-filter_complex",
            "[0:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=25[v0];"
            "[1:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=25[v1];"
            "[0:a]aformat=sample_rates=44100:channel_layouts=stereo[a0];"
            "[1:a]aformat=sample_rates=44100:channel_layouts=stereo[a1];"
            "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            output_mp4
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
    # 1. Permanent Character Continuity Pre-Flight Check (HARD RULE)
    character_guard.verify_preflight()

    # 2. Permanent Budget & Credit Protection Pre-Flight Check
    budget_guard.check_budget_preflight()

    job_id = str(uuid.uuid4())[:8]
    print(f"\n🚀 Starting Pipeline Job: {job_id} for prompt: '{idea}'")

    storyboard = generate_storyboard(idea)

    # 3. Permanent Zero-Copyright & Content ID Pre-Flight Check
    copyright_guard.enforce_copyright_preflight(storyboard)

    audio_file = os.path.join(WORK_DIR, f"{job_id}_voice.mp3")
    print(f"[*] Generating Edge-TTS narration audio...")
    asyncio.run(generate_audio(storyboard["voiceover_script"], audio_file))

    # 4. Generate 100% Original Synthetic Background Music (Zero Copyright)
    duration_per_scene = 7.0  # seconds
    total_body_duration = len(storyboard["scenes"]) * duration_per_scene
    bgm_file = os.path.join(WORK_DIR, f"{job_id}_bgm.wav")
    print(f"[*] Synthesizing 100% original copyright-free BGM...")
    music_engine.generate_background_music(duration_s=total_body_duration, mood="dreamy", out_path=bgm_file)

    scene_clips = []
    for idx, prompt in enumerate(storyboard["scenes"]):
        img_path = os.path.join(WORK_DIR, f"{job_id}_img_{idx}.png")
        clip_path = os.path.join(WORK_DIR, f"{job_id}_clip_{idx}.mp4")
        print(f"[*] Generating scene {idx + 1}/{len(storyboard['scenes'])}...")
        generate_scene_image(prompt, img_path)
        print(f"[*] Rendering 2.5D Ken Burns zoom for scene {idx + 1}...")
        render_25d_clip(img_path, duration_per_scene, clip_path)
        scene_clips.append(clip_path)

    final_mp4 = os.path.join(WORK_DIR, f"final_{job_id}.mp4")
    intro_mp4 = os.path.join(str(SCRIPT_DIR), "assets", "intro_master.mp4")
    print(f"[*] Assembling final video with trademark intro and original BGM soundtrack...")
    assemble_final_video(scene_clips, audio_file, bgm_file, intro_mp4, final_mp4)

    preview_url = upload_to_r2(final_mp4, f"draft_{job_id}.mp4")
    
    # 1M+ Views Viral Metadata Optimization & High-CTR Thumbnail
    viral_meta = viral_engine.optimize_metadata(storyboard["title"], storyboard["description"])
    thumb_path = os.path.join(WORK_DIR, f"thumb_{job_id}.jpg")
    first_scene_img = os.path.join(WORK_DIR, f"{job_id}_img_0.png")
    if os.path.exists(first_scene_img):
        viral_engine.generate_viral_thumbnail(first_scene_img, viral_meta["title"], thumb_path)
    
    meta_path = os.path.join(WORK_DIR, f"job_{job_id}.json")
    with open(meta_path, "w") as f:
        json.dump({
            "job_id": job_id,
            "title": viral_meta["title"],
            "description": viral_meta["description"],
            "tags": viral_meta.get("tags", []),
            "file_path": final_mp4,
            "thumbnail_path": thumb_path if os.path.exists(thumb_path) else "",
            "preview_url": preview_url
        }, f, indent=2)

    budget_guard.record_job_completion()

    try:
        from bot import send_draft_notification
        asyncio.run(send_draft_notification(job_id))
        print(f"[*] Draft review notification sent to your phone via Telegram!")
    except Exception as e:
        print(f"[*] Telegram notification notice: {e}")

    print(f"✅ Job Complete! Draft streaming link: {preview_url}")
    return job_id, preview_url, storyboard["title"]

if __name__ == "__main__":
    import sys
    user_idea = sys.argv[1] if len(sys.argv) > 1 else "Mom and boy discover baby farm animals looking for a nap"
    build_video_job(user_idea)
