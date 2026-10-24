# Blobby World — Hard Character Continuity Rules

## ⚠️ ZERO-DEVIATION POLICY: CANONICAL CHARACTER CONTINUITY

All visual generation across the entire Blobby World project (including pipelines, scripts, tools, and AI prompts) MUST strictly adhere to the canonical characters established in `Blobby World.png`.

---

### 1. Master Anchor Assets
* **Single source of truth for looks**: `pipeline/character_bible.json` (`locks`). Every prompt builder and QA check reads it through `pipeline/canon.py`. Do not copy character descriptions into other files; separate copies drifted apart and caused on-screen drift.
* **Reference images**: `branding/character_sheet.png` (full body, outfits, relative heights; see `docs/CHARACTER_SHEET_PROMPT.md`) and `Blobby World.png` (= `branding/title_characters.png`, faces).
* **Rule**: Every generation is conditioned on the character sheet plus the previous shot's last frame.

---

### 2. Character Specification & Fixed Identity (summary of the bible)

#### **Mom**
* Early 30s; adult, the tallest character. Warm tan-brown South Asian skin, large warm brown eyes, thick dark brows.
* Near-black dark brown hair swept back into a low ponytail over her right shoulder.
* Medium green crew-neck tee (`#4D875F`) with a light-green outlined smiley; blue jeans; white sneakers. No glasses, hat or jewellery.

#### **Viv** (legacy names: Vroom, Herpet)
* 6 years old; his head reaches Mom's chest (about two-thirds of her height).
* Warm tan South Asian skin with rosy cheeks, enormous sparkling brown eyes, huge open smile.
* Short dark brown tousled hair with a side-swept fringe and a small cowlick tuft.
* Medium green crew-neck tee (`#3E7A51`, same green as Mom's); khaki-tan long pants; white sneakers.

#### **The Blob Friends**
* **Design**: Soft, gelatinous, kawaii pastel creatures.
* **Palette**: Soft sky blue (with tiny ear/antenna nubs), sunny pastel yellow, strawberry pastel pink, mint green, and peach.
* **Face**: Minimalist, adorable two-dot black eyes and curved smiling mouths.
* **Behavior**: Bouncing, floating, glowing warmly with magical sparkles.

#### **Environment & Aesthetic**
* **Style**: High-fidelity 3D CGI animation (Pixar / DreamWorks / Illumination aesthetic).
* **World**: Whimsical pastel dreamworld with glowing rolling hills, soft lavender/peach cloudscapes, magical star blobs, and golden-hour cinematic lighting.

---

### 3. Absolute Prohibitions
1. ❌ **NEVER** whitewash or alter the ethnicity or skin tone of Mom or Viv.
2. ❌ **NEVER** change Mom's sleek dark ponytail to loose blonde/light-brown waves.
3. ❌ **NEVER** alter their signature green attire unless an episode explicitly dictates pajamas/costumes that strictly retain all facial and ethnic features.
4. ❌ **NEVER** generate scenes without referencing `Blobby World.png`.
5. ❌ **NEVER** permit bored, angry, neutral, or deadpan facial expressions during stunts, bumper collisions, or jumps. All characters must radiate contagious preschool joy (open-mouthed laughing grins, "WOOHOO!" rollercoaster arms, cheek-pinching giggles).
6. ❌ **NEVER** generate passive straight driving or static dancing without physical slapstick surprises every 5–7 seconds.
