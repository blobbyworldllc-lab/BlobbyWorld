"""Daily Gus Asks Why Shorts: plan -> (render on Actions) -> review -> upload -> schedule public -> report.

Subcommands (the workflow splits them across jobs and steps; each one fails closed):
  config    resolve count / auto_public / force from the trigger (inputs, or channel/daily_trigger.json on push)
  plan      topics -> factcheck -> write -> lint; writes the day's passing scripts and plan.json
  review ID code QC + Gemini review of the rendered mp4 -> review.json next to the render
  upload    uploads PRIVATE, at most --cap per run: first the backlog (old requests in channel/uploads with no
            upload record, then daily/pending.json), then today's Shorts that passed EVERY check. Failed Shorts
            are never uploaded. On YouTube's upload limit (uploadLimitExceeded / quotaExceeded) it stops and
            queues the rest in daily/pending.json for the next run.
  schedule  for each daily Short uploaded this run that passed every check (re-verified here), sets
            status.publishAt (10:00-19:30 US Eastern); anything else stays private
  report    report.json + report.md in daily/<day>/ and the topics appended to channel/topics_done.json
  publish   upload + schedule + report in one go

Layout on branch shorts-output (worktree passed as --out):
  daily/<day>/plan.json, state.json, report.json, report.md
  daily/<day>/<id>/{<id>.mp4, qc.json, metadata.json, timeline.json, script.json, facts.json, render_ok.json,
                    review.json}          (kept for failed Shorts too)
  daily/pending.json                      passing Shorts waiting for upload (YouTube's daily limit)
  uploads/<id>_gus.json                   upload records (same as shorts/upload_short.py)
<day> is the US Eastern date (YYYY-MM-DD), or YYYY-MM-DDb, c... for a forced second batch the same day.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

if __package__ in (None, ""):                       # python shorts/daily/run_daily.py ...
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "daily"

from . import debate, factcheck, goal, lint, review, topics, write  # noqa: E402
from .common import CHANNEL, ROOT, load_done, save_done  # noqa: E402

sys.path.insert(0, str(ROOT / "shorts"))
import schedule_publish as sp  # noqa: E402

ET = sp.ET
CAP = 3           # 5 Dec 2026: cut from 10. 10/day hit YouTube's upload limit and Gemini quota (0 uploads most days)
                  # and mass output risks YouTube's "generic or repetitive content" demonetization. Fewer, better.
MAX_CAP = 20      # hard ceiling for one run
LIMIT_REASONS = {"uploadLimitExceeded", "quotaExceeded", "dailyLimitExceeded"}


def today_et() -> dt.date:
    return dt.datetime.now(ET).date()


def jdump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
    tmp.replace(path)


def jload(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def gh_out(path: str | None, **kv) -> None:
    if not path:
        return
    with open(path, "a") as f:
        for k, v in kv.items():
            f.write(f"{k}={v if isinstance(v, str) else json.dumps(v)}\n")


# ------------------------------------------------------------------ queue / backlog

def legacy_backlog(uploads_dir: Path, out: Path) -> list[dict]:
    """Old upload requests (channel/uploads/<name>.json) with no upload record on shorts-output yet."""
    items = []
    for req in sorted(Path(uploads_dir).glob("*.json")) if Path(uploads_dir).exists() else []:
        if (out / "uploads" / req.name).exists():
            continue
        r = jload(req, {})
        if not r.get("id"):
            continue
        items.append({"kind": "legacy", "id": r["id"], "stem": req.stem, "request": r, "render_dir": str(out)})
    return items


def pending(out: Path) -> list[dict]:
    return jload(out / "daily" / "pending.json", {"items": []}).get("items", [])


def backlog_size(uploads_dir: Path, out: Path) -> int:
    return len(legacy_backlog(uploads_dir, out)) + len(pending(out))


def _is_test_batch(plan_json: Path) -> bool:
    try:
        return bool(json.loads(plan_json.read_text()).get("test"))
    except (OSError, ValueError):
        return False


def day_key(out: Path, date: dt.date, force: bool) -> str | None:
    """None when today's batch already ran (and not forced); else the folder key for this batch.
    A test batch (run with auto_public off) never counts as today's batch, so testing late at night
    can't stop the next morning's real run."""
    base = date.isoformat()
    keys = [base] + [base + s for s in "bcdefghij"]
    taken = [k for k in keys if (out / "daily" / k / "plan.json").exists()]
    if not force and any(not _is_test_batch(out / "daily" / k / "plan.json") for k in taken):
        return None
    for k in keys:
        if k not in taken:
            return k
    raise SystemExit("too many batches today")


def sid_for(day: str, n: int) -> str:
    return f"d{day.replace('-', '')}_{n:02d}"


# ------------------------------------------------------------------ layout pre-check

def layout_problems(script: dict) -> list[str]:
    """Draw the Short (silent timing, every 3rd frame, no audio or video) and return the renderer's first layout
    problem, so the writer can shorten that text before the render job. Off unless DAILY_LAYOUT_CHECK=1 (the
    plan job turns it on; it needs cairo and the fonts)."""
    if os.environ.get("DAILY_LAYOUT_CHECK") != "1":
        return []
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "script.json"
        f.write_text(json.dumps(script))
        try:
            r = subprocess.run([sys.executable, "make_short.py", str(f), "--out", td, "--layout-check"],
                               cwd=ROOT / "shorts", capture_output=True, text=True, timeout=300)
        except subprocess.TimeoutExpired:
            return ["layout check took over 5 minutes"]
    if r.returncode == 0:
        return []
    msg = next((ln.split("LAYOUT PROBLEM: ", 1)[1] for ln in r.stdout.splitlines() if "LAYOUT PROBLEM: " in ln), None)
    if msg:
        return [f"on-screen layout: {msg[:300]}. Make that on-screen text shorter (fewer, shorter words)."]
    return [f"the renderer could not draw this script: {(r.stderr or r.stdout).strip().splitlines()[-1:]}"]


def lint_and_layout(script, facts, next_facts=None):
    return lint.lint(script, facts, next_facts) or layout_problems(script)


# ------------------------------------------------------------------ plan

PROPOSE_ROUNDS = 3
RESCUE_MAX = 6     # per plan: failing topics that get the expensive rebuild-from-pages rescue (see factcheck.check_topic)
STOP_AFTER_FAILS = 8      # this many fact checks in a row with none passing means search or sources are broken
                          # today: stop instead of spending the day's Gemini allowance on topics that can't pass


def _stopped(checked, record) -> bool:
    return not checked and record.get("checks_without_pass", 0) >= STOP_AFTER_FAILS


def _check_round(prop, checked, record, count, gem, fetcher, searcher, log):
    for r in prop["rejected"]:
        record["candidates"].append({**r, "stage": "dedupe", "outcome": "dropped"})
    for t in prop["candidates"]:
        if len(checked) >= count + 3:
            record["candidates"].append({"subject": t["subject"], "question": t["question"], "stage": "factcheck",
                                         "outcome": "not needed"})
            continue
        if _stopped(checked, record):
            record["candidates"].append({"subject": t["subject"], "question": t["question"], "stage": "factcheck",
                                         "outcome": "not checked", "reason": "stopped: sources failing today"})
            continue
        try:
            extra = searcher.find(t["question"], t.get("subject", ""), t.get("answer", "")) if searcher is not None else []
            if searcher is not None:
                log(f"search {t['subject']}: {len(extra)} source pages")
            res = factcheck.check_topic(gem, t, fetcher, extra + [u for u in prop["search_urls"] if u not in extra],
                                        finder=searcher.for_claim if searcher is not None else None,
                                        rescue=record.get("rescues", 0) < RESCUE_MAX)
            if res.pop("rescued", False) and res.get("first_try") is not None:
                record["rescues"] = record.get("rescues", 0) + 1
        except Exception as e:
            res = {"ok": False, "reason": f"error: {type(e).__name__}: {str(e)[:200]}", "facts": [], "dropped": []}
        entry = {"subject": t["subject"], "question": t["question"], "category": t["category"], "stage": "factcheck",
                 "supported": len(res["facts"]), "dropped_claims": res.get("dropped", [])}
        if res["ok"]:
            if res.get("answer"):
                t["answer"] = res["answer"]          # rebuilt from the source pages
            checked.append((t, res["facts"]))
            entry["outcome"] = "passed"
        else:
            entry["outcome"] = "dropped"
            entry["reason"] = res["reason"]
            if not checked:
                record["checks_without_pass"] = record.get("checks_without_pass", 0) + 1
        record["candidates"].append(entry)
        log(f"factcheck {t['subject']}: {entry['outcome']} {entry.get('reason', '')}")


SETTINGS_FILE = Path(__file__).resolve().parents[2] / "channel" / "batch_settings.json"


def batch_settings() -> dict:
    """Optional one-off settings for an owner-requested batch (channel/batch_settings.json): "focus" themes with the
    interest meter, "min_interest" (out of 40), "two_sources" (every fact on two websites), "slots" (exact
    publish times, ISO UTC, used in order instead of the 10:00-19:30 spread). Absent file = normal daily run."""
    st = jload(SETTINGS_FILE, {}) or {}
    if st.get("two_sources"):
        os.environ["DAILY_TWO_SOURCES"] = "1"
    return st


def lessons_text() -> str:
    """The self-fixer's lessons (daily/learn.py writes pub/analytics/lessons.txt before planning), if any."""
    p = Path(os.environ.get("DAILY_LESSONS", "pub/analytics/lessons.txt"))
    try:
        return p.read_text().strip()[:3000]
    except OSError:
        return ""


def goal_videos() -> list[dict]:
    """Videos from the analytics snapshot learn.py wrote before planning (next to lessons.txt)."""
    p = Path(os.environ.get("DAILY_LESSONS", "pub/analytics/lessons.txt")).parent / "latest.json"
    try:
        return json.loads(p.read_text()).get("videos", [])
    except (OSError, ValueError):
        return []


def _focus() -> str:
    f = batch_settings().get("focus", "")
    t = trends_text() if f else ""
    return f + ("\n\n" + t if t else "")


def trends_text() -> str:
    """What is trending on YouTube in our lane (daily/trends.py writes it before planning an owner batch), if any."""
    from daily import trends
    p = Path(os.environ.get("DAILY_TRENDS", "channel/scripts/daily/trends.json"))
    try:
        return trends.hint(json.loads(p.read_text()))
    except (OSError, ValueError):
        return ""


_DEFAULT = object()


def plan(date: dt.date, day: str, count: int, gem, fetcher, scripts_dir: Path, done: list[dict] | None = None,
         log=print, searcher=None, editor=_DEFAULT) -> dict:
    """Make up to `count` lint-clean scripts. Any Gemini failure on a topic drops that topic."""
    done = load_done() if done is None else done
    scripts_dir.mkdir(parents=True, exist_ok=True)
    record = {"date": date.isoformat(), "day": day, "count_wanted": count, "model": getattr(gem, "model", None),
              "candidates": [], "made": [], "status": "planned"}
    checked = []
    tried: list[dict] = []
    gvids = goal_videos()                             # the goal engine (daily/goal.py) steers every plan
    win_cats = goal.winner_categories(gvids, done, date)
    dead = goal.dead_categories(gvids, done, date)
    goal_hint = goal.focus_hint(gvids, done, date)
    record["goal"] = {"winner_categories": win_cats, "dead_categories": dead}
    editor = debate.editor_client() if editor is _DEFAULT else editor
    for rnd in range(PROPOSE_ROUNDS):                 # about a third of topics pass fact check: ask again until enough do
        if len(checked) >= count + 3:
            break
        if _stopped(checked, record):
            log(f"stopping: {STOP_AFTER_FAILS} fact checks in a row failed, so sources are broken today; "
                "not spending more of the Gemini allowance")
            record["status_note"] = "stopped early: fact-check sources failing"
            break
        try:
            prop = topics.propose(gem, done + tried, date, n=max(16, count + 6), lessons=lessons_text(),
                                  focus="\n\n".join(x for x in (_focus(), goal_hint) if x))
        except Exception as e:
            if rnd == 0:
                raise
            log(f"topic round {rnd + 1}: {type(e).__name__}: {str(e)[:200]}; going on with {len(checked)} topics")
            break
        stopped_cat = [t for t in prop["candidates"] if t.get("category") in dead]
        for t in stopped_cat:                         # don't spend a fact check on a stopped category
            record["candidates"].append({"subject": t["subject"], "question": t["question"], "stage": "goal",
                                         "outcome": "dropped", "reason": f"category '{t['category']}' stopped: "
                                         "its recent Shorts all stayed under the view floor"})
        prop["candidates"] = [t for t in prop["candidates"] if t not in stopped_cat]
        log(f"topic round {rnd + 1}: {len(prop['candidates'])} new topics, {len(checked)} passed so far")
        if not prop["candidates"]:
            break
        tried += [{"subject": t["subject"], "question": t["question"], "category": t.get("category")}
                  for t in prop["candidates"]]
        _check_round(prop, checked, record, count, gem, fetcher, searcher, log)

    st = batch_settings()
    if st.get("focus"):                              # interest meter: keep the strongest, best first
        floor = int(st.get("min_interest", 32))
        for t, _ in checked:
            if topics.interest_total(t) < floor:
                record["candidates"].append({"subject": t["subject"], "question": t["question"], "stage": "interest",
                                             "outcome": "dropped",
                                             "reason": f"interest {topics.interest_total(t)}/40 < {floor}"})
        checked = sorted([c for c in checked if topics.interest_total(c[0]) >= floor],
                         key=lambda c: -topics.interest_total(c[0]))
    last_cat = done[-1].get("category") if done else None
    ordered = goal.steer(topics.order([t for t, _ in checked], last_cat), win_cats, dead, prev_category=last_cat)
    facts_of = {id(t): f for t, f in checked}
    written = []                                     # (topic, facts, script)
    for i, t in enumerate(ordered):
        if len(written) >= count:
            break
        nt = ordered[i + 1] if i + 1 < len(ordered) else None
        sid = sid_for(day, len(written) + 1)
        nf = facts_of[id(nt)] if nt else None
        drec = None
        try:
            script, probs, draft = write.write(gem, t, facts_of[id(t)], sid, nt, lint_and_layout, nf)
            if not probs:                            # writers' room: the rival editor must pass it (daily/debate.py)
                if editor is None:
                    probs = ["editor unavailable (no OPENAI_API_KEY or GEMINI_API_KEY): nothing ships unreviewed"]
                else:
                    script, drec = debate.run(editor, gem, t, facts_of[id(t)], script, draft,
                                              lambda notes, t=t, d=draft, sid=sid, nt=nt, nf=nf: write.revise(
                                                  gem, t, facts_of[id(t)], d, notes, sid, nt, lint_and_layout, nf))
                    if script is None:
                        probs = [drec.get("dropped", "editor rejected")]
        except Exception as e:
            probs, script = [f"error: {type(e).__name__}: {str(e)[:200]}"], None
        entry = {"subject": t["subject"], "question": t["question"], "category": t["category"], "stage": "write+lint"}
        if drec:
            entry.update(stage="editor", editor=drec)
        if probs:
            entry.update(outcome="dropped", reason="; ".join(probs[:6]))
        else:
            entry["outcome"] = "passed"
            written.append((t, facts_of[id(t)], script))
        record["candidates"].append(entry)
        log(f"write {t['subject']}: {entry['outcome']} {entry.get('reason', '')}")

    # final order (no same category back to back), ids by position, end cards tease the real next Short
    final_topics = topics.order([t for t, _, _ in written], last_cat)
    by_topic = {id(t): (f, s) for t, f, s in written}
    for t, _, _ in written:
        if t not in final_topics:
            record["candidates"].append({"subject": t["subject"], "question": t["question"], "stage": "order",
                                         "outcome": "dropped", "reason": "same category back to back"})
    made = []
    for i, t in enumerate(final_topics):
        facts, s = by_topic[id(t)]
        nt = final_topics[i + 1] if i + 1 < len(final_topics) else None
        s = write.relink_end(s, nt)
        s["id"] = sid_for(day, i + 1)
        probs = lint_and_layout(s, facts, by_topic[id(nt)][0] if nt else None)
        if probs and nt:                              # teaser problem: fall back to the generic end card
            s = write.relink_end(s, None)
            probs = lint_and_layout(s, facts, None)
        if probs:
            record["candidates"].append({"subject": t["subject"], "question": t["question"], "stage": "final lint",
                                         "outcome": "dropped", "reason": "; ".join(probs[:6])})
            continue
        made.append((t, facts, s))
    # ending test (owner, Dec 2 2026): every other Short ends on the payoff with no end card, so it loops straight
    # back into the hook question; the rest keep the "Follow. Next up" card. Watch time and swipe-away decide.
    if st.get("loop_test") and st.get("focus"):
        for k in range(1, len(made), 2):
            t, facts, s = made[k]
            trial = dict(s, end_style="loop", scenes=s["scenes"][:-1])
            if not lint_and_layout(trial, facts, None):
                made[k] = (t, facts, trial)
    # voice test (owner, Dec 2 2026): a few Shorts of similar strength get the male narrator; views decide the default
    male = st.get("male_voice") if st.get("focus") else None
    if male and made:
        ranked = sorted(range(len(made)), key=lambda k: -topics.interest_total(made[k][0]))
        for k in ranked[1:1 + int(st.get("male_test", 2))]:
            eng, _, v = male.partition(":")
            made[k][2]["narrator"] = {"tts": eng, "voice": v}
    # renumber after any final drop so ids stay 01..N
    for i, (t, facts, s) in enumerate(made):
        s["id"] = sid_for(day, i + 1)
        jdump(scripts_dir / f"{s['id']}.json", s)
        jdump(scripts_dir / f"{s['id']}.facts.json", facts)
        record["made"].append({"id": s["id"], "title": s["title"], "subject": t["subject"], "question": t["question"],
                               "category": t["category"], "place": s["place"], "lint": "passed", "lint_problems": [],
                               "est_seconds": lint.estimate_seconds(s), "sources": s["sources"],
                               "interest": t.get("interest"), "interest_total": topics.interest_total(t),
                               "narrator": s.get("narrator") or "channel voice",
                               "ending": "loop" if s.get("end_style") == "loop" else "end card"})
    record["gemini_calls"] = getattr(gem, "calls", None)
    jdump(scripts_dir / "plan.json", record)
    return record


# ------------------------------------------------------------------ gate (re-checked before upload and schedule)

def gate(day_dir: Path, sid: str) -> list[str]:
    """Every reason this Short may NOT be uploaded/published. Empty list = passed lint, render and review."""
    why: list[str] = []
    pl = jload(day_dir / "plan.json")
    made = {m["id"]: m for m in (pl or {}).get("made", [])}
    m = made.get(sid)
    if not m or m.get("lint") != "passed" or m.get("lint_problems"):
        why.append("not a lint-passed script in plan.json")
    d = day_dir / sid
    ok = jload(d / "render_ok.json", {})
    if not ok.get("ok"):
        why.append("render failed or missing")
    for f in (f"{sid}.mp4", "metadata.json", "script.json", "facts.json"):
        if not (d / f).exists():
            why.append(f"missing {f}")
    if why:
        return why
    script, facts = jload(d / "script.json"), jload(d / "facts.json")
    meta = jload(d / "metadata.json", {})
    probs = lint.lint(script, facts, None) if script else ["script unreadable"]
    probs = [p for p in probs if not p.startswith("end card: the number")]   # end card is checked at plan time
    if probs:
        why.append("lint on the rendered script: " + "; ".join(probs[:3]))
    if meta.get("title") != script.get("title") or meta.get("title") != (m or {}).get("title"):
        why.append("rendered title differs from the planned script")
    if meta.get("made_for_kids") is not False or meta.get("altered_or_synthetic") is not True:
        why.append("metadata must be not-made-for-kids with the AI disclosure on")
    rv = jload(d / "review.json")
    if not rv:
        why.append("no review")
        return why
    if rv.get("id") != sid or rv.get("passed") is not True:
        why.append("review: " + ("; ".join(rv.get("problems") or []) or "did not pass")[:300])
        return why
    qc = rv.get("code_qc") or {}
    if qc.get("passed") is not True:
        why.append("code QC did not pass")
        return why
    ev = review.evaluate(rv.get("gemini"), script, float(qc.get("duration_s") or 0))
    if not ev["passed"]:
        why.append("review re-check: " + "; ".join(ev["problems"])[:300])
    return why


# ------------------------------------------------------------------ upload

def upload_limit_reason(exc: BaseException) -> str | None:
    """The YouTube error reason when `exc` is the channel's daily upload limit or the API quota."""
    status = getattr(getattr(exc, "resp", None), "status", None)
    text = ""
    content = getattr(exc, "content", None)
    if isinstance(content, (bytes, bytearray)):
        text = content.decode("utf-8", "replace")
    elif isinstance(content, str):
        text = content
    text += " " + str(exc)
    reasons = set()
    try:
        err = json.loads(text[:text.rfind("}") + 1] or "{}").get("error", {})
        reasons |= {e.get("reason") for e in err.get("errors", []) if isinstance(e, dict)}
        reasons |= {d.get("reason") for d in err.get("details", []) if isinstance(d, dict)}
    except Exception:
        pass
    for r in LIMIT_REASONS:
        if r in text:
            reasons.add(r)
    hit = reasons & LIMIT_REASONS
    if not hit:
        return None
    if "quotaExceeded" in hit and status not in (None, 403):
        return None
    return sorted(hit)[0]


class UploadFailed(RuntimeError):
    pass


def default_uploader(request: dict, stem: str, render_dir: Path, record_dir: Path) -> dict:
    """The existing path: shorts/upload_short.py (PRIVATE, AI disclosure on, made-for-kids from metadata)."""
    import upload_short
    with tempfile.TemporaryDirectory() as td:
        req = Path(td) / f"{stem}.json"
        req.write_text(json.dumps(request))
        rc = upload_short.main(str(req), str(render_dir), str(record_dir))
    rec = jload(Path(record_dir) / "uploads" / f"{stem}.json")
    if rc != 0 or not rec or not rec.get("video_id"):
        raise UploadFailed(f"upload_short exit {rc}")
    if rec.get("privacy") != "private":
        raise UploadFailed(f"uploaded as {rec.get('privacy')}, expected private")
    return rec


def upload(day: str, out: Path, uploads_dir: Path, cap: int = CAP, uploader=default_uploader,
           now: dt.datetime | None = None) -> dict:
    """Upload at most `cap` Shorts: backlog first, then today's fully-passing Shorts. Never uploads a failed one."""
    now = now or dt.datetime.now(dt.timezone.utc)
    day_dir = out / "daily" / day
    state = jload(day_dir / "state.json", {}) or {}
    state.update(day=day, uploaded=[], queued=[], not_uploaded=[], errors=[], stopped=None)
    pend = pending(out)
    pend_ids = {p["id"] for p in pend}
    queue: list[dict] = list(legacy_backlog(uploads_dir, out))
    for p in pend:
        queue.append({"kind": "daily", "id": p["id"], "day": p["day"], "title": p.get("title"),
                      "from_pending": True, "attempts": p.get("attempts", 0)})
    pl = jload(day_dir / "plan.json", {}) or {}
    for m in pl.get("made", []):
        if m["id"] in pend_ids:
            continue
        why = gate(day_dir, m["id"])
        if why:
            state["not_uploaded"].append({"id": m["id"], "title": m["title"], "reason": "; ".join(why)})
        else:
            queue.append({"kind": "daily", "id": m["id"], "day": day, "title": m["title"], "from_pending": False,
                          "attempts": 0})

    new_pending, n = [], 0
    for i, it in enumerate(queue):
        rest_reason = None
        if state["stopped"]:
            rest_reason = state["stopped"]
        elif n >= cap:
            rest_reason = f"run cap of {cap} uploads"
        if rest_reason:
            if it["kind"] == "daily":
                new_pending.append(_pend(it, now, rest_reason))
                state["queued"].append({"id": it["id"], "day": it["day"], "title": it.get("title"), "reason": rest_reason})
            else:
                state["queued"].append({"id": it["id"], "legacy": it["stem"], "reason": rest_reason})
            continue
        if it["kind"] == "daily":
            ddir = out / "daily" / it["day"]
            why = gate(ddir, it["id"])
            if why:                                     # a pending Short no longer passes: never upload it
                state["not_uploaded"].append({"id": it["id"], "title": it.get("title"), "reason": "; ".join(why)})
                continue
            stem, request, rdir = f"{it['id']}_gus", {"id": it["id"], "channel": CHANNEL}, ddir
        else:
            stem, request, rdir = it["stem"], it["request"], Path(it["render_dir"])
        try:
            rec = uploader(request, stem, rdir, out)
        except BaseException as e:                       # noqa: BLE001 - SystemExit from sign-in included
            if isinstance(e, KeyboardInterrupt):
                raise
            lim = upload_limit_reason(e)
            if lim:
                state["stopped"] = "YouTube daily upload limit"
                state["limit_reason"] = lim
            elif isinstance(e, SystemExit) or "token is not for" in str(e) or "no upload access" in str(e):
                state["stopped"] = f"upload sign-in failed: {str(e)[:120]}"
            if state["stopped"]:
                if it["kind"] == "daily":
                    new_pending.append(_pend(it, now, state["stopped"]))
                    state["queued"].append({"id": it["id"], "day": it["day"], "title": it.get("title"),
                                            "reason": state["stopped"]})
                else:
                    state["queued"].append({"id": it["id"], "legacy": it["stem"], "reason": state["stopped"]})
                continue
            msg = f"{type(e).__name__}: {str(e)[:200]}"
            state["errors"].append({"id": it["id"], "error": msg})
            if it["kind"] == "daily" and it.get("attempts", 0) + 1 < 3:
                new_pending.append(_pend(it, now, f"upload error: {msg}", it.get("attempts", 0) + 1))
                state["queued"].append({"id": it["id"], "day": it["day"], "title": it.get("title"),
                                        "reason": f"upload error, will retry: {msg}"})
            elif it["kind"] == "daily":
                state["not_uploaded"].append({"id": it["id"], "title": it.get("title"),
                                              "reason": f"upload failed 3 times: {msg}"})
            continue
        n += 1
        state["uploaded"].append({"id": it["id"], "kind": it["kind"], "day": it.get("day"),
                                  "title": it.get("title") or rec.get("title"), "video_id": rec["video_id"],
                                  "from_pending": it.get("from_pending", False), "legacy": it.get("stem")})
    jdump(out / "daily" / "pending.json", {"items": new_pending})
    jdump(day_dir / "state.json", state)
    return state


def _pend(it: dict, now: dt.datetime, reason: str, attempts: int | None = None) -> dict:
    return {"id": it["id"], "day": it["day"], "title": it.get("title"), "reason": reason,
            "queued_at": now.isoformat(timespec="seconds"),
            "attempts": it.get("attempts", 0) if attempts is None else attempts}


# ------------------------------------------------------------------ daily target: CAP, lower if YouTube's limit is lower

def cap_target(out: Path) -> int:
    """How many Shorts to aim for today: the channel's observed daily upload limit (daily/cap.json)."""
    c = jload(out / "daily" / "cap.json", {}) or {}
    return max(1, min(CAP, int(c.get("target", CAP))))


def record_cap(out: Path, day: str, state: dict, cap: int) -> dict:
    """After an upload run: if YouTube stopped us below the daily goal, aim for what went through next time;
    otherwise aim for the goal of CAP. Logged per day so a lower limit shows up in the history."""
    c = jload(out / "daily" / "cap.json", {}) or {}
    target = int(c.get("target", CAP))
    n = len(state.get("uploaded", []))
    hit = state.get("stopped") == "YouTube daily upload limit"
    if hit and n > 0:
        target = min(CAP, n)
    elif not state.get("stopped") and n >= target:
        target = CAP
    hist = [h for h in c.get("history", []) if h.get("day") != day][-59:]
    hist.append({"day": day, "uploaded": n, "hit_limit": hit, "target_next": target})
    c = {"target": max(1, target), "history": hist}
    jdump(out / "daily" / "cap.json", c)
    return c


# ------------------------------------------------------------------ schedule

def schedule(day: str, out: Path, auto_public: bool = True, connect=None, now: dt.datetime | None = None,
             date: dt.date | None = None) -> dict:
    """publishAt for daily Shorts uploaded this run that pass the gate again; everything else stays private."""
    now = now or dt.datetime.now(dt.timezone.utc)
    day_dir = out / "daily" / day
    state = jload(day_dir / "state.json")
    if not state:
        raise SystemExit("no state.json: nothing was uploaded this run")
    state["scheduled"], state["kept_private"] = [], []
    cands = []
    for u in state.get("uploaded", []):
        if u["kind"] != "daily":
            state["kept_private"].append({"id": u["id"], "video_id": u["video_id"],
                                          "reason": "earlier upload request; private as requested"})
            continue
        why = gate(out / "daily" / u["day"], u["id"])
        if not auto_public:
            why = why + ["auto_public is off for this run"]
        if why:
            state["kept_private"].append({"id": u["id"], "video_id": u["video_id"], "reason": "; ".join(why)})
        else:
            cands.append(u)
    if cands:
        slots = [sp.parse_iso(x) for x in batch_settings().get("slots", [])]
        slots = [x for x in slots if x > now + sp.MIN_LEAD]
        times = slots[:len(cands)] if len(slots) >= len(cands) else \
            sp.publish_times(date or dt.date.fromisoformat(day[:10]), len(cands), now)
        try:
            yt, ids = (connect or sp.connect)(CHANNEL)
        except Exception as e:
            yt, err = None, f"{type(e).__name__}: {str(e)[:150]}"
        for u, when in zip(cands, times):
            if yt is None:
                state["kept_private"].append({"id": u["id"], "video_id": u["video_id"], "reason": f"sign-in: {err}"})
                continue
            try:
                res = sp.schedule(yt, ids, u["video_id"], when, u["title"])
                state["scheduled"].append({"id": u["id"], "video_id": u["video_id"], "publish_at": res["publish_at"]})
            except Exception as e:
                state["kept_private"].append({"id": u["id"], "video_id": u["video_id"],
                                              "reason": f"scheduling failed: {type(e).__name__}: {str(e)[:150]}"})
    jdump(day_dir / "state.json", state)
    return state


# ------------------------------------------------------------------ report

def _scores_line(rv: dict | None) -> str:
    if not rv:
        return "no review"
    sc = (rv.get("evaluation") or {}).get("scores") or {}
    if not sc:
        qc = rv.get("code_qc") or {}
        return f"code QC {'passed' if qc.get('passed') else 'failed'}"
    win = "/".join(str(x) for x in sc.get("interest") or []) or "-"
    return (f"facts {sc.get('facts', '-')} · interest {win} · viewer {sc.get('first_time_viewer', '-')} · "
            f"render {sc.get('render_qc', '-')} · tone {sc.get('tone', '-')}")


def _et(iso_s: str) -> str:
    t = sp.parse_iso(iso_s).astimezone(ET)
    return t.strftime("%-I:%M %p ET, %b %-d")


def report(day: str, out: Path, done_path: Path | None = None, error: str | None = None) -> dict:
    day_dir = out / "daily" / day
    pl = jload(day_dir / "plan.json") or {}
    error = error or pl.get("error")
    st = jload(day_dir / "state.json") or {}
    up = {u["id"]: u for u in st.get("uploaded", [])}
    sched = {s["id"]: s for s in st.get("scheduled", [])}
    priv = {s["id"]: s for s in st.get("kept_private", [])}
    queued = {q["id"]: q for q in st.get("queued", [])}
    notup = {q["id"]: q for q in st.get("not_uploaded", [])}
    rows = []
    for m in pl.get("made", []):
        sid = m["id"]
        rv = jload(day_dir / sid / "review.json")
        row = {"id": sid, "title": m["title"], "category": m.get("category"), "scores": _scores_line(rv),
               "review": (rv or {}).get("evaluation"), "video_id": None, "url": None}
        if sid in up:
            row["video_id"] = up[sid]["video_id"]
            row["url"] = f"https://youtube.com/shorts/{up[sid]['video_id']}"
        if sid in sched:
            row["status"] = "public"
            row["publish_at"] = sched[sid]["publish_at"]
            row["line"] = f"public at {_et(sched[sid]['publish_at'])}"
        elif sid in priv:
            row["status"] = "private"
            row["line"] = f"kept private: {priv[sid]['reason']}"
        elif sid in up:
            row["status"] = "private"
            row["line"] = "kept private: not scheduled (schedule step did not run)"
        elif sid in queued:
            row["status"] = "queued"
            row["line"] = "queued: " + ("YouTube daily upload limit" if "limit" in queued[sid]["reason"]
                                        else queued[sid]["reason"])
        elif sid in notup:
            row["status"] = "failed"
            row["line"] = f"failed, not uploaded: {notup[sid]['reason']}"
        else:
            why = gate(day_dir, sid)
            row["status"] = "failed"
            row["line"] = "failed, not uploaded: " + ("; ".join(why) or "upload step did not run")
        rows.append(row)
    backlog = [u for u in st.get("uploaded", []) if u["id"] not in {r["id"] for r in rows}]
    for b in backlog:
        b["url"] = f"https://youtube.com/shorts/{b['video_id']}"
        b["line"] = (f"public at {_et(sched[b['id']]['publish_at'])}" if b["id"] in sched
                     else "uploaded private" + (f": {priv[b['id']]['reason']}" if b["id"] in priv else ""))
    still_queued = [q for q in st.get("queued", []) if q["id"] not in {r["id"] for r in rows}]
    counts = {k: sum(1 for r in rows if r["status"] == k) for k in ("public", "private", "queued", "failed")}
    rep = {"day": day, "date": pl.get("date") or day[:10], "status": pl.get("status") or ("plan failed" if error else "no plan"),
           "error": error, "counts": counts, "shorts": rows, "backlog_uploaded": backlog,
           "backlog_queued": still_queued, "upload_stopped": st.get("stopped"), "upload_errors": st.get("errors", []),
           "dropped_topics": [c for c in pl.get("candidates", []) if c.get("outcome") == "dropped"]}

    md = [f"# Gus Asks Why: daily Shorts, {rep['date']}" + (f" (batch {day[10:]})" if len(day) > 10 else ""), ""]
    if error:
        md += [f"**Run failed before any Short was made:** {error}", ""]
    md.append(f"{len(rows)} made · {counts['public']} scheduled public · {counts['private']} uploaded private · "
              f"{counts['queued']} queued · {counts['failed']} failed (not uploaded)")
    if st.get("stopped"):
        md.append(f"Uploads stopped this run: {st['stopped']}.")
    md.append("")
    for i, r in enumerate(rows, 1):
        link = f" — {r['url']}" if r["url"] else ""
        md.append(f"{i}. **{r['title']}**{link} — {r['line']} — {r['scores']}")
    if backlog or still_queued:
        md += ["", "Backlog from earlier runs:"]
        for b in backlog:
            md.append(f"- {b.get('title') or b['id']} ({b['id']}) — {b['url']} — {b['line']}")
        for q in still_queued:
            md.append(f"- {q.get('title') or q['id']} ({q['id']}) — queued: "
                      + ("YouTube daily upload limit" if "limit" in q["reason"] else q["reason"]))
    if rep["dropped_topics"]:
        md += ["", "Topics dropped before rendering:"]
        for c in rep["dropped_topics"]:
            md.append(f"- {c.get('question') or c.get('subject')} ({c.get('stage')}): {c.get('reason', '')}"[:300])
    gmd = out / "analytics" / "goal.md"          # goal progress on every daily report (daily/goal.py)
    if gmd.exists():
        md += ["", gmd.read_text().rstrip()]
    jdump(day_dir / "report.json", rep)
    (day_dir / "report.md").write_text("\n".join(md) + "\n")

    if done_path is not None and pl.get("made"):
        done = load_done(done_path)
        have = {d.get("id") for d in done}
        for r, m in zip(rows, pl["made"]):
            if m["id"] in have:
                continue
            done.append({"subject": m["subject"], "question": m["question"], "category": m.get("category"),
                         "date": rep["date"], "id": m["id"], "status": r["status"], "video_id": r["video_id"]})
        save_done(done, done_path)
    return rep


# ------------------------------------------------------------------ CLI

def main(argv=None) -> int:
    import faulthandler, sys as _sys
    faulthandler.dump_traceback_later(900, repeat=True, file=_sys.stderr)  # a stalled run shows where it is stuck
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("config")
    c.add_argument("--event", default="")
    c.add_argument("--count", default="")
    c.add_argument("--auto-public", default="")
    c.add_argument("--force", default="")
    c.add_argument("--github-output")
    p = sub.add_parser("plan")
    p.add_argument("--date")
    p.add_argument("--count", type=int, default=MAX_CAP)
    p.add_argument("--cap", type=int, default=MAX_CAP)
    p.add_argument("--force", action="store_true")
    p.add_argument("--test", action="store_true", help="auto_public is off: this batch doesn't count as today's")
    p.add_argument("--out", default="pub")
    p.add_argument("--uploads-dir", default=str(ROOT / "channel" / "uploads"))
    p.add_argument("--scripts-root", default=str(ROOT / "channel" / "scripts" / "daily"))
    p.add_argument("--github-output")
    n = sub.add_parser("need-paths", help="sparse-checkout patterns the upload step needs on shorts-output")
    n.add_argument("--day", required=True)
    n.add_argument("--out", default="pub")
    n.add_argument("--uploads-dir", default=str(ROOT / "channel" / "uploads"))
    r = sub.add_parser("review")
    r.add_argument("id")
    r.add_argument("--day", required=True)
    r.add_argument("--out", default="pub")
    for name in ("upload", "schedule", "report", "publish"):
        x = sub.add_parser(name)
        x.add_argument("--day", required=True)
        x.add_argument("--out", default="pub")
        x.add_argument("--cap", type=int, default=MAX_CAP)
        x.add_argument("--uploads-dir", default=str(ROOT / "channel" / "uploads"))
        x.add_argument("--auto-public", default="true")
        x.add_argument("--done", default=str(ROOT / "channel" / "topics_done.json"))
        x.add_argument("--error", default=None)
    a = ap.parse_args(argv)

    if a.cmd == "config":
        trig = jload(ROOT / "channel" / "daily_trigger.json", {}) if a.event == "push" else {}
        count = int(trig.get("count", a.count or MAX_CAP))
        auto = str(trig.get("auto_public", a.auto_public or "true")).lower() == "true"
        force = str(trig.get("force", a.force or "false")).lower() == "true"
        count = max(0, min(MAX_CAP, count))
        gh_out(a.github_output, count=str(count), auto_public=str(auto).lower(), force=str(force).lower(),
               date=today_et().isoformat())
        print(json.dumps({"count": count, "auto_public": auto, "force": force}))
        return 0

    out = Path(a.out)
    if a.cmd == "need-paths":
        pats = ["/uploads/", "/daily/pending.json", "/daily/cap.json", "/analytics/", f"/daily/{a.day}/"]
        pats += sorted({f"/daily/{p['day']}/" for p in pending(out)})
        pats += [f"/{it['id']}/" for it in legacy_backlog(Path(a.uploads_dir), out)]
        print("\n".join(dict.fromkeys(pats)))
        return 0
    if a.cmd == "plan":
        date = dt.date.fromisoformat(a.date) if a.date else today_et()
        day = day_key(out, date, a.force)
        if day is None:
            print(f"{date}: today's batch already ran; nothing to plan")
            gh_out(a.github_output, status="skipped", day=date.isoformat(), count="0", ids="[]")
            return 0
        backlog = backlog_size(Path(a.uploads_dir), out)
        target = cap_target(out)
        print(f"daily target {target} (goal {CAP}, lower only if YouTube's upload limit is lower), backlog {backlog}")
        n = min(a.count, max(0, target - backlog))
        sdir = Path(a.scripts_root) / day
        if n == 0:
            rec = {"date": date.isoformat(), "day": day, "status": "backlog only", "backlog": backlog,
                   "count_wanted": 0, "made": [], "candidates": [], **({"test": True} if a.test else {})}
            jdump(sdir / "plan.json", rec)
            print(f"backlog of {backlog} fills this run's {a.cap} uploads; no new Shorts today")
            gh_out(a.github_output, status="backlog", day=day, count="0", ids="[]", backlog=str(backlog))
            return 0
        try:
            from .gemini import Gemini
            from .search import Searcher
            rec = plan(date, day, n, Gemini(), factcheck.Fetcher(), sdir, searcher=Searcher())
        except Exception as e:                      # fail closed: no scripts; the report says why
            traceback.print_exc()
            rec = {"date": date.isoformat(), "day": day, "status": "failed", "count_wanted": n, "made": [],
                   "candidates": [], "error": f"{type(e).__name__}: {str(e)[:300]}"}
            for f in sdir.glob("d*.json"):
                f.unlink()
        rec["backlog"] = backlog
        if a.test:
            rec["test"] = True
        jdump(sdir / "plan.json", rec)
        if rec["status"] == "failed":
            gh_out(a.github_output, status="failed", day=day, count="0", ids="[]", backlog=str(backlog))
            return 0
        ids = [m["id"] for m in rec["made"]]
        print(json.dumps({"day": day, "made": ids, "backlog": backlog}))
        gh_out(a.github_output, status="planned", day=day, count=str(len(ids)), ids=json.dumps(ids),
               backlog=str(backlog))
        return 0

    if a.cmd == "review":
        d = out / "daily" / a.day / a.id
        script, facts = jload(d / "script.json"), jload(d / "facts.json")
        if not d.exists() or not script or facts is None:
            if d.exists():
                jdump(d / "review.json", {"id": a.id, "passed": False, "problems": ["script or facts missing"]})
            print(f"{a.id}: nothing to review")
            return 0
        try:
            from .gemini import Gemini
            gem = Gemini()
        except Exception as e:
            jdump(d / "review.json", {"id": a.id, "passed": False, "problems": [f"Gemini unavailable: {e}"]})
            return 0
        res = review.review(d, script, facts, gem)
        print(f"{a.id}: {'PASSED' if res['passed'] else 'failed'} {res['problems'][:3]}")
        return 0

    auto = str(a.auto_public).lower() == "true"
    if a.cmd in ("upload", "publish"):
        st = upload(a.day, out, Path(a.uploads_dir), a.cap)
        print("upload limit log:", json.dumps(record_cap(out, a.day, st, a.cap)["history"][-1]))
        print(json.dumps({k: st[k] for k in ("uploaded", "queued", "stopped")}, indent=1))
    if a.cmd in ("schedule", "publish"):
        st = schedule(a.day, out, auto)
        print(json.dumps({k: st[k] for k in ("scheduled", "kept_private")}, indent=1))
    if a.cmd in ("report", "publish"):
        report(a.day, out, Path(a.done) if a.done else None, a.error)
        print((out / "daily" / a.day / "report.md").read_text())
        st = jload(out / "daily" / a.day / "state.json") or {}
        if a.error or st.get("errors"):
            return 1                                    # visible red run; everything is already recorded
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
