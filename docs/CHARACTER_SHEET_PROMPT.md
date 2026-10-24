# Blobby World — Official Canonical Character Sheet Prompt

Use this prompt to generate the authoritative `branding/character_sheet.png` asset.
The bridge requires this file to exist before submitting jobs to Muse AI.

---

## 🎨 Master Generation Prompt for Image Models (Midjourney v6 / Gemini Imagen 3)

```text
Character model sheet, turnaround reference grid, high-end 3D CGI animation style (Pixar and Illumination aesthetic), crisp neutral light gray background.

Multiple character turnaround views (front, three-quarter, side profile, laughing expressions) of the canonical Blobby World family:

1. MOM: Loving South Asian Indian mother in her early 30s with radiant warm golden-tan skin tone, sleek dark brown/black hair parted cleanly and tied back into a neat low side ponytail resting over her shoulder. Expressive large warm brown almond-shaped eyes, elegant arched eyebrows, warm motherly smile. Wearing a signature emerald forest-green short-sleeve t-shirt with a light-green circular smiley face line emblem on the chest, paired with classic blue denim jeans.

2. VIV (VROOM): Adorable 4-to-5-year-old South Asian Indian boy with matching warm golden-tan skin tone and rosy glowing cheeks. Playful textured dark brown hair with short swoopy fringe. Enormous animated dark brown eyes, wide-open joyful toddler grin showing teeth. Wearing a matching emerald forest-green graphic t-shirt with a small smiley emblem and clean khaki tan shorts.

3. ZOOMBOT: Charming Pixar-style friendly robot vacuum companion. Smooth rounded pearlescent white and soft mint-green body, spinning emerald wheel accents, glowing cyan-blue LED laser scanning visor eye strip with happy expression, and a soft glowing circular power button on top.

4. THE PASTEL BLOBS: Group of cute kawaii gelatinous blob friends:
- Pink Blob (soft strawberry pastel jelly with rosy cheeks)
- Mint Green Blob (bouncy round jelly with tiny antenna nub)
- Sunny Yellow Blob (cheerful droplet shape)
- Sky Blue Blob (gentle translucent jelly)
All blobs have minimalist shiny black dot eyes and cute curved smiles.

Cinematic studio lighting, crisp 4K render, turntable reference sheet format, consistent proportions, perfectly uniform colors, kid-friendly wholesome preschool aesthetic, zero harsh shadows.
```

---

## 📁 Placement & Verification
Save the resulting master image as:
```
branding/character_sheet.png
```

Verify with:
```powershell
python -c "from pathlib import Path; assert Path('branding/character_sheet.png').exists(), 'Missing character sheet!'"
```
