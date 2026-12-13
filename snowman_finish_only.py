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
    f"?sports=85&champs={CHAMP_ID}&count=50&lng=en_GB&gr=518&mode=4&country=8&partner=288&getEmpty=true"
)
EVENTS_PATH_TMPL = (
    "/service-api/main-live-feed/v3/gameEvents"
    "?cfView=3&countEvents=250&country=8&fcountry=8&gameId={game_id}&gr=518&lng=en_GB&ref=288"
)

STATE_FILE = "fifa18_penalty_state.json"
COOKIE_FILE = "coinplay_cookie.txt"

POLL_INTERVAL_SECONDS = 5
MAX_REGISTRY_ENTRIES = 400
TG_MAX_MESSAGE_LEN = 4096

TG_BOT_TOKEN = os.environ.get(
    "TG_BOT_TOKEN",
    "9049376413:AAFJiuMw8iZd0VHemz7-N7o88Kz4YPnsB3c",
).strip()
CHANNEL_ID = os.environ.get(
    "TG_CHANNEL_ID",
    "-1005841616300",
).strip()

EMBEDDED_COOKIE = (
    "typeBetNames=full; coefview=0; "
    "_ga=GA1.1.900544651.1795307418; _ym_uid=1795307421848430833; "
    "_ym_d=1795307421; _gcl_au=1.1.1761369671.1795307421; "
    "__user_id=uid-3588082060.5633251995; uplifto_vid=bc4e979f-5c2c-4154-848f-c8bc6d0cde04; "
    "_cs_c=0; _fbp=fb.1.1795307428998.526040968895882046.AQYAAQMC; "
    "che_g=9d93f746-63b5-e11c-dafd-173635432a3f; "
    "sh.session.id=c374ca03-1c79-4971-94e8-2583df8e67f9; "
    "cur=USDT; afterRegistration=10; "
    "fatman_uuid=f1f6e6b2-fa52-4067-8cb9-7ca642994ccb; "
    "right_side=right; uhash=ba2da71fcc9dc87ec4898eab0c703e44; "
    "firstAuthRedirect=1; application_locale=ar; fast_coupon=true; "
    "platform_type=desktop; v3fr=1; _ym_isad=2; mdd=0; "
    "visit=1-d6693b99b755813abe8654508717adce; "
    "SESSION=0e18b7d011f6921be0a2a4bb40b3d944; "
    "completed_user_settings=true; tzo=0; leftMenuClosedGroupsId=%5B%5D; "
    "hdt=7k6aAdWGtGphyc2v37urhv%2B%2F0oOA9uZQwi0s3UIunGj0zVSh48fPSF0fIZ%2FrKJZ%2BP4%2FQ6%2BV9%2BQQZzA0Oi5pe%2B0BPi5rpbeRP0u12Z6l0otASA4e3DaloG2hMvYO8DGjBjVYU4ukUyKNvK2ccgnR3S9m613I%2FGX2vQeR2dSNh4Y45hMDnYfS9Y%2F6nwFRnaaTr1Ndm56q0E8SP1BsUNUq6L7UURdt2U8QU4kSYLxWLKW6mpTVs19BvShWXd6tzHB50iwAomwIyJdggb0YtBfhxcnSGK6L1%2Bq85bRXgNsE%2Bevb%2F8arrTmlHpJ8lL1c78nKjpgFrywTgOraBs%2FjabL8LTrfNraA%3D; "
    "new_view_score=false; PAY_SESSION=2352b13eeb2a304650f80e674aa59ee6; "
    "lng=en; flaglng=en; _glhf=1797146937"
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
                    time.sleep(0.5)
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
                    time.sleep(0.5)
                    continue
                return None

    body = json.dumps(payload).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json", "Connection": "close"}, method="POST")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except (HTTPError, URLError, json.JSONDecodeError, Exception):
        return None


def _split_telegram_message(text: str, limit: int = TG_MAX_MESSAGE_LEN) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    cur_lines: list[str] = []
    cur_len = 0
    for line in text.splitlines(keepends=True):
        if len(line) > limit:
            if cur_lines:
                chunks.append("".join(cur_lines).rstrip())
                cur_lines = []
                cur_len = 0
            for start in range(0, len(line), limit):
                chunks.append(line[start : start + limit])
            continue
        if cur_len + len(line) > limit and cur_lines:
            chunks.append("".join(cur_lines).rstrip())
            cur_lines = [line]
            cur_len = len(line)
        else:
            cur_lines.append(line)
            cur_len += len(line)
    if cur_lines:
        chunks.append("".join(cur_lines).rstrip())
    return [c for c in chunks if c]


def tg_send_message(text: str) -> None:
    if not TG_BOT_TOKEN or not CHANNEL_ID:
        return
    for part in _split_telegram_message(text):
        res = http_post_json(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            {
                "chat_id": str(CHANNEL_ID),
                "text": part,
                "disable_web_page_preview": True,
            },
        )
        if res and res.get("ok"):
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Sent to Telegram")
        else:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Telegram send failed: {res}")


def _to_int_safe(val) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    s = str(val).strip()
    if s.isdigit():
        return int(s)
    return None


def _slugify(txt: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (txt or "").strip().lower()).strip("-")
    return s or "match"


def get_events_game_id(g: dict) -> str:
    for k in ("CI", "constId", "MG", "mainGameId", "I"):
        if g.get(k) is not None and str(g.get(k)).strip():
            return str(g.get(k)).strip()
    return str(g.get("I"))


def build_game_referer(g: dict, ev_id: str) -> str:
    opp1 = str(g.get("O1E") or g.get("O1") or "").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "").strip()
    slug = _slugify(f"{opp1}-{opp2}") if (opp1 or opp2) else ""
    if slug:
        return f"https://coinplay.com/live/fifa/{CHAMP_ID}-fifa18-penalty/{ev_id}-{slug}"
    return f"https://coinplay.com/live/fifa/{CHAMP_ID}-fifa18-penalty/"


def fetch_game_events(ev_id: str, base_headers: dict, referer: str | None = None) -> dict | None:
    hdrs = dict(base_headers)
    if referer:
        hdrs["Referer"] = referer
    return http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=ev_id)}", headers=hdrs)


def is_prematch_feed(g: dict) -> bool:
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    ps = sc.get("PS") if isinstance(sc.get("PS"), list) else []
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}
    info_txt = str(sc.get("I") or "")
    sls_txt = str(sc.get("SLS") or "")
    has_score = (_to_int_safe(fs.get("S1")) is not None and _to_int_safe(fs.get("S2")) is not None) or len(ps) > 0

    if not has_score and ("قبل" in info_txt or "يبدأ بعد" in sls_txt or "pre-match" in info_txt.lower()):
        return True
    return not has_score and int(sc.get("CP") or 0) == 0


def is_prematch_events(ev_json: dict | None) -> bool:
    if not isinstance(ev_json, dict):
        return False
    if ev_json.get("isFinished") is True:
        return False
    if ev_json.get("nonStarted") is True:
        return True
    sc = ev_json.get("scores") if isinstance(ev_json.get("scores"), dict) else {}
    info = str(sc.get("info") or "").lower()
    sls = str(sc.get("statusLineStr") or "").lower()
    return "pre-match" in info or "starting in" in sls or "قبل" in info or "يبدأ بعد" in sls


def parse_exact_score_from_item(item: dict) -> tuple[int, int] | None:
    ev_params = item.get("eventParams")
    if isinstance(ev_params, dict) and isinstance(ev_params.get("params"), list):
        p_list = ev_params["params"]
        if len(p_list) == 2:
            s1_txt = str(p_list[0]).strip().strip("()")
            s2_txt = str(p_list[1]).strip().strip("()")
            if s1_txt.isdigit() and s2_txt.isdigit():
                return int(s1_txt), int(s2_txt)

    p_val = item.get("P") if "P" in item else item.get("parameter")
    if p_val is not None:
        m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", str(p_val).strip())
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


def normalize_market_item(raw: dict, group_id=None) -> dict:
    t_code = raw.get("T") if "T" in raw else raw.get("type")
    g_code = raw.get("G") if "G" in raw else (raw.get("groupId") if "groupId" in raw else group_id)
    p_val = raw.get("P") if "P" in raw else raw.get("parameter")
    coef = raw.get("C") if "C" in raw else raw.get("cf")
    blocked = bool(raw.get("blocked") or raw.get("B"))
    return {
        "T": t_code,
        "G": g_code,
        "P": p_val,
        "C": coef,
        "blocked": blocked,
        "eventParams": raw.get("eventParams"),
    }


def classify_market_item(item: dict) -> tuple[str, dict]:
    t_code = item.get("T")
    g_code = item.get("G")
    p_val = item.get("P")

    exact = parse_exact_score_from_item(item)
    if exact or t_code == 731 or g_code == 136:
        if exact:
            return "exact_score", {"score": f"{exact[0]}-{exact[1]}"}

    if t_code == 1:
        return "1x2", {"side": "1"}
    if t_code == 2:
        return "1x2", {"side": "X"}
    if t_code == 3:
        return "1x2", {"side": "2"}

    if g_code == 1094 or t_code in (2210, 2211, 2212):
        if t_code == 2210:
            return "series5", {"outcome": "1"}
        if t_code == 2211:
            return "series5", {"outcome": "X"}
        if t_code == 2212:
            return "series5", {"outcome": "2"}

    if t_code in (7, 8) and p_val is not None:
        try:
            line_num = float(p_val)
            side = "1" if t_code == 7 else "2"
            return "handicap", {"side": side, "line": line_num}
        except (ValueError, TypeError):
            pass

    if t_code in (9, 10, 15, 16, 17, 18, 11273, 11274) and p_val is not None:
        try:
            line_num = float(p_val)
            if t_code in (9, 10):
                return "total", {"over": t_code == 9, "line": line_num}
            if t_code in (15, 16, 11273):
                return "ind_total_1", {"over": t_code in (15, 11273), "line": line_num}
            return "ind_total_2", {"over": t_code in (17, 11274), "line": line_num}
        except (ValueError, TypeError):
            pass

    if t_code in (11, 12) and p_val is not None:
        try:
            min_goals = int(round(float(p_val)))
            return "btts", {"min_goals": min_goals, "yes": t_code == 11}
        except (ValueError, TypeError):
            pass

    if t_code in (13, 14, 182, 183):
        return "even_odd", {"even": t_code in (14, 183)}

    if t_code in (25, 26, 2511, 2512):
        return "extra", {"yes": t_code in (25, 2511)}

    return "other", {}


def collect_raw_market_items(g: dict, ev_json: dict | None = None) -> list[dict]:
    items: list[dict] = []

    if isinstance(g.get("E"), list):
        for it in g["E"]:
            if isinstance(it, dict):
                items.append(normalize_market_item(it))

    if isinstance(g.get("AE"), list):
        for grp in g["AE"]:
            if isinstance(grp, dict) and isinstance(grp.get("ME"), list):
                for it in grp["ME"]:
                    if isinstance(it, dict):
                        items.append(normalize_market_item(it, group_id=grp.get("G")))

    if isinstance(ev_json, dict) and isinstance(ev_json.get("eventGroups"), list):
        for grp in ev_json["eventGroups"]:
            if not isinstance(grp, dict):
                continue
            gid = grp.get("groupId")
            ev_lists = grp.get("events")
            if isinstance(ev_lists, list):
                for sub_list in ev_lists:
                    if isinstance(sub_list, list):
                        for it in sub_list:
                            if isinstance(it, dict):
                                items.append(normalize_market_item(it, group_id=gid))

    return items


def _fmt_odd(val) -> str:
    if isinstance(val, (int, float)) and float(val) > 1.0:
        return f"{float(val):.2f}"
    return "-"


def extract_snapshot_from_game(g: dict, ev_json: dict | None = None) -> dict:
    opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
    raw_items = collect_raw_market_items(g, ev_json=ev_json)

    snap = {
        "opp1": opp1,
        "opp2": opp2,
        "1x2": {"1": "-", "2": "-"},
        "series5": {"1": "-", "X": "-", "2": "-"},
        "total": {},
        "btts": {},
        "t1_over": {},
        "t2_over": {},
        "extra": {"yes": "-", "no": "-"},
        "handicap": {},
        "correct_scores": [],
        "even_odd": {"yes": "-", "no": "-"},
    }

    seen_cs: set[str] = set()

    for it in raw_items:
        if it.get("blocked"):
            continue
        coef = it.get("C")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            continue
        odd_str = f"{float(coef):.2f}"
        kind, info = classify_market_item(it)

        if kind == "1x2":
            side = info.get("side")
            if side in ("1", "2"):
                snap["1x2"][side] = odd_str
        elif kind == "series5":
            out = info.get("outcome")
            if out in ("1", "X", "2"):
                snap["series5"][out] = odd_str
        elif kind == "total":
            line = float(info["line"])
            is_over = bool(info["over"])
            snap["total"].setdefault(line, {"over": "-", "under": "-"})
            if is_over:
                snap["total"][line]["over"] = odd_str
            else:
                snap["total"][line]["under"] = odd_str
        elif kind == "btts":
            mg = int(info["min_goals"])
            is_yes = bool(info["yes"])
            snap["btts"].setdefault(mg, {"yes": "-", "no": "-"})
            if is_yes:
                snap["btts"][mg]["yes"] = odd_str
            else:
                snap["btts"][mg]["no"] = odd_str
        elif kind == "ind_total_1" and bool(info.get("over")):
            snap["t1_over"][float(info["line"])] = odd_str
        elif kind == "ind_total_2" and bool(info.get("over")):
            snap["t2_over"][float(info["line"])] = odd_str
        elif kind == "extra":
            if bool(info.get("yes")):
                snap["extra"]["yes"] = odd_str
            else:
                snap["extra"]["no"] = odd_str
        elif kind == "handicap":
            side = str(info.get("side"))
            line = float(info.get("line"))
            snap["handicap"][(side, line)] = odd_str
        elif kind == "exact_score":
            sc_txt = str(info.get("score"))
            if sc_txt not in seen_cs:
                seen_cs.add(sc_txt)
                snap["correct_scores"].append((float(coef), sc_txt, odd_str))
        elif kind == "even_odd":
            if bool(info.get("even")):
                snap["even_odd"]["yes"] = odd_str
            else:
                snap["even_odd"]["no"] = odd_str

    snap["correct_scores"].sort(key=lambda x: x[0])
    return snap


def format_minimal_message(snap: dict) -> str:
    opp1 = snap.get("opp1") or "Team1"
    opp2 = snap.get("opp2") or "Team2"

    o1x2 = snap.get("1x2") or {}
    s5 = snap.get("series5") or {}
    tot = snap.get("total") or {}
    btts = snap.get("btts") or {}
    t1_ov = snap.get("t1_over") or {}
    t2_ov = snap.get("t2_over") or {}
    ext = snap.get("extra") or {}
    hcp = snap.get("handicap") or {}
    cs_list = snap.get("correct_scores") or []
    eo = snap.get("even_odd") or {}

    def t_line(line: float) -> str:
        pair = tot.get(line) or {}
        return f"Total Over {line:g}: {pair.get('over', '-')} / Under {line:g}: {pair.get('under', '-')}"

    def b_line(mg: int) -> str:
        pair = btts.get(mg) or {}
        return f"Each Team {mg}+ Yes: {pair.get('yes', '-')} / No: {pair.get('no', '-')}"

    top3_cs = cs_list[:3]
    cs_formatted = "، ".join(f"{sc}: {odd}" for _, sc, odd in top3_cs) if top3_cs else "-"

    lines = [
        "الفريقين:",
        f"فريق 1: {opp1} - فريق 2: {opp2}",
        "",
        "1x2:",
        f"فريق 1: {o1x2.get('1', '-')} - فريق 2: {o1x2.get('2', '-')}",
        "",
        "After 5 Penalties:",
        f"فريق 1: {s5.get('1', '-')} - X: {s5.get('X', '-')} - فريق 2: {s5.get('2', '-')}",
        "",
        "Total:",
        t_line(3.5),
        t_line(4.5),
        t_line(5.5),
        t_line(6.5),
        "",
        "كل فريق يسجل:",
        b_line(1),
        b_line(2),
        b_line(3),
        b_line(4),
        "",
        "مجموع خاص فريق 1:",
        f"Over 1.5: {t1_ov.get(1.5, '-')} / Over 2.5: {t1_ov.get(2.5, '-')} / Over 3.5: {t1_ov.get(3.5, '-')}",
        "",
        "مجموع خاص فريق 2:",
        f"Over 1.5: {t2_ov.get(1.5, '-')} / Over 2.5: {t2_ov.get(2.5, '-')} / Over 3.5: {t2_ov.get(3.5, '-')}",
        "",
        "Extra:",
        f"Extra Yes: {ext.get('yes', '-')} / No: {ext.get('no', '-')}",
        "",
        "Handicap:",
        f"فريق 1 +1.5: {hcp.get(('1', 1.5), '-')} / -1.5: {hcp.get(('1', -1.5), '-')}",
        f"فريق 2 +1.5: {hcp.get(('2', 1.5), '-')} / -1.5: {hcp.get(('2', -1.5), '-')}",
        "",
        "Correct Score الأرخص 3 برك:",
        cs_formatted,
        "",
        "Even/Odd:",
        f"Even Yes: {eo.get('yes', '-')} / No: {eo.get('no', '-')}",
    ]
    return "\n".join(lines)


def _prune_registry(registry: dict) -> None:
    if len(registry) > MAX_REGISTRY_ENTRIES:
        ordered = sorted(
            registry.keys(),
            key=lambda k: int((registry.get(k) or {}).get("seen_ts") or 0),
        )
        for k in ordered[: len(registry) - MAX_REGISTRY_ENTRIES]:
            registry.pop(k, None)


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data) -> None:
    tmp_path = f"{path}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass


def sync_once(cookie: str, state: dict) -> None:
    headers = dict(DEFAULT_HEADERS)
    if cookie:
        headers["Cookie"] = cookie

    data = http_get_json(f"{BASE_URL}{FEED_PATH}", headers=headers)
    if not data:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Feed empty or blocked")
        return

    raw_list = data.get("Value") if isinstance(data.get("Value"), list) else []
    registry: dict[str, dict] = dict(state.get("prematch_registry") or {})
    posted_ids: set[str] = set(state.get("posted_ids") or [])

    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None:
            continue
        gid = str(g["I"])
        existing = registry.get(gid) if isinstance(registry.get(gid), dict) else {}

        if existing.get("locked"):
            if gid not in posted_ids and existing.get("snap"):
                tg_send_message(format_minimal_message(existing["snap"]))
                posted_ids.add(gid)
            continue

        ev_id = get_events_game_id(g)
        ref = build_game_referer(g, ev_id)
        pre_feed = is_prematch_feed(g)

        snap = existing.get("snap") or {}
        if pre_feed:
            ev_json = fetch_game_events(ev_id, headers, referer=ref)
            is_fin = isinstance(ev_json, dict) and ev_json.get("isFinished") is True
            pre_ev = is_prematch_events(ev_json)
            if not is_fin and pre_ev:
                snap = extract_snapshot_from_game(g, ev_json=ev_json)
            pre_now = pre_ev and (not is_fin)
            time.sleep(0.1)
        else:
            if not snap:
                snap = extract_snapshot_from_game(g, ev_json=None)
            pre_now = False

        is_locked = not pre_now
        registry[gid] = {
            "seen_ts": existing.get("seen_ts") or int(time.time()),
            "snap": snap,
            "locked": is_locked,
        }

        if is_locked and gid not in posted_ids and snap:
            tg_send_message(format_minimal_message(snap))
            posted_ids.add(gid)

    _prune_registry(registry)
    state["prematch_registry"] = registry
    state["posted_ids"] = list(posted_ids)[-500:]
    save_json(STATE_FILE, state)

    print(
        f"[{datetime.now().strftime('%H:%M:%S')}] Feed: {len(raw_list)} | "
        f"Tracked: {len(registry)} | Posted: {len(posted_ids)}"
    )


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
