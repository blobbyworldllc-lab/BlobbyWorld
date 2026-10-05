# Blobby World — Permanent Budget & Zero-Cost Credit Architecture

## 🎯 Objective: Guaranteed $0.00 / Zero Credit Depletion Policy

To ensure the YouTube animation channel scales indefinitely without ever running out of API credits, tripping rate limits, or incurring unexpected cloud bills, Blobby World operates on a strictly audited **Free-Tier Architecture**.

---

### 1. Cost Breakdown & Provider Allocation

| Pipeline Stage | Provider / Tech | Tier | Unit Cost | Daily Cap |
| :--- | :--- | :--- | :--- | :--- |
| **Storyboard & Ideation** | Google Gemini Flash Lite | Free Tier | **$0.00** | 1,500 req / day |
| **Voiceover & Narration** | Microsoft Edge TTS (`AnaNeural`) | Free API | **$0.00** | Unlimited |
| **Visual Scene Generation** | Antigravity Pro Built-in (`generate_image`) / Key-Art Compositor | Pro Plan Included / Local | **$0.00** | Pro Plan Allocation |
| **2.5D Motion & Rendering** | Local FFmpeg CPU Encoder | Local Engine | **$0.00** | Local Hardware |
| **Draft Streaming & Review** | Cloudflare Quick Tunnel / Local URI | Free Tier | **$0.00** | Unlimited |
| **Phone Review Bot** | Telegram Bot API | Free API | **$0.00** | Unlimited |
| **Total Episode Cost** | — | — | **$0.00** | **10 Episodes / Day** |

---

### 2. Credit Protection Guardrails (`budget_guard.py`)

1. **Daily Execution Ceiling**:
   * Hard-coded safety limit: **10 episodes / day** maximum.
   * Prevents runaway cron jobs or accidental loops from burning daily quotas.
   * Auto-resets every 24 hours at midnight.
2. **Per-Episode Scene Budget**:
   * Fixed at **4 dynamic scenes per episode** (approx. 28s–35s runtime, ideal for YouTube retention & Shorts/Long-form conversion).
   * No unbound image generation calls.
3. **Multi-Account Failover (`key_rotator.py`)**:
   * Rotates across 7 independent Google AI Studio keys for text generation.
   * Spreads text requests evenly so no individual account ever approaches RPM or RPD limits.
4. **Paid API Lockout**:
   * Paid endpoints (e.g., Veo raw credit meters) are strictly gated behind `--allow-paid` flags and never called by autonomous loops.

---

### 3. Execution Verification
Every pipeline invocation runs:
```bash
python blobby_pipeline/pipeline.py "Episode prompt idea"
```
Before any network call is made, the pre-flight checks verify:
1. `Character Continuity Pre-Flight`: Master reference verified (`Blobby World.png`).
2. `Budget Pre-Flight`: Current daily tally vs. cap ($0.00 spent).
