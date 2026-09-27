import os
import re
from pathlib import Path
from dotenv import load_dotenv
from google import genai

# Load .env file from the script directory or current working directory
env_path = Path(__file__).resolve().parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

class KeyRotator:
    def __init__(self):
        self.keys = []
        # Auto-detect all Gemini keys in environment
        for key, val in os.environ.items():
            if re.match(r"^GEMINI_API_KEY(_\d+)?$", key) and val.strip():
                if val.strip() not in self.keys:
                    self.keys.append(val.strip())
        
        # Fallback to GOOGLE_AI_STUDIO_KEY if no GEMINI_API_KEY found
        if not self.keys:
            for key, val in os.environ.items():
                if re.match(r"^GOOGLE_AI_STUDIO_KEY(_\d+)?$", key) and val.strip():
                    if val.strip() not in self.keys:
                        self.keys.append(val.strip())

        if not self.keys:
            raise ValueError("No GEMINI_API_KEY found in environment variables or .env!")
        
        self.current_idx = 0
        print(f"[*] KeyRotator initialized with {len(self.keys)} Google account keys.")

    def get_client(self) -> genai.Client:
        active_key = self.keys[self.current_idx]
        return genai.Client(api_key=active_key)

    def rotate_key(self):
        prev = self.current_idx
        self.current_idx = (self.current_idx + 1) % len(self.keys)
        print(f"[!] Quota warning: Switching key index {prev} -> {self.current_idx}")

    def execute_with_failover(self, func, *args, **kwargs):
        """Tries running API call; if quota exceeded (429), rotates to next key."""
        attempts = 0
        while attempts < len(self.keys):
            try:
                client = self.get_client()
                return func(client, *args, **kwargs)
            except Exception as e:
                err_msg = str(e).lower()
                if "429" in err_msg or "quota" in err_msg or "resource_exhausted" in err_msg or "rate limit" in err_msg:
                    print(f"Quota reached on key #{self.current_idx}. Rotating...")
                    self.rotate_key()
                    attempts += 1
                else:
                    raise e
        raise RuntimeError("All configured Google Gemini API keys exhausted their quotas!")

rotator = KeyRotator()
