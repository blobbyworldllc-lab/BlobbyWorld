"""
The one place that decides how a video is set when it is uploaded to YouTube.

Owner's rule (2026-11-28): every upload goes up PRIVATE and made for kids.
Nothing becomes public until the owner approves that week's batch; the only
code path that makes a video public is `release_status()`, used by
`weekly_run.py release`, which refuses to run without the approver's name.

No scheduled publishing either: a private video with `publishAt` turns public
by itself at that time, which would skip the approval, so `upload_status()`
never sets it.

`pipeline/tests/test_upload_policy.py` scans every script for a hard-coded
public privacy setting and fails CI if one appears outside this file.
"""

PRIVACY = "private"


def upload_status(synthetic: bool = True) -> dict:
    """status block for videos().insert: private, made for kids, never scheduled."""
    st = {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": True}
    if synthetic:
        st["containsSyntheticMedia"] = True
    return st


def playlist_status() -> dict:
    """New playlists start private too (their titles are public otherwise)."""
    return {"privacyStatus": PRIVACY}


def release_status(approved_by: str) -> dict:
    """status block that makes an already-uploaded video public. Only for a batch
    the owner approved; the caller records who approved it and when."""
    if not (approved_by or "").strip():
        raise ValueError("release needs the approver's name: nothing goes public unapproved")
    return {"privacyStatus": "public", "selfDeclaredMadeForKids": True}
