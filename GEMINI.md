# Blobby World — Workspace Guidelines & Rules

## Project Overview
Blobby World is a high-retention 3D animated children's channel combining lovable recurring characters, educational music, and Pixar-tier visuals.

## Strict Character Continuity (HARD RULE)
Refer to `CHARACTER_CONTINUITY_RULES.md` for full details:
- **Canonical Characters**: Mom (loving South Asian mother, dark sleek ponytail, warm tan skin, signature emerald green shirt) and Viv (4yo South Asian toddler, messy dark hair, matching green shirt).
- **Blob Friends**: Kawaii pastel jelly creatures (blue, yellow, pink, mint, peach) with simple dot eyes and happy smiles.
- **Reference Anchor**: Always supply `Blobby World.png` as reference for any visual generation. Never deviate from their established designs.

## Video Pipeline Standards
- **Audio Consistency**: Always resample narration to 44.1kHz stereo AAC (`-ar 44100 -ac 2`) to ensure seamless timeline concatenation.
- **Video Assembly**: Always use `filter_complex` concatenation for joining the trademark intro with episode body to maintain monotonic timestamps and flawless player compatibility.
- **Free Generation via Pro Plan**: Use Antigravity built-in Pro visual generation (`generate_image`) with `Blobby World.png` as reference for zero-cost, Pixar-quality scene generation.
