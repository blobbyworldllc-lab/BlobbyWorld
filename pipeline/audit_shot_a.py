import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from blobby_pipeline.key_rotator import rotator

OUT = Path("pipeline/episodes/ep004/audit_frames")

def audit_shot_a(client):
    frames = sorted(OUT.glob("Shot_A_1s_*.jpg"))
    print(f"Uploading {len(frames)} frames of Shot A...")
    uploaded = [client.files.upload(file=str(f)) for f in frames]
    prompt = """
Look at these 20 sequential 1-second frames from Shot A.
For each frame (index 1 to 20):
Describe what Viv is doing with the fire truck / steering wheel / hose:
- When does Viv lean/steer left?
- When does Viv lean/steer right?
- When does the bubble helmet / water spray happen?
Be very specific about which frame index corresponds to what action.
"""
    resp = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=uploaded + [prompt]
    )
    print("=== SHOT A BREAKDOWN ===")
    print(resp.text)

if __name__ == "__main__":
    rotator.execute_with_failover(audit_shot_a)
