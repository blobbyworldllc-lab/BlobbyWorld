"""
The laugh rating: is this episode funny enough, and varied enough, to be watched again?

The story editor already scores 'comedy' as a feeling. This turns it into a count
that plain code checks. For every scene the editor labels how big the laugh is
for a 2-6 year old (0 none, 1 smile, 2 giggle, 3 belly laugh) and what kind of
gag it is; the rules below are checked in code and become a `laughs` score
(1-10) that the story gate treats like any other criterion (pass >= 7):

  1 a giggle (2+) in every window of two scenes, so never ~20 s without a laugh
  2 at least 3 different kinds of gag, not one joke repeated
  3 a belly laugh (3) in the last 40% of the scenes: the peak is late, not early
  4 a callback: an earlier gag returns with a twist (the reason to watch twice)
  5 no run of 3 scenes at the same smile level or lower (flat middle)
  6 every scene is labelled (a missing label is a failed rule, not a pass)

Each broken rule costs 2 points and comes back as a note the rewrite must fix.
"""

GAGS = ["slapstick", "silly_sound", "surprise", "reaction", "callback", "wordplay", "none"]
LAUGH_MAP_SCHEMA = {
    "type": "array",
    "items": {"type": "object", "properties": {
        "scene_id": {"type": "integer"},
        "laugh": {"type": "integer", "minimum": 0, "maximum": 3},
        "gag": {"type": "string", "enum": GAGS}},
        "required": ["scene_id", "laugh", "gag"], "additionalProperties": False},
}

ASK = ("Also fill laugh_map: for EVERY scene, how big is the laugh for a 2-6 year old (0 none, 1 smile, "
       "2 giggle, 3 belly laugh) and what kind of gag it is (slapstick, silly_sound, surprise, reaction, "
       "callback = an earlier gag returning with a twist, wordplay, none). Be honest, not generous: a scene "
       "with no gag is 0/none. These counts are checked by code.")


def rate(laugh_map: list[dict] | None, script: dict) -> dict:
    """{score 1-10, problems [...], laughs: [...]}; the rules are in the module doc."""
    ids = [int(sc["id"]) for sc in script.get("scenes") or []]
    by = {int(e["scene_id"]): e for e in laugh_map or []}
    problems = []
    if not by or any(i not in by for i in ids):
        missing = [i for i in ids if i not in by]
        problems.append(f"laugh_map is missing scene(s) {missing}; every scene needs a laugh label")
    level = [by[i]["laugh"] if i in by else 0 for i in ids]
    for i in range(max(1, len(ids) - 1)):
        window = level[i:i + 2]
        if window and max(window) < 2:
            problems.append(f"scenes {ids[i]}-{ids[min(i + 1, len(ids) - 1)]} have no giggle: add a physical "
                            "gag or silly reaction")
            break
    kinds = {by[i]["gag"] for i in ids if i in by and by[i]["gag"] != "none" and by[i]["laugh"] >= 1}
    if len(kinds) < 3:
        problems.append(f"only {len(kinds)} kind(s) of gag ({', '.join(sorted(kinds)) or 'none'}); "
                        "use at least 3 different ones so it is not one joke repeated")
    late = level[int(len(level) * 0.6):]
    if not late or max(late) < 3:
        problems.append("no belly laugh in the last 40%: build the biggest gag toward the end")
    if not any(by[i]["gag"] == "callback" and by[i]["laugh"] >= 2 for i in ids if i in by):
        problems.append("no callback: bring an earlier gag back with a twist (the reason to rewatch)")
    for i in range(len(level) - 2):
        if max(level[i:i + 3]) <= 1:
            problems.append(f"scenes {ids[i]}-{ids[i + 2]} stay at a smile or less: the middle goes flat")
            break
    return {"score": max(1, 10 - 2 * len(problems)), "problems": problems,
            "laughs": [{"scene_id": i, **{k: by[i][k] for k in ("laugh", "gag")}} for i in ids if i in by]}
