import json
import os
import re
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "https://coinplay.com"
FEED_PATH = (
    "/service-api/LiveFeed/Get1x2_VZip"
    "?sports=85&champs=2648573&count=50&lng=ar_AE&gr=518&mode=4&country=8&partner=288&getEmpty=true"
)
EVENTS_PATH_TMPL = (
    "/service-api/main-live-feed/v3/gameEvents"
    "?cfView=3&countEvents=250&country=8&fcountry=8&gameId={game_id}&gr=518&lng=ar_AE&ref=288"
)

STATE_FILE = "fifa_4x4_finished_only_state.json"
COOKIE_FILE = "coinplay_cookie.txt"

POLL_INTERVAL_SECONDS = 8
MISSING_CYCLES_TO_FINISH = 3

TG_BOT_TOKEN = os.environ.get(
    "TG_BOT_TOKEN",
    "9049376413:AAFJiuMw8iZd0VHemz7-N7o88Kz4YPnsB3c",
).strip()
CHANNEL_ID = os.environ.get(
    "TG_CHANNEL_ID",
    "-1005841616300",
).strip()

EMBEDDED_COOKIE = (
    "typeBetNames=full; coefview=0; lng=ar; flaglng=ar; "
    "_ga=GA1.1.900544651.1795307418; _ym_uid=1795307421848430833; "
    "_ym_d=1795307421; _gcl_au=1.1.1761369671.1795307421; "
    "right_side=right; application_locale=ar_EG; "
    "__user_id=uid-3588082060.5633251995; uplifto_vid=bc4e979f-5c2c-4154-848f-c8bc6d0cde04; "
    "_cs_c=0; _fbp=fb.1.1795307428998.526040968895882046.AQYAAQMC; "
    "che_g=9d93f746-63b5-e11c-dafd-173635432a3f; "
    "sh.session.id=c374ca03-1c79-4971-94e8-2583df8e67f9; "
    "uhash=f3119d1287129a02981a549d3eac17f7; cur=USDT; "
    "firstAuthRedirect=1; afterRegistration=10; "
    "fatman_uuid=f1f6e6b2-fa52-4067-8cb9-7ca642994ccb; "
    "platform_type=desktop; v3fr=1; "
    "SESSION=97c7dd12b9aa5539d85fa48a2d5264c6; "
    "visit=1-fa5a37477ef0e3df52e838cff953e0dc; "
    "fast_coupon=true; completed_user_settings=true; tzo=0; unfixedRight=1; "
    "hdt=Tu8nJWElI5duPEAkNaYbtpU6MnjWx9ZrI3%2BViGhZ9nd0SyjOyuiKkvSvk31PS6rrdq8X7WKVkV488Cm%2FA5l1LhXk8IpDc3usUSg45WjKAsZmOb9icHs6R3kqoTYBkBu4Ucm5XfSGY4qT54jn8sssnnZT30GN3EM3cuDPr86JB60whuoq93TnDCSR38kk%2BYzTuPzSeGZWwZFAK%2FOmE7h6KY0CsXNoDVXk%2B7a5oPLAkqBPJJCeyQin5%2Fk4qTa3ffeF1SYqLzspdv4nnqcfrmfVR4Efr4zt3TDNCw5dbXsVcweRZ22pRakWlWDQ4pbGEgO8iv5crlr55infUoTzb3r1gZa63JQ%3D; "
    "PAY_SESSION=890cde61b8172f5a1e0ea5fbe0817e7c; _ym_isad=2; mdd=0; ggru=160; "
    "leftMenuClosedGroupsId=%5B%5D; _glhf=1796096172"
)

PATTERN_AR_LABEL = {
    "O->O": ("فردي فردي", True),
    "E->O": ("زوجي فردي", True),
    "O->E": ("فردي زوجي", True),
    "E->E": ("زوجي زوجي", False),
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "ar-EG,ar;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://coinplay.com/ar/live/fifa/2648573-fc-24-4x4-england-championship",
    "X-Requested-With": "XMLHttpRequest",
    "Connection": "close",
}

_REQUESTS_SESSION = None


def get_requests_session():
    global _REQUESTS_SESSION
    try:
        import requests  # type: ignore
        from requests.adapters import HTTPAdapter  # type: ignore
        from urllib3.util.retry import Retry  # type: ignore

        if _REQUESTS_SESSION is None:
            sess = requests.Session()
            retry = Retry(
                total=3,
                backoff_factor=0.6,
                status_forcelist=[429, 500, 502, 503, 504],
                allowed_methods=["GET", "POST"],
                raise_on_status=False,
            )
            adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=4)
            sess.mount("https://", adapter)
            sess.mount("http://", adapter)
            _REQUESTS_SESSION = sess
        return _REQUESTS_SESSION
    except Exception:
        return None


def load_cookie() -> str:
    env_cookie = os.environ.get("COINPLAY_COOKIE", "").strip()
    if env_cookie:
        return env_cookie
    if os.path.exists(COOKIE_FILE):
        with open(COOKIE_FILE, "r", encoding="utf-8") as f:
            txt = f.read().strip()
            if txt:
                return txt
    return EMBEDDED_COOKIE


def http_get_json(url: str, headers: dict | None = None) -> dict | None:
    hdrs = dict(headers or {})
    sess = get_requests_session()
    if sess is not None:
        for attempt in range(2):
            try:
                resp = sess.get(url, headers=hdrs, timeout=15)
                if resp.status_code != 200:
                    return None
                return resp.json()
            except Exception:
                if attempt == 0:
                    time.sleep(0.8)
                    continue
                return None

    req = Request(url, headers=hdrs, method="GET")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except (HTTPError, URLError, json.JSONDecodeError, Exception):
        return None


def http_post_json(url: str, payload: dict) -> dict | None:
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json", "Connection": "close"}
    sess = get_requests_session()
    if sess is not None:
        for attempt in range(2):
            try:
                resp = sess.post(url, json=payload, headers={"Connection": "close"}, timeout=15)
                if resp.status_code != 200:
                    return None
                return resp.json()
            except Exception:
                if attempt == 0:
                    time.sleep(0.8)
                    continue
                return None

    req = Request(url, data=body, headers=headers, method="POST")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except (HTTPError, URLError, json.JSONDecodeError, Exception):
        return None


def tg_send_message(text: str) -> None:
    if not TG_BOT_TOKEN or not CHANNEL_ID:
        return
    http_post_json(
        f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
        {
            "chat_id": str(CHANNEL_ID),
            "text": text,
            "disable_web_page_preview": True,
        },
    )


def sanitize_hashtag_part(name: str) -> str:
    cleaned = re.sub(r"[^\w\u0600-\u06FF\u0400-\u04FF]+", "", str(name or ""), flags=re.UNICODE)
    return cleaned or "Team"


def match_hashtag(m: dict) -> str:
    t1 = sanitize_hashtag_part(m.get("opp1") or "Team1")
    t2 = sanitize_hashtag_part(m.get("opp2") or "Team2")
    return f"#{t1}_{t2}"


def parity_label(a: int, b: int) -> str:
    return "ODD" if (int(a) + int(b)) % 2 != 0 else "EVEN"


def parse_score_str(val: str | None) -> tuple[int, int] | None:
    if not val or not isinstance(val, str):
        return None
    m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", val)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def format_colon_score(val: str | None) -> str:
    parsed = parse_score_str(val)
    if not parsed:
        return "-"
    return f"{parsed[0]}:{parsed[1]}"


def is_explicitly_finished_text(txt: str | None) -> bool:
    if not txt:
        return False
    low = str(txt).strip().lower()
    return any(
        k in low
        for k in (
            "full time",
            "full-time",
            "final",
            "finished",
            "ended",
            "انتهت",
            "انتهى",
            "نهاية",
            "матч завершён",
            "завершен",
        )
    )


def extract_from_game_events(ev_json: dict) -> dict | None:
    sc = ev_json.get("scores") if isinstance(ev_json, dict) else None
    if not isinstance(sc, dict):
        return None

    period_scores = sc.get("periodScores") if isinstance(sc.get("periodScores"), list) else []
    p1_obj = next((p for p in period_scores if int(p.get("period", -1)) == 1), {})
    p2_obj = next((p for p in period_scores if int(p.get("period", -1)) == 2), {})

    has_any = (
        isinstance(sc.get("fullScore"), str) and ("-" in sc["fullScore"] or ":" in sc["fullScore"])
    ) or ("scoreOpp1" in sc) or ("scoreOpp2" in sc) or bool(period_scores)

    if not has_any:
        return None

    h1a = int(p1_obj.get("scoreOpp1") or 0)
    h1b = int(p1_obj.get("scoreOpp2") or 0)

    ft_parsed = parse_score_str(sc.get("fullScore"))
    if ft_parsed:
        fta, ftb = ft_parsed
    else:
        fs_detail = sc.get("fullScoreDetail") if isinstance(sc.get("fullScoreDetail"), dict) else {}
        fta = int(sc.get("scoreOpp1") if sc.get("scoreOpp1") is not None else (fs_detail.get("scoreOpp1") or 0))
        ftb = int(sc.get("scoreOpp2") if sc.get("scoreOpp2") is not None else (fs_detail.get("scoreOpp2") or 0))

    h2a = int(p2_obj["scoreOpp1"]) if p2_obj.get("scoreOpp1") is not None else max(0, fta - h1a)
    h2b = int(p2_obj["scoreOpp2"]) if p2_obj.get("scoreOpp2") is not None else max(0, ftb - h1b)

    p1 = parity_label(h1a, h1b)
    p2 = parity_label(h2a, h2b)
    period_name = str(sc.get("currentPeriodName") or "")

    return {
        "h1": f"{h1a}:{h1b}",
        "h2": f"{h2a}:{h2b}",
        "ft": f"{fta}:{ftb}",
        "p1": p1,
        "p2": p2,
        "pattern": f"{p1[0]}->{p2[0]}",
        "explicit_end": is_explicitly_finished_text(period_name) or bool(sc.get("isFinished")),
    }


def parse_live_game(g: dict) -> dict | None:
    if not isinstance(g, dict) or g.get("I") is None:
        return None

    league = str(g.get("LE") or g.get("L") or "")
    if league and "4x4" not in league:
        return None

    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    ps = sc.get("PS") if isinstance(sc.get("PS"), list) else []
    p1_item = next((x.get("Value") for x in ps if int(x.get("Key", -1)) == 1 and isinstance(x.get("Value"), dict)), None)
    p2_item = next((x.get("Value") for x in ps if int(x.get("Key", -1)) == 2 and isinstance(x.get("Value"), dict)), None)
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}
    has_fs = ("S1" in fs) and ("S2" in fs)
    cp = int(sc.get("CP") or 0)

    is_upcoming = (
        (sc.get("I") == "رهان قبل اللعبة" and cp == 0 and not p1_item and not p2_item)
        or (not has_fs and len(ps) == 0 and cp == 0)
    )
    if is_upcoming:
        return None

    opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
    cps_str = str(sc.get("CPS") or "")
    explicit_end = is_explicitly_finished_text(cps_str) or is_explicitly_finished_text(str(sc.get("SLS") or ""))

    h1a = int(p1_item.get("S1") or 0) if p1_item else 0
    h1b = int(p1_item.get("S2") or 0) if p1_item else 0
    fta = int(fs.get("S1") or 0) if has_fs else (h1a + (int(p2_item.get("S1") or 0) if p2_item else 0))
    ftb = int(fs.get("S2") or 0) if has_fs else (h1b + (int(p2_item.get("S2") or 0) if p2_item else 0))
    h2a = int(p2_item.get("S1") or 0) if p2_item else max(0, fta - h1a)
    h2b = int(p2_item.get("S2") or 0) if p2_item else max(0, ftb - h1b)

    h1 = f"{h1a}:{h1b}" if p1_item else None
    h2 = f"{h2a}:{h2b}" if (p2_item or has_fs) else None
    ft = f"{fta}:{ftb}" if (has_fs or (p1_item and p2_item)) else None

    p1 = parity_label(h1a, h1b) if h1 else None
    p2 = parity_label(h2a, h2b) if h2 else None
    pattern = f"{p1[0]}->{p2[0]}" if (p1 and p2) else None

    return {
        "id": str(g["I"]),
        "opp1": opp1,
        "opp2": opp2,
        "h1": h1,
        "h2": h2,
        "ft": ft,
        "p1": p1,
        "p2": p2,
        "pattern": pattern,
        "is_finished": explicit_end,
    }


def format_finished_post(m: dict) -> str:
    tag = match_hashtag(m)
    ft = format_colon_score(m.get("ft"))
    h1 = format_colon_score(m.get("h1"))
    h2 = format_colon_score(m.get("h2"))
    pat = m.get("pattern") or ""
    label, is_win = PATTERN_AR_LABEL.get(pat, ("", False))
    verdict_icon = "✅" if is_win else "❌"
    verdict_line = f"{verdict_icon} {label}".strip() if label else verdict_icon

    return (
        f"{tag} 🏁 Матч завершён\n"
        f"{ft} ({h1} {h2}) #T20\n"
        f"{verdict_line}"
    )


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def sync_cycle(cookie: str, state: dict) -> None:
    headers = dict(DEFAULT_HEADERS)
    if cookie:
        headers["Cookie"] = cookie

    feed_json = http_get_json(f"{BASE_URL}{FEED_PATH}", headers=headers)
    if not feed_json:
        return

    raw_list = feed_json.get("Value") if isinstance(feed_json.get("Value"), list) else []
    live_matches: dict[str, dict] = {}
    for g in raw_list:
        rec = parse_live_game(g)
        if rec:
            live_matches[rec["id"]] = rec

    for gid, rec in live_matches.items():
        ev_json = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=gid)}", headers=headers)
        ev_scores = extract_from_game_events(ev_json or {})
        if ev_scores:
            if ev_scores.get("h1"):
                rec["h1"] = format_colon_score(ev_scores["h1"])
                p = parse_score_str(ev_scores["h1"])
                if p:
                    rec["p1"] = parity_label(p[0], p[1])
            if ev_scores.get("h2"):
                rec["h2"] = format_colon_score(ev_scores["h2"])
                p = parse_score_str(ev_scores["h2"])
                if p:
                    rec["p2"] = parity_label(p[0], p[1])
            if ev_scores.get("ft"):
                rec["ft"] = format_colon_score(ev_scores["ft"])
            if rec["p1"] and rec["p2"]:
                rec["pattern"] = f"{rec['p1'][0]}->{rec['p2'][0]}"
            if ev_scores.get("explicit_end"):
                rec["is_finished"] = True
        time.sleep(0.25)

    posted_ids = set(state.get("posted_ids") or [])
    last_seen_live: dict[str, dict] = dict(state.get("last_seen_live") or {})
    missing_counts: dict[str, int] = dict(state.get("missing_counts") or {})

    for gid, rec in live_matches.items():
        missing_counts[gid] = 0
        prev = last_seen_live.get(gid, {})
        merged = {**prev, **{k: v for k, v in rec.items() if v is not None}}
        if not merged.get("pattern") and merged.get("p1") and merged.get("p2"):
            merged["pattern"] = f"{merged['p1'][0]}->{merged['p2'][0]}"
        last_seen_live[gid] = merged

        if merged.get("is_finished") and gid not in posted_ids and (merged.get("ft") or merged.get("h1")):
            posted_ids.add(gid)
            tg_send_message(format_finished_post(merged))

    for gid, prev in list(last_seen_live.items()):
        if gid in live_matches or gid in posted_ids:
            continue
        missing_counts[gid] = int(missing_counts.get(gid) or 0) + 1
        if missing_counts[gid] >= MISSING_CYCLES_TO_FINISH and (prev.get("ft") or prev.get("h1")):
            if not prev.get("pattern") and prev.get("p1") and prev.get("p2"):
                prev["pattern"] = f"{prev['p1'][0]}->{prev['p2'][0]}"
            posted_ids.add(gid)
            tg_send_message(format_finished_post(prev))
            last_seen_live.pop(gid, None)

    state["posted_ids"] = list(posted_ids)[-500:]
    state["last_seen_live"] = {k: v for k, v in last_seen_live.items() if k not in posted_ids}
    state["missing_counts"] = {k: v for k, v in missing_counts.items() if k not in posted_ids}
    save_json(STATE_FILE, state)
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Live now: {len(live_matches)} | Finished sent: {len(posted_ids)}")


def main() -> None:
    cookie = load_cookie()
    state = load_json(STATE_FILE, {})
    while True:
        try:
            sync_cycle(cookie, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error handled: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
