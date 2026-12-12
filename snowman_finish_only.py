import json
import os
import re
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "https://coinplay.com"
CHAMP_ID = "1939256"
import json
import os
import re
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "https://coinplay.com"
CHAMP_ID = "1939256"

FEED_PATH = (
    f"/service-api/LiveFeed/Get1x2_VZip"
    f"?sports=85&champs={CHAMP_ID}&count=50&lng=ar_AE&gr=518&mode=4&country=8&partner=288&getEmpty=true"
)
EVENTS_PATH_TMPL = (
    "/service-api/main-live-feed/v3/gameEvents"
    "?cfView=3&countEvents=250&country=8&fcountry=8&gameId={game_id}&gr=518&lng=ar_AE&ref=288"
)

STATE_FILE = "fifa18_penalty_state.json"
COOKIE_FILE = "coinplay_cookie.txt"

POLL_INTERVAL_SECONDS = 5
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

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "ar-EG,ar;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": f"https://coinplay.com/live/fifa/{CHAMP_ID}-fifa18-penalty/",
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
                backoff_factor=0.5,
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
                    time.sleep(0.6)
                    continue
                return None

    req = Request(url, headers=hdrs, method="GET")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except (HTTPError, URLError, json.JSONDecodeError, Exception):
        return None


def http_post_json(url: str, payload: dict) -> dict | None:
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
                    time.sleep(0.6)
                    continue
                return None

    body = json.dumps(payload).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json", "Connection": "close"}, method="POST")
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


def is_prematch(g: dict) -> bool:
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    ps = sc.get("PS") if isinstance(sc.get("PS"), list) else []
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}
    info_txt = str(sc.get("I") or "")
    sls_txt = str(sc.get("SLS") or "")
    has_score = ("S1" in fs and "S2" in fs) or len(ps) > 0

    if not has_score and ("قبل" in info_txt or "يبدأ بعد" in sls_txt):
        return True
    return not has_score and int(sc.get("CP") or 0) == 0


def parse_exact_score(val) -> tuple[int, int] | None:
    if val is None:
        return None
    m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", str(val).strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def format_market_label(item: dict, opp1: str, opp2: str) -> tuple[str, dict]:
    t_code = item.get("T")
    g_code = item.get("G")
    p_val = item.get("P")

    exact = parse_exact_score(p_val)
    if exact:
        return f"Correct Score {exact[0]}-{exact[1]}", {"kind": "exact_score", "s1": exact[0], "s2": exact[1]}

    if t_code == 1:
        return f"1x2 - {opp1}", {"kind": "1x2", "side": 1}
    if t_code == 2:
        return "1x2 - X", {"kind": "1x2", "side": 0}
    if t_code == 3:
        return f"1x2 - {opp2}", {"kind": "1x2", "side": 2}

    if t_code in (7, 8) and p_val is not None:
        try:
            line_num = float(p_val)
            side = 1 if t_code == 7 else 2
            team_name = opp1 if side == 1 else opp2
            sign_str = f"+{line_num:g}" if line_num > 0 else f"{line_num:g}"
            return f"Handicap {team_name} ({sign_str})", {"kind": "handicap", "side": side, "line": line_num}
        except (ValueError, TypeError):
            pass

    if t_code in (9, 10, 15, 16, 17, 18) and p_val is not None:
        try:
            line_num = float(p_val)
            if t_code in (9, 10):
                scope, prefix, is_over = "total", "Total", (t_code == 9)
            elif t_code in (15, 16):
                scope, prefix, is_over = "t1", f"Total 1 ({opp1})", (t_code == 15)
            else:
                scope, prefix, is_over = "t2", f"Total 2 ({opp2})", (t_code == 17)

            direction = "Over" if is_over else "Under"
            return f"{prefix} {direction} {line_num:g}", {
                "kind": "total",
                "scope": scope,
                "over": is_over,
                "line": line_num,
            }
        except (ValueError, TypeError):
            pass

    if t_code in (11, 12) and p_val is not None:
        try:
            min_goals = int(float(p_val))
            ans = "Yes" if t_code == 11 else "No"
            return f"Each Team To Score {min_goals} Or More - {ans}", {
                "kind": "btts_min",
                "min_goals": min_goals,
                "yes": t_code == 11,
            }
        except (ValueError, TypeError):
            pass

    if t_code in (13, 14):
        is_even = t_code == 14
        return ("Total Even - Yes" if is_even else "Total Even - No"), {"kind": "even_odd", "even": is_even}

    if t_code == 21:
        return f"{opp1} To Win To Nil - Yes", {"kind": "win_to_nil", "side": 1, "yes": True}
    if t_code == 22:
        return f"{opp1} To Win To Nil - No", {"kind": "win_to_nil", "side": 1, "yes": False}
    if t_code == 23:
        return f"{opp2} To Win To Nil - Yes", {"kind": "win_to_nil", "side": 2, "yes": True}
    if t_code == 24:
        return f"{opp2} To Win To Nil - No", {"kind": "win_to_nil", "side": 2, "yes": False}

    if t_code == 25:
        return "Extra Penalties - Yes", {"kind": "extra_penalties", "yes": True}
    if t_code == 26:
        return "Extra Penalties - No", {"kind": "extra_penalties", "yes": False}

    if g_code == 50 or t_code in (31, 32, 33):
        if t_code == 31:
            return f"After 5 Penalties - {opp1}", {"kind": "series5", "outcome": "1"}
        if t_code == 32:
            return "After 5 Penalties - X", {"kind": "series5", "outcome": "X"}
        if t_code == 33:
            return f"After 5 Penalties - {opp2}", {"kind": "series5", "outcome": "2"}

    p_part = f" ({p_val})" if p_val not in (None, "") else ""
    return f"Market [T={t_code}|G={g_code}]{p_part}", {"kind": "unknown", "T": t_code, "G": g_code, "P": p_val}


def extract_all_prematch_bets(g: dict) -> list[dict]:
    if not is_prematch(g):
        return []

    opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
    raw_items: list[dict] = []

    if isinstance(g.get("E"), list):
        for it in g["E"]:
            if isinstance(it, dict):
                raw_items.append(it)

    if isinstance(g.get("AE"), list):
        for grp in g["AE"]:
            if isinstance(grp, dict) and isinstance(grp.get("ME"), list):
                for it in grp["ME"]:
                    if isinstance(it, dict):
                        merged = dict(it)
                        if "G" not in merged and "G" in grp:
                            merged["G"] = grp["G"]
                        raw_items.append(merged)

    bets: list[dict] = []
    seen_keys: set[str] = set()

    for it in raw_items:
        coef = it.get("C")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            continue

        t_code = it.get("T")
        g_code = it.get("G")
        p_val = it.get("P")
        uniq = f"{t_code}|{g_code}|{p_val}"
        if uniq in seen_keys:
            continue
        seen_keys.add(uniq)

        label, meta = format_market_label(it, opp1, opp2)
        bets.append({
            "key": uniq,
            "T": t_code,
            "G": g_code,
            "P": p_val,
            "label": label,
            "meta": meta,
            "odd": round(float(coef), 2),
        })

    return bets


def capture_prematch_matches_and_bets(raw_list: list, state: dict) -> dict[str, dict]:
    registry: dict[str, dict] = dict(state.get("prematch_registry") or {})
    resolved: dict[str, dict] = {}

    for gid, entry in registry.items():
        if isinstance(entry, dict):
            resolved[str(gid)] = entry

    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None:
            continue
        gid = str(g["I"])

        if gid in registry and registry[gid].get("locked"):
            resolved[gid] = registry[gid]
            continue

        if is_prematch(g):
            opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
            opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
            record = {
                "game_id": gid,
                "code_tag": extract_match_code_tag(g),
                "time_tag": extract_time_tag(g),
                "opp1": opp1,
                "opp2": opp2,
                "bets": extract_all_prematch_bets(g),
                "captured_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "locked": True,
            }
            registry[gid] = record
            resolved[gid] = record

    state["prematch_registry"] = registry
    return resolved


def evaluate_bet(bet: dict, s1: int, s2: int) -> bool | None:
    meta = bet.get("meta") if isinstance(bet.get("meta"), dict) else {}
    kind = meta.get("kind")
    total_goals = s1 + s2

    if kind == "exact_score":
        return (s1 == int(meta.get("s1", -1))) and (s2 == int(meta.get("s2", -1)))

    if kind == "1x2":
        side = meta.get("side")
        if side == 1:
            return s1 > s2
        if side == 2:
            return s2 > s1
        if side == 0:
            return s1 == s2

    if kind == "handicap":
        side = meta.get("side")
        line = float(meta.get("line", 0.0))
        if side == 1:
            return (s1 + line) > s2
        if side == 2:
            return (s2 + line) > s1

    if kind == "total":
        scope = meta.get("scope", "total")
        line = float(meta.get("line", 0.0))
        is_over = bool(meta.get("over", True))
        val = s1 if scope == "t1" else (s2 if scope == "t2" else total_goals)
        if val == line:
            return None
        return (val > line) if is_over else (val < line)

    if kind == "btts_min":
        min_g = int(meta.get("min_goals", 1))
        both_reached = (s1 >= min_g) and (s2 >= min_g)
        return both_reached if bool(meta.get("yes", True)) else (not both_reached)

    if kind == "even_odd":
        is_even = (total_goals % 2) == 0
        return is_even if bool(meta.get("even", True)) else (not is_even)

    if kind == "win_to_nil":
        side = meta.get("side")
        yes = bool(meta.get("yes", True))
        won = ((s1 > s2) and (s2 == 0)) if side == 1 else ((s2 > s1) and (s1 == 0))
        return won if yes else (not won)

    if kind == "extra_penalties":
        extended = (s1 > 5) or (s2 > 5)
        return extended if bool(meta.get("yes", True)) else (not extended)

    if kind == "series5":
        outcome = meta.get("outcome")
        if outcome == "1":
            return s1 > s2
        if outcome == "2":
            return s2 > s1
        if outcome == "X":
            return s1 == s2

    return None


def parse_match_score_and_status(g: dict) -> tuple[int | None, int | None, bool]:
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}

    s1 = int(fs["S1"]) if "S1" in fs and fs["S1"] is not None else None
    s2 = int(fs["S2"]) if "S2" in fs and fs["S2"] is not None else None

    cps = str(sc.get("CPS") or "").lower()
    sls = str(sc.get("SLS") or "").lower()
    is_finished = any(
        k in f"{cps} {sls}"
        for k in ("final", "finish", "end", "انته", "نهاية", "завершен")
    )
    return s1, s2, is_finished


def extract_from_game_events(ev_json: dict) -> tuple[int | None, int | None, bool]:
    if not isinstance(ev_json, dict):
        return None, None, False
    sc = ev_json.get("scores") if isinstance(ev_json.get("scores"), dict) else {}
    s1 = int(sc["scoreOpp1"]) if sc.get("scoreOpp1") is not None else None
    s2 = int(sc["scoreOpp2"]) if sc.get("scoreOpp2") is not None else None

    full_score = str(sc.get("fullScore") or "")
    m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", full_score)
    if m:
        s1, s2 = int(m.group(1)), int(m.group(2))

    period_name = str(sc.get("currentPeriodName") or "").lower()
    is_finished = bool(sc.get("isFinished")) or any(
        k in period_name for k in ("full time", "full-time", "final", "finished", "ended")
    )
    return s1, s2, is_finished


def extract_match_code_tag(g: dict) -> str:
    num_val = g.get("N")
    if num_val is not None and str(num_val).strip():
        s = re.sub(r"[^\w#]+", "", str(num_val).strip())
        return s if s.startswith("#") else f"#N{s}"
    return f"#{g.get('I')}"


def extract_time_tag(g: dict) -> str:
    for field in ("S", "U"):
        ts_val = g.get(field)
        if isinstance(ts_val, (int, float)) and ts_val > 0:
            return datetime.fromtimestamp(int(ts_val)).strftime("#t_%H_%M")
    return datetime.now().strftime("#t_%H_%M")


def format_match_message(rec: dict) -> str:
    code_tag = rec.get("code_tag") or f"#{rec.get('id')}"
    time_tag = rec.get("time_tag") or datetime.now().strftime("#t_%H_%M")
    opp1 = rec.get("opp1") or "Team1"
    opp2 = rec.get("opp2") or "Team2"
    s1 = int(rec.get("s1") if rec.get("s1") is not None else 0)
    s2 = int(rec.get("s2") if rec.get("s2") is not None else 0)

    score_str = f"{s1}:{s2}"
    status_icon = "✅" if s1 != s2 else "❌"

    raw_bets = rec.get("bets") if isinstance(rec.get("bets"), list) else []
    bet_lines: list[str] = []

    for b in raw_bets:
        won = evaluate_bet(b, s1, s2)
        mark = "✅" if won is True else ("❌" if won is False else "▫️")
        bet_lines.append(f"{mark} {b['label']} {float(b['odd']):.2f}")

    bets_text = "\n".join(bet_lines) if bet_lines else "لا توجد رهانات مسجلة قبل البداية"

    return (
        f"🏁 {code_tag} {time_tag}\n"
        f"{status_icon} {opp1} ({score_str}) {opp2}\n"
        f"{bets_text}"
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


def sync_once(cookie: str, state: dict) -> None:
    headers = dict(DEFAULT_HEADERS)
    if cookie:
        headers["Cookie"] = cookie

    data = http_get_json(f"{BASE_URL}{FEED_PATH}", headers=headers)
    if not data:
        return

    raw_list = data.get("Value") if isinstance(data.get("Value"), list) else []
    pre_registry = capture_prematch_matches_and_bets(raw_list, state)

    posted_ids = set(state.get("posted_ids") or [])
    last_seen = dict(state.get("last_seen") or {})
    missing = dict(state.get("missing") or {})

    active_ids: set[str] = set()
    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None or is_prematch(g):
            continue
        gid = str(g["I"])
        active_ids.add(gid)
        missing[gid] = 0

        opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
        opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
        s1, s2, finished = parse_match_score_and_status(g)

        ev_json = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=gid)}", headers=headers)
        ev_s1, ev_s2, ev_finished = extract_from_game_events(ev_json or {})
        if ev_s1 is not None and ev_s2 is not None:
            s1, s2 = ev_s1, ev_s2
        if ev_finished:
            finished = True

        prev = last_seen.get(gid, {})
        pre_info = pre_registry.get(gid, {})

        rec = {
            "id": gid,
            "code_tag": pre_info.get("code_tag") or prev.get("code_tag") or extract_match_code_tag(g),
            "time_tag": pre_info.get("time_tag") or prev.get("time_tag") or extract_time_tag(g),
            "opp1": pre_info.get("opp1") or opp1,
            "opp2": pre_info.get("opp2") or opp2,
            "s1": s1 if s1 is not None else prev.get("s1"),
            "s2": s2 if s2 is not None else prev.get("s2"),
            "bets": pre_info.get("bets") or prev.get("bets") or [],
            "finished": finished or bool(prev.get("finished")),
        }
        last_seen[gid] = rec

        if rec["finished"] and gid not in posted_ids and rec.get("s1") is not None and rec.get("s2") is not None:
            posted_ids.add(gid)
            tg_send_message(format_match_message(rec))
        time.sleep(0.2)

    for gid, prev in list(last_seen.items()):
        if gid in active_ids or gid in posted_ids:
            continue
        missing[gid] = int(missing.get(gid) or 0) + 1
        if missing[gid] >= MISSING_CYCLES_TO_FINISH and prev.get("s1") is not None and prev.get("s2") is not None:
            posted_ids.add(gid)
            tg_send_message(format_match_message(prev))
            last_seen.pop(gid, None)

    state["posted_ids"] = list(posted_ids)[-500:]
    state["last_seen"] = {k: v for k, v in last_seen.items() if k not in posted_ids}
    state["missing"] = {k: v for k, v in missing.items() if k not in posted_ids}
    save_json(STATE_FILE, state)


def main() -> None:
    cookie = load_cookie()
    state = load_json(STATE_FILE, {})
    while True:
        try:
            sync_once(cookie, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
FEED_PATH = (
    f"/service-api/LiveFeed/Get1x2_VZip"
    f"?sports=85&champs={CHAMP_ID}&count=50&lng=ar_AE&gr=518&mode=4&country=8&partner=288&getEmpty=true"
)
EVENTS_PATH_TMPL = (
    "/service-api/main-live-feed/v3/gameEvents"
    "?cfView=3&countEvents=250&country=8&fcountry=8&gameId={game_id}&gr=518&lng=ar_AE&ref=288"
)

STATE_FILE = "fifa18_penalty_state.json"
COOKIE_FILE = "coinplay_cookie.txt"

POLL_INTERVAL_SECONDS = 5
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

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "ar-EG,ar;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": f"https://coinplay.com/live/fifa/{CHAMP_ID}-fifa18-penalty/",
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
                backoff_factor=0.5,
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
                    time.sleep(0.6)
                    continue
                return None

    req = Request(url, headers=hdrs, method="GET")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except (HTTPError, URLError, json.JSONDecodeError, Exception):
        return None


def http_post_json(url: str, payload: dict) -> dict | None:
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
                    time.sleep(0.6)
                    continue
                return None

    body = json.dumps(payload).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json", "Connection": "close"}, method="POST")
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


def is_prematch(g: dict) -> bool:
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    ps = sc.get("PS") if isinstance(sc.get("PS"), list) else []
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}
    info_txt = str(sc.get("I") or "")
    sls_txt = str(sc.get("SLS") or "")
    has_score = ("S1" in fs and "S2" in fs) or len(ps) > 0

    if not has_score and ("قبل" in info_txt or "يبدأ بعد" in sls_txt):
        return True
    return not has_score and int(sc.get("CP") or 0) == 0


def parse_exact_score(val) -> tuple[int, int] | None:
    if val is None:
        return None
    m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", str(val).strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def format_market_label(item: dict, opp1: str, opp2: str) -> tuple[str, dict]:
    t_code = item.get("T")
    g_code = item.get("G")
    p_val = item.get("P")

    exact = parse_exact_score(p_val)
    if exact:
        return f"Correct Score {exact[0]}-{exact[1]}", {"kind": "exact_score", "s1": exact[0], "s2": exact[1]}

    if t_code == 1:
        return f"1x2 - {opp1}", {"kind": "1x2", "side": 1}
    if t_code == 2:
        return "1x2 - X", {"kind": "1x2", "side": 0}
    if t_code == 3:
        return f"1x2 - {opp2}", {"kind": "1x2", "side": 2}

    if t_code in (7, 8) and p_val is not None:
        try:
            line_num = float(p_val)
            side = 1 if t_code == 7 else 2
            team_name = opp1 if side == 1 else opp2
            sign_str = f"+{line_num:g}" if line_num > 0 else f"{line_num:g}"
            return f"Handicap {team_name} ({sign_str})", {"kind": "handicap", "side": side, "line": line_num}
        except (ValueError, TypeError):
            pass

    if t_code in (9, 10, 15, 16, 17, 18) and p_val is not None:
        try:
            line_num = float(p_val)
            if t_code in (9, 10):
                scope, prefix, is_over = "total", "Total", (t_code == 9)
            elif t_code in (15, 16):
                scope, prefix, is_over = "t1", f"Total 1 ({opp1})", (t_code == 15)
            else:
                scope, prefix, is_over = "t2", f"Total 2 ({opp2})", (t_code == 17)

            direction = "Over" if is_over else "Under"
            return f"{prefix} {direction} {line_num:g}", {
                "kind": "total",
                "scope": scope,
                "over": is_over,
                "line": line_num,
            }
        except (ValueError, TypeError):
            pass

    if t_code in (11, 12) and p_val is not None:
        try:
            min_goals = int(float(p_val))
            ans = "Yes" if t_code == 11 else "No"
            return f"Each Team To Score {min_goals} Or More - {ans}", {
                "kind": "btts_min",
                "min_goals": min_goals,
                "yes": t_code == 11,
            }
        except (ValueError, TypeError):
            pass

    if t_code in (13, 14):
        is_even = t_code == 14
        return ("Total Even - Yes" if is_even else "Total Even - No"), {"kind": "even_odd", "even": is_even}

    if t_code == 21:
        return f"{opp1} To Win To Nil - Yes", {"kind": "win_to_nil", "side": 1, "yes": True}
    if t_code == 22:
        return f"{opp1} To Win To Nil - No", {"kind": "win_to_nil", "side": 1, "yes": False}
    if t_code == 23:
        return f"{opp2} To Win To Nil - Yes", {"kind": "win_to_nil", "side": 2, "yes": True}
    if t_code == 24:
        return f"{opp2} To Win To Nil - No", {"kind": "win_to_nil", "side": 2, "yes": False}

    if t_code == 25:
        return "Extra Penalties - Yes", {"kind": "extra_penalties", "yes": True}
    if t_code == 26:
        return "Extra Penalties - No", {"kind": "extra_penalties", "yes": False}

    if g_code == 50 or t_code in (31, 32, 33):
        if t_code == 31:
            return f"After 5 Penalties - {opp1}", {"kind": "series5", "outcome": "1"}
        if t_code == 32:
            return "After 5 Penalties - X", {"kind": "series5", "outcome": "X"}
        if t_code == 33:
            return f"After 5 Penalties - {opp2}", {"kind": "series5", "outcome": "2"}

    p_part = f" ({p_val})" if p_val not in (None, "") else ""
    return f"Market [T={t_code}|G={g_code}]{p_part}", {"kind": "unknown", "T": t_code, "G": g_code, "P": p_val}


def extract_all_prematch_bets(g: dict) -> list[dict]:
    if not is_prematch(g):
        return []

    opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
    raw_items: list[dict] = []

    if isinstance(g.get("E"), list):
        for it in g["E"]:
            if isinstance(it, dict):
                raw_items.append(it)

    if isinstance(g.get("AE"), list):
        for grp in g["AE"]:
            if isinstance(grp, dict) and isinstance(grp.get("ME"), list):
                for it in grp["ME"]:
                    if isinstance(it, dict):
                        merged = dict(it)
                        if "G" not in merged and "G" in grp:
                            merged["G"] = grp["G"]
                        raw_items.append(merged)

    bets: list[dict] = []
    seen_keys: set[str] = set()

    for it in raw_items:
        coef = it.get("C")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            continue

        t_code = it.get("T")
        g_code = it.get("G")
        p_val = it.get("P")
        uniq = f"{t_code}|{g_code}|{p_val}"
        if uniq in seen_keys:
            continue
        seen_keys.add(uniq)

        label, meta = format_market_label(it, opp1, opp2)
        bets.append({
            "key": uniq,
            "T": t_code,
            "G": g_code,
            "P": p_val,
            "label": label,
            "meta": meta,
            "odd": round(float(coef), 2),
        })

    return bets


def capture_prematch_matches_and_bets(raw_list: list, state: dict) -> dict[str, dict]:
    registry: dict[str, dict] = dict(state.get("prematch_registry") or {})
    resolved: dict[str, dict] = {}

    for gid, entry in registry.items():
        if isinstance(entry, dict):
            resolved[str(gid)] = entry

    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None:
            continue
        gid = str(g["I"])

        if gid in registry and registry[gid].get("locked"):
            resolved[gid] = registry[gid]
            continue

        if is_prematch(g):
            opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
            opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
            record = {
                "game_id": gid,
                "code_tag": extract_match_code_tag(g),
                "time_tag": extract_time_tag(g),
                "opp1": opp1,
                "opp2": opp2,
                "bets": extract_all_prematch_bets(g),
                "captured_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "locked": True,
            }
            registry[gid] = record
            resolved[gid] = record

    state["prematch_registry"] = registry
    return resolved


def evaluate_bet(bet: dict, s1: int, s2: int) -> bool | None:
    meta = bet.get("meta") if isinstance(bet.get("meta"), dict) else {}
    kind = meta.get("kind")
    total_goals = s1 + s2

    if kind == "exact_score":
        return (s1 == int(meta.get("s1", -1))) and (s2 == int(meta.get("s2", -1)))

    if kind == "1x2":
        side = meta.get("side")
        if side == 1:
            return s1 > s2
        if side == 2:
            return s2 > s1
        if side == 0:
            return s1 == s2

    if kind == "handicap":
        side = meta.get("side")
        line = float(meta.get("line", 0.0))
        if side == 1:
            return (s1 + line) > s2
        if side == 2:
            return (s2 + line) > s1

    if kind == "total":
        scope = meta.get("scope", "total")
        line = float(meta.get("line", 0.0))
        is_over = bool(meta.get("over", True))
        val = s1 if scope == "t1" else (s2 if scope == "t2" else total_goals)
        if val == line:
            return None
        return (val > line) if is_over else (val < line)

    if kind == "btts_min":
        min_g = int(meta.get("min_goals", 1))
        both_reached = (s1 >= min_g) and (s2 >= min_g)
        return both_reached if bool(meta.get("yes", True)) else (not both_reached)

    if kind == "even_odd":
        is_even = (total_goals % 2) == 0
        return is_even if bool(meta.get("even", True)) else (not is_even)

    if kind == "win_to_nil":
        side = meta.get("side")
        yes = bool(meta.get("yes", True))
        won = ((s1 > s2) and (s2 == 0)) if side == 1 else ((s2 > s1) and (s1 == 0))
        return won if yes else (not won)

    if kind == "extra_penalties":
        extended = (s1 > 5) or (s2 > 5)
        return extended if bool(meta.get("yes", True)) else (not extended)

    if kind == "series5":
        outcome = meta.get("outcome")
        if outcome == "1":
            return s1 > s2
        if outcome == "2":
            return s2 > s1
        if outcome == "X":
            return s1 == s2

    return None


def parse_match_score_and_status(g: dict) -> tuple[int | None, int | None, bool]:
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}

    s1 = int(fs["S1"]) if "S1" in fs and fs["S1"] is not None else None
    s2 = int(fs["S2"]) if "S2" in fs and fs["S2"] is not None else None

    cps = str(sc.get("CPS") or "").lower()
    sls = str(sc.get("SLS") or "").lower()
    is_finished = any(
        k in f"{cps} {sls}"
        for k in ("final", "finish", "end", "انته", "نهاية", "завершен")
    )
    return s1, s2, is_finished


def extract_from_game_events(ev_json: dict) -> tuple[int | None, int | None, bool]:
    if not isinstance(ev_json, dict):
        return None, None, False
    sc = ev_json.get("scores") if isinstance(ev_json.get("scores"), dict) else {}
    s1 = int(sc["scoreOpp1"]) if sc.get("scoreOpp1") is not None else None
    s2 = int(sc["scoreOpp2"]) if sc.get("scoreOpp2") is not None else None

    full_score = str(sc.get("fullScore") or "")
    m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", full_score)
    if m:
        s1, s2 = int(m.group(1)), int(m.group(2))

    period_name = str(sc.get("currentPeriodName") or "").lower()
    is_finished = bool(sc.get("isFinished")) or any(
        k in period_name for k in ("full time", "full-time", "final", "finished", "ended")
    )
    return s1, s2, is_finished


def extract_match_code_tag(g: dict) -> str:
    num_val = g.get("N")
    if num_val is not None and str(num_val).strip():
        s = re.sub(r"[^\w#]+", "", str(num_val).strip())
        return s if s.startswith("#") else f"#N{s}"
    return f"#{g.get('I')}"


def extract_time_tag(g: dict) -> str:
    for field in ("S", "U"):
        ts_val = g.get(field)
        if isinstance(ts_val, (int, float)) and ts_val > 0:
            return datetime.fromtimestamp(int(ts_val)).strftime("#t_%H_%M")
    return datetime.now().strftime("#t_%H_%M")


def format_match_message(rec: dict) -> str:
    code_tag = rec.get("code_tag") or f"#{rec.get('id')}"
    time_tag = rec.get("time_tag") or datetime.now().strftime("#t_%H_%M")
    opp1 = rec.get("opp1") or "Team1"
    opp2 = rec.get("opp2") or "Team2"
    s1 = int(rec.get("s1") if rec.get("s1") is not None else 0)
    s2 = int(rec.get("s2") if rec.get("s2") is not None else 0)

    score_str = f"{s1}:{s2}"
    status_icon = "✅" if s1 != s2 else "❌"

    raw_bets = rec.get("bets") if isinstance(rec.get("bets"), list) else []
    bet_lines: list[str] = []

    for b in raw_bets:
        won = evaluate_bet(b, s1, s2)
        mark = "✅" if won is True else ("❌" if won is False else "▫️")
        bet_lines.append(f"{mark} {b['label']} {float(b['odd']):.2f}")

    bets_text = "\n".join(bet_lines) if bet_lines else "لا توجد رهانات مسجلة قبل البداية"

    return (
        f"🏁 {code_tag} {time_tag}\n"
        f"{status_icon} {opp1} ({score_str}) {opp2}\n"
        f"{bets_text}"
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


def sync_once(cookie: str, state: dict) -> None:
    headers = dict(DEFAULT_HEADERS)
    if cookie:
        headers["Cookie"] = cookie

    data = http_get_json(f"{BASE_URL}{FEED_PATH}", headers=headers)
    if not data:
        return

    raw_list = data.get("Value") if isinstance(data.get("Value"), list) else []
    pre_registry = capture_prematch_matches_and_bets(raw_list, state)

    posted_ids = set(state.get("posted_ids") or [])
    last_seen = dict(state.get("last_seen") or {})
    missing = dict(state.get("missing") or {})

    active_ids: set[str] = set()
    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None or is_prematch(g):
            continue
        gid = str(g["I"])
        active_ids.add(gid)
        missing[gid] = 0

        opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
        opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
        s1, s2, finished = parse_match_score_and_status(g)

        ev_json = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=gid)}", headers=headers)
        ev_s1, ev_s2, ev_finished = extract_from_game_events(ev_json or {})
        if ev_s1 is not None and ev_s2 is not None:
            s1, s2 = ev_s1, ev_s2
        if ev_finished:
            finished = True

        prev = last_seen.get(gid, {})
        pre_info = pre_registry.get(gid, {})

        rec = {
            "id": gid,
            "code_tag": pre_info.get("code_tag") or prev.get("code_tag") or extract_match_code_tag(g),
            "time_tag": pre_info.get("time_tag") or prev.get("time_tag") or extract_time_tag(g),
            "opp1": pre_info.get("opp1") or opp1,
            "opp2": pre_info.get("opp2") or opp2,
            "s1": s1 if s1 is not None else prev.get("s1"),
            "s2": s2 if s2 is not None else prev.get("s2"),
            "bets": pre_info.get("bets") or prev.get("bets") or [],
            "finished": finished or bool(prev.get("finished")),
        }
        last_seen[gid] = rec

        if rec["finished"] and gid not in posted_ids and rec.get("s1") is not None and rec.get("s2") is not None:
            posted_ids.add(gid)
            tg_send_message(format_match_message(rec))
        time.sleep(0.2)

    for gid, prev in list(last_seen.items()):
        if gid in active_ids or gid in posted_ids:
            continue
        missing[gid] = int(missing.get(gid) or 0) + 1
        if missing[gid] >= MISSING_CYCLES_TO_FINISH and prev.get("s1") is not None and prev.get("s2") is not None:
            posted_ids.add(gid)
            tg_send_message(format_match_message(prev))
            last_seen.pop(gid, None)

    state["posted_ids"] = list(posted_ids)[-500:]
    state["last_seen"] = {k: v for k, v in last_seen.items() if k not in posted_ids}
    state["missing"] = {k: v for k, v in missing.items() if k not in posted_ids}
    save_json(STATE_FILE, state)


def main() -> None:
    cookie = load_cookie()
    state = load_json(STATE_FILE, {})
    while True:
        try:
            sync_once(cookie, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
