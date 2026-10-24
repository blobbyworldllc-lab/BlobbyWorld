> **Optional now.** Muse already keeps every character's screenshots from every
> angle, so the pipeline no longer requires this sheet. Use it only if Muse's
> saved references for Mom and Viv ever need replacing.

# Character Sheet — one-time Muse generation

**Why:** `Blobby World.png` is a waist-up portrait. Muse has nothing to copy
for legs, shoes or how tall Viv is next to Mom, so it invents them in every
shot, and they drift. A full-body sheet fixes that: every shot is conditioned
on it (`character_bible.json` → `identity_anchor.required`). The pipeline
refuses to queue shots until it exists.

## Steps

1. In Muse, attach **`Blobby World.png`** as the reference image.
2. Paste the prompt below (16:9, highest quality). Generate 3–4 takes.
3. Pick the take that passes **every** check in the checklist. Regenerate if
   none does; do not accept "close enough", every episode inherits it.
4. Save a still frame (or the image) as **`branding/character_sheet.png`**
   (PNG, at least 1920×1080) and commit it.

## Prompt

```
Keep Mom and the boy exactly the same as in the attached picture: same faces,
same skin, same hair, same green t-shirts, 100% unchanged. Then generate this:

A clean character reference sheet on a plain soft cream background, even
studio lighting, no props, no text, no logo. Original 3D cartoon animation
style, soft rounded shapes, exactly as in the attached picture.

Two rows.
TOP ROW, Mom and Viv standing side by side, full body head to toe, feet on
the same floor line, facing the camera, relaxed smiles: Viv's head reaches
Mom's chest (he is about two-thirds of her height).
BOTTOM ROW, the same two characters again, full body: left side view, back
view, three-quarter view.

Mom: early 30s adult woman; warm tan-brown South Asian skin; large warm brown
eyes; thick dark eyebrows; near-black dark brown hair swept back into a low
ponytail at the nape, hanging over her right shoulder; medium green crew-neck
t-shirt (#4D875F) with a light-green outlined smiley face on the chest; blue
denim jeans; white sneakers; no glasses, no hat, no jewellery.

Viv: 6-year-old boy; warm tan South Asian skin with rosy cheeks; enormous
sparkling brown eyes; short dark brown hair, tousled, side-swept fringe and a
small cowlick tuft at the crown; medium green crew-neck t-shirt (#3E7A51),
same green as Mom's, small light-green print on the chest; khaki-tan long
pants; white sneakers; no glasses, no hat.

Exactly one Mom and one Viv in each pose. No other people. Same colours in
every view.
```

## Acceptance checklist (all must be true)

- [ ] Faces are recognisably the same Mom and boy as `Blobby World.png`
- [ ] Viv looks 6, not a toddler and not a pre-teen
- [ ] Viv's head reaches Mom's chest in the side-by-side pose
- [ ] Mom: low ponytail over her right shoulder, green smiley tee, blue jeans, white sneakers
- [ ] Viv: tousled dark brown hair with side fringe, green tee, khaki long pants, white sneakers
- [ ] Both shirts the same medium green; no other colours on the clothes
- [ ] Full body visible, feet included, in every pose
- [ ] No extra characters, no text, no logo

The character text above is generated from `pipeline/character_bible.json`;
if the bible changes, regenerate this prompt with
`python -c "import sys; sys.path.insert(0,'pipeline'); import canon; print(canon.all_locks_text())"`.
