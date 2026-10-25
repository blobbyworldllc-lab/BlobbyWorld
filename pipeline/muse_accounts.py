"""
Several Muse accounts, switched in code when one nears its limit.

A Muse account is one bridge folder: its watcher lives in that account's Muse
chat and reads that folder's inbox/. So an account = a name + a bridge folder,
registered in pipeline/muse_accounts.json (tracked). Usage per account lives in
pipeline/muse_usage.json (tracked, so the laptop and cloud sessions agree).

How usage is known (best available, never guessed):
  * Muse's own report: every job asks for `usage` in result.json
    ({"percent_used": 0-100, "remaining": "...", "resets_at": "..."}) and the
    last report is kept;
  * our own count of takes against the account's `takes_limit` (set it once you
    know the plan's size; unset means "don't estimate");
  * a quota error from Muse ("usage limit reached", "out of credits"...) marks
    the account full on the spot, whatever the numbers said.
The higher known percentage counts. With no information the account is used
until Muse says otherwise (shown as "unknown" in `list`).

Switching: the current account is kept until it reaches `switch_at_percent`
(default 90), then the least-used other enabled account takes over, between
shots only. Everything held per account is carried over by muse_bridge: the
previous shot's last frame (snapshots belong to one account) and the saved
character corrections (Muse's intermuse_context is per account).

  python pipeline/muse_accounts.py list
  python pipeline/muse_accounts.py add NAME --email you@gmail.com [--bridge-dir DIR] [--takes-limit N]
  python pipeline/muse_accounts.py setup NAME     # the message to paste into that account's Muse
  python pipeline/muse_accounts.py use NAME | report NAME PERCENT | reset NAME | enable NAME | disable NAME
"""

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
REGISTRY = BASE / "muse_accounts.json"
USAGE = BASE / "muse_usage.json"
DEFAULT_SWITCH_AT = 90.0
REPORT_FRESH_HOURS = 36

USAGE_REQUEST = (
    "Also add a top-level \"usage\" object to this job's result.json from your account's "
    "credit/usage page: {\"percent_used\": 0-100, \"remaining\": \"<what is left, in your own "
    "units>\", \"resets_at\": \"<ISO date or null>\"}. If you cannot see it, put null.")
EXHAUSTED = re.compile(
    r"(usage|credit|quota|rate|daily|weekly|monthly|generation)s?[ -]?(limit|quota)|out of (credits|generations)|"
    r"insufficient (credits|balance)|limit (has been )?(reached|exceeded)|quota (exceeded|reached)|"
    r"no (credits|generations) (left|remaining)|upgrade (your )?plan", re.I)


class AccountExhausted(Exception):
    """The account's quota is used up; the shot must run on another account."""

    def __init__(self, account: str, why: str = ""):
        super().__init__(f"Muse account '{account}' is out of credits: {why}")
        self.account, self.why = account, why


class AllAccountsFull(Exception):
    """Every enabled account is at or past the switch point."""


@dataclass
class Account:
    name: str
    bridge_dir: Path
    remote_bridge_dir: str = "~/workspace/video-bridge"
    email: str = ""
    enabled: bool = True
    takes_limit: int | None = None
    period_days: int = 7
    notes: str = ""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(t: datetime) -> str:
    return t.isoformat(timespec="seconds")


def _read(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8-sig"))
    return default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _config_muse() -> dict:
    return json.loads((BASE / "config.json").read_text(encoding="utf-8-sig")).get("muse", {})


# ---------------------------------------------------------------- registry

def registry() -> dict:
    return _read(REGISTRY, {"switch_at_percent": DEFAULT_SWITCH_AT, "accounts": []})


def switch_at() -> float:
    return float(registry().get("switch_at_percent", DEFAULT_SWITCH_AT))


def forced_by_env() -> bool:
    """VIDEO_BRIDGE_DIR pins one bridge (tests, ad-hoc runs): no switching."""
    return bool(os.environ.get("VIDEO_BRIDGE_DIR"))


def accounts() -> list[Account]:
    if forced_by_env():
        return [Account("env", Path(os.path.expanduser(os.environ["VIDEO_BRIDGE_DIR"])),
                        _config_muse().get("remote_bridge_dir") or "~/workspace/video-bridge")]
    rows = registry().get("accounts") or []
    if not rows:  # nothing registered yet: the one bridge the config always had
        cfg = _config_muse()
        return [Account("main", Path(os.path.expanduser(cfg.get("bridge_dir") or "~/workspace/video-bridge")),
                        cfg.get("remote_bridge_dir") or "~/workspace/video-bridge")]
    return [Account(name=r["name"], bridge_dir=Path(os.path.expanduser(r["bridge_dir"])),
                    remote_bridge_dir=r.get("remote_bridge_dir") or r["bridge_dir"], email=r.get("email", ""),
                    enabled=r.get("enabled", True), takes_limit=r.get("takes_limit"),
                    period_days=int(r.get("period_days", 7)), notes=r.get("notes", ""))
            for r in rows]


def get(name: str) -> Account:
    for a in accounts():
        if a.name == name:
            return a
    raise KeyError(f"no Muse account named '{name}' (see: muse_accounts.py list)")


def bridge_for(name: str | None) -> Path | None:
    try:
        return get(name).bridge_dir if name else None
    except KeyError:
        return None


# ---------------------------------------------------------------- usage

def _state() -> dict:
    return _read(USAGE, {"current": None, "accounts": {}})


def _fresh(acct: Account, st: dict, now: datetime) -> dict:
    """The usage record, rolled over when its period has ended."""
    rec = st["accounts"].setdefault(acct.name, {})
    start = rec.get("period_start")
    if not start or now - datetime.fromisoformat(start) > timedelta(days=acct.period_days):
        rec.clear()
        rec.update({"period_start": _iso(now), "takes": 0})
    return rec


def percent_used(acct: Account, now: datetime | None = None) -> float | None:
    """The highest known percentage, or None when nothing is known."""
    now = now or _now()
    st = _state()
    rec = _fresh(acct, st, now)
    until = rec.get("exhausted_until")
    if until and datetime.fromisoformat(until) > now:
        return 100.0
    known = []
    if rec.get("reported_percent") is not None and rec.get("reported_at"):
        if now - datetime.fromisoformat(rec["reported_at"]) <= timedelta(hours=REPORT_FRESH_HOURS):
            known.append(float(rec["reported_percent"]))
    if acct.takes_limit:
        known.append(100.0 * rec.get("takes", 0) / acct.takes_limit)
    return max(known) if known else None


def _save(st: dict) -> None:
    _write(USAGE, st)


def record_takes(name: str, n: int) -> None:
    st = _state()
    rec = _fresh(get(name), st, _now())
    rec["takes"] = rec.get("takes", 0) + int(n)
    rec["last_used"] = _iso(_now())
    _save(st)


def record_report(name: str, usage: dict | None) -> float | None:
    """Keep what Muse said about its own usage (result.json "usage")."""
    if not isinstance(usage, dict):
        return None
    try:
        pct = float(usage["percent_used"])
    except (KeyError, TypeError, ValueError):
        return None
    st = _state()
    rec = _fresh(get(name), st, _now())
    rec.update(reported_percent=max(0.0, min(100.0, pct)), reported_at=_iso(_now()),
               remaining=usage.get("remaining"), resets_at=usage.get("resets_at"))
    _save(st)
    return rec["reported_percent"]


def mark_exhausted(name: str, why: str = "", hours: float | None = None) -> None:
    """Out of credits: unusable until the report/period says otherwise."""
    st = _state()
    acct = get(name)
    rec = _fresh(acct, st, _now())
    resets = rec.get("resets_at")
    until = datetime.fromisoformat(resets) if resets else _now() + timedelta(hours=hours or 24)
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    rec.update(exhausted_until=_iso(until), exhausted_why=why[:200])
    _save(st)


def looks_exhausted(result: dict) -> str | None:
    """The quota message in a Muse result, if its failure is a used-up account."""
    texts = [str(result.get("error") or ""), str(result.get("message") or "")]
    clips = result.get("clips", result.get("results")) or []
    for e in (clips.values() if isinstance(clips, dict) else clips):
        if isinstance(e, dict):
            texts += [str(e.get("error") or ""), str(e.get("errors") or "")]
    for t in texts:
        if t and EXHAUSTED.search(t):
            return t[:200]
    return None


# ---------------------------------------------------------------- choosing

def current_name() -> str | None:
    return _state().get("current")


def choose(prefer: str | None = None) -> Account:
    """The account to use for the next shot. Sticky: the current one is kept
    until it reaches the switch point; then the least-used other one."""
    usable = [a for a in accounts() if a.enabled]
    if not usable:
        raise AllAccountsFull("no enabled Muse accounts (muse_accounts.py list)")
    limit = switch_at()
    pct = {a.name: percent_used(a) for a in usable}
    keep = prefer or current_name()
    for a in usable:
        if a.name == keep and (pct[a.name] is None or pct[a.name] < limit):
            return _remember(a)
    ok = [a for a in usable if pct[a.name] is None or pct[a.name] < limit]
    if not ok:
        raise AllAccountsFull("every Muse account is at or above " + f"{limit:g}% ("
                              + ", ".join(f"{a.name} {pct[a.name]:.0f}%" for a in usable if pct[a.name] is not None)
                              + "). Add an account (muse_accounts.py add) or wait for a reset.")
    best = min(ok, key=lambda a: (pct[a.name] if pct[a.name] is not None else 0.0, a.name))
    return _remember(best)


def active() -> Account:
    """The account in use now (never raises): the remembered one if still enabled, else the first."""
    usable = [x for x in accounts() if x.enabled] or accounts()
    name = current_name()
    return next((x for x in usable if x.name == name), usable[0])


def _remember(acct: Account) -> Account:
    st = _state()
    if st.get("current") != acct.name:
        st["current"] = acct.name
        _save(st)
    return acct


# ---------------------------------------------------------------- CLI

def _describe(a: Account, now: datetime) -> str:
    p = percent_used(a, now)
    rec = _state()["accounts"].get(a.name, {})
    bits = [f"{'on ' if a.enabled else 'OFF'} {a.name:<10} " + (f"{p:5.1f}%" if p is not None else "unknown"),
            f"takes {rec.get('takes', 0)}" + (f"/{a.takes_limit}" if a.takes_limit else ""),
            str(a.bridge_dir)]
    if rec.get("exhausted_until") and datetime.fromisoformat(rec["exhausted_until"]) > now:
        bits.append(f"FULL until {rec['exhausted_until'][:16]}")
    return "  ".join(bits)


def _setup_message(a: Account) -> str:
    import setup_laptop
    return setup_laptop.MUSE_MESSAGE.format(bridge=str(a.bridge_dir))


def main():
    ap = argparse.ArgumentParser(description="Muse accounts: list, add, switch by usage.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    a = sub.add_parser("add")
    a.add_argument("name")
    a.add_argument("--email", default="")
    a.add_argument("--bridge-dir")
    a.add_argument("--takes-limit", type=int)
    a.add_argument("--period-days", type=int, default=7)
    for c in ("use", "enable", "disable", "reset", "setup"):
        sub.add_parser(c).add_argument("name")
    r = sub.add_parser("report")
    r.add_argument("name")
    r.add_argument("percent", type=float)
    args = ap.parse_args()
    now = _now()
    try:
        if args.cmd == "list":
            if forced_by_env():
                print("VIDEO_BRIDGE_DIR is set: one fixed bridge, account switching is off.")
            print(f"switch at {switch_at():g}%   current: {current_name() or '-'}")
            for acct in accounts():
                print(_describe(acct, now))
            return
        reg = registry()
        if args.cmd == "add":
            if any(x["name"] == args.name for x in reg["accounts"]):
                raise SystemExit(f"'{args.name}' already exists")
            folder = args.bridge_dir or f"~/workspace/video-bridge-{args.name}"
            if not reg["accounts"]:  # keep the account the config already used
                cfg = _config_muse()
                reg["accounts"].append({"name": "main", "bridge_dir": cfg.get("bridge_dir") or
                                        "~/workspace/video-bridge", "email": "", "enabled": True})
                print("registered the existing bridge as 'main' (set its email with --email on a re-add, "
                      "or edit pipeline/muse_accounts.json)")
            reg["accounts"].append({"name": args.name, "email": args.email, "bridge_dir": folder,
                                    "enabled": True, "takes_limit": args.takes_limit,
                                    "period_days": args.period_days})
            reg.setdefault("switch_at_percent", DEFAULT_SWITCH_AT)
            _write(REGISTRY, reg)
            Path(os.path.expanduser(folder)).mkdir(parents=True, exist_ok=True)
            print(f"added '{args.name}' -> {folder}\nNext, paste this into that account's Muse chat:\n")
            print(_setup_message(get(args.name)))
            return
        acct = get(args.name)
        if args.cmd == "setup":
            print(_setup_message(acct))
        elif args.cmd == "use":
            _remember(acct)
            print(f"current account: {acct.name}")
        elif args.cmd in ("enable", "disable"):
            for row in reg["accounts"]:
                if row["name"] == acct.name:
                    row["enabled"] = args.cmd == "enable"
            _write(REGISTRY, reg)
            print(f"{acct.name}: {args.cmd}d")
        elif args.cmd == "reset":
            st = _state()
            st["accounts"].pop(acct.name, None)
            _save(st)
            print(f"{acct.name}: usage reset")
        elif args.cmd == "report":
            record_report(acct.name, {"percent_used": args.percent, "remaining": "owner reported"})
            print(f"{acct.name}: {args.percent:g}% recorded")
    except KeyError as e:
        print(f"STOPPED: {e.args[0]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
