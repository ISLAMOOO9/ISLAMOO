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
MISSING_CYCLES_TO_FINISH = 2

TG_BOT_TOKEN = os.environ.get(
    "TG_BOT_TOKEN",
    "9049376413:AAFJiuMw8iZd0VHemz7-N7o88Kz4YPnsB3c",
).strip()
CHANNEL_ID = os.environ.get(
    "TG_CHANNEL_ID",
    "-1005841616300",
).strip()

GEMINI_API_KEY = os.environ.get(
    "GEMINI_API_KEY",
    "AQ.Ab8RN6KvhEe_wCK9dUO_vxc_GpUX6q_ITEuYWS0WY1l8jiApeg",
).strip()
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()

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

CASE_DEFS = [
    ("first_cheap_win", "First الرخيص ربح", "First الرخيص"),
    ("ind_o1_exp_win", "Individual Over 1 الغالي ربح", "Individual Over 1 الغالي"),
    ("cs_zone_win", "Correct Score في المنطقة 8.42 - 10.20 ربح", "Correct المنطقة"),
    ("cs_exp_win", "Correct Score الغالي 21.00+ ربح", "Correct الغالي"),
    ("both4_no_win", "Both 4+ No ربح", "Both 4+ No"),
    ("extra_no_win", "Extra No ربح", "Extra No"),
    ("hcap_m15_win", "Handicap -1.5 ربح (الفائز ربح بفارق 2+)", "-1.5"),
    ("even_yes_win", "Total Even ربح", "Even"),
    ("both2_yes_win", "Both 2+ Yes ربح", "Both 2+"),
    ("fav_1x2_win", "1x2 المفضل (الأرخص) ربح", "1x2 المفضل"),
    ("fav_after5_win", "After 5 Penalties المفضل ربح", "After 5 المفضل"),
    ("both_teams_score_win", "Both Teams To Score 1+ ربح", "BTTS 1+"),
]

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


def tg_send_message(text: str) -> None:
    if not TG_BOT_TOKEN or not CHANNEL_ID:
        return
    res = http_post_json(
        f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
        {
            "chat_id": str(CHANNEL_ID),
            "text": text,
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


def build_dynamic_market_label(item: dict, opp1: str, opp2: str) -> tuple[str, dict]:
    t_code = item.get("T")
    g_code = item.get("G")
    p_val = item.get("P")

    exact = parse_exact_score_from_item(item)
    if exact or t_code == 731 or g_code == 136:
        if exact:
            return f"Correct Score {exact[0]}-{exact[1]}", {
                "kind": "exact_score",
                "s1": exact[0],
                "s2": exact[1],
            }

    if t_code == 1:
        return opp1, {"kind": "1x2", "side": 1}
    if t_code == 2:
        return "X", {"kind": "1x2", "side": 0}
    if t_code == 3:
        return opp2, {"kind": "1x2", "side": 2}

    if g_code == 1094 or t_code in (2210, 2211, 2212):
        if t_code == 2210:
            return f"After 5 Penalties - {opp1}", {"kind": "series5", "outcome": "1"}
        if t_code == 2211:
            return "After 5 Penalties - X", {"kind": "series5", "outcome": "X"}
        if t_code == 2212:
            return f"After 5 Penalties - {opp2}", {"kind": "series5", "outcome": "2"}

    if t_code in (7, 8) and p_val is not None:
        try:
            line_num = float(p_val)
            side = 1 if t_code == 7 else 2
            team_name = opp1 if side == 1 else opp2
            sign_str = f"+{line_num:g}" if line_num > 0 else f"{line_num:g}"
            return f"Handicap {team_name} ({sign_str})", {
                "kind": "handicap",
                "side": side,
                "line": line_num,
            }
        except (ValueError, TypeError):
            pass

    if t_code in (9, 10, 15, 16, 17, 18, 11273, 11274) and p_val is not None:
        try:
            line_num = float(p_val)
            if t_code in (9, 10):
                scope, prefix, is_over = "total", "Total", (t_code == 9)
            elif t_code in (15, 16, 11273):
                scope, prefix, is_over = "t1", "Individual Total 1", (t_code in (15, 11273))
            else:
                scope, prefix, is_over = "t2", "Individual Total 2", (t_code in (17, 11274))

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
            min_goals = int(round(float(p_val)))
            ans = "Yes" if t_code == 11 else "No"
            return f"Each Team To Score {min_goals} Or More - {ans}", {
                "kind": "btts_min",
                "min_goals": min_goals,
                "yes": t_code == 11,
            }
        except (ValueError, TypeError):
            pass

    if t_code in (13, 14, 182, 183):
        is_even = t_code in (14, 183)
        return ("Total Even - Yes" if is_even else "Total Even - No"), {
            "kind": "even_odd",
            "even": is_even,
        }

    if g_code == 2866 or t_code in (200, 205):
        is_yes = t_code == 200
        return f"{opp1} To Win To Nil - {'Yes' if is_yes else 'No'}", {
            "kind": "win_to_nil",
            "side": 1,
            "yes": is_yes,
        }
    if g_code == 2867 or t_code in (195, 210):
        is_yes = t_code == 195
        return f"{opp2} To Win To Nil - {'Yes' if is_yes else 'No'}", {
            "kind": "win_to_nil",
            "side": 2,
            "yes": is_yes,
        }

    if t_code in (25, 26, 2511, 2512):
        is_yes = t_code in (25, 2511)
        return f"Extra Penalties - {'Yes' if is_yes else 'No'}", {
            "kind": "extra_penalties",
            "yes": is_yes,
        }

    if g_code == 50 and t_code in (4118, 4119) and p_val is not None:
        try:
            line_num = float(p_val)
            is_over = t_code == 4118
            return f"Total Unconverted Penalties {'Over' if is_over else 'Under'} {line_num:g}", {
                "kind": "unconverted_total",
                "over": is_over,
                "line": line_num,
            }
        except (ValueError, TypeError):
            pass

    if g_code == 11146 and t_code in (15627, 15628):
        team_name = opp1 if t_code == 15627 else opp2
        return f"First Unconverted Penalty - {team_name}", {
            "kind": "first_unconverted",
            "side": 1 if t_code == 15627 else 2,
        }

    if g_code == 776 and t_code in (1422, 1423, 1424, 1425) and p_val is not None:
        shot_num = str(p_val).strip()
        if t_code in (1422, 1423):
            is_yes = t_code == 1422
            return f"{opp1} To Score Its {shot_num} Penalty - {'Yes' if is_yes else 'No'}", {
                "kind": "penalty_shot",
                "side": 1,
                "shot": shot_num,
                "yes": is_yes,
            }
        is_yes = t_code == 1424
        return f"{opp2} To Score Its {shot_num} Penalty - {'Yes' if is_yes else 'No'}", {
            "kind": "penalty_shot",
            "side": 2,
            "shot": shot_num,
            "yes": is_yes,
        }

    p_part = f" ({p_val})" if p_val not in (None, "") else ""
    return f"Option T={t_code} G={g_code}{p_part}", {
        "kind": "dynamic",
        "T": t_code,
        "G": g_code,
        "P": p_val,
    }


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


def extract_bets_from_game(g: dict, ev_json: dict | None = None) -> list[dict]:
    opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
    raw_items = collect_raw_market_items(g, ev_json=ev_json)

    bets: list[dict] = []
    seen_keys: set[str] = set()
    seen_labels: set[str] = set()

    for it in raw_items:
        if it.get("blocked"):
            continue
        coef = it.get("C")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            continue

        t_code = it.get("T")
        g_code = it.get("G")
        p_val = it.get("P")
        exact = parse_exact_score_from_item(it)
        p_tag = f"{exact[0]}-{exact[1]}" if exact else str(p_val)
        uniq = f"{t_code}|{g_code}|{p_tag}"
        if uniq in seen_keys:
            continue
        seen_keys.add(uniq)

        label, meta = build_dynamic_market_label(it, opp1, opp2)
        if label in seen_labels:
            continue
        seen_labels.add(label)

        bets.append({
            "key": uniq,
            "label": label,
            "meta": meta,
            "odd": round(float(coef), 2),
        })

    return bets


def _extract_after5_from_ps(ps_val: Any) -> tuple[int | None, int | None]:
    """يستخرج نتيجة بعد 5 ركلات من PS الخاص بـ CoinPlay."""
    if not isinstance(ps_val, list) or not ps_val:
        return None, None
    # غالباً العنصر الخامس (index 4) يمثل نهاية أول 5 ركلات؛ إن لم يوجد نأخذ آخر عنصر متوفر
    target = ps_val[4] if len(ps_val) >= 5 else ps_val[-1]
    if isinstance(target, dict):
        p1 = _to_int_safe(target.get("S1"))
        p2 = _to_int_safe(target.get("S2"))
        if p1 is not None and p2 is not None:
            return p1, p2
    elif isinstance(target, str):
        m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", target.strip())
        if m:
            return int(m.group(1)), int(m.group(2))
    return None, None


def _find_cheapest_first_team(reg_entry: dict) -> str | None:
    opp1 = str(reg_entry.get("opp1") or "Team1")
    opp2 = str(reg_entry.get("opp2") or "Team2")
    bets = reg_entry.get("bets") if isinstance(reg_entry.get("bets"), list) else []
    cands = []
    for b in bets:
        meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
        lbl = str(b.get("label") or "")
        odd = b.get("odd")
        if not isinstance(odd, (int, float)) or float(odd) <= 1.0:
            continue
        if meta.get("kind") == "first_unconverted" or "First Unconverted" in lbl:
            side = meta.get("side")
            team = opp1 if side == 1 else (opp2 if side == 2 else None)
            if not team:
                if opp1.lower() in lbl.lower():
                    team = opp1
                elif opp2.lower() in lbl.lower():
                    team = opp2
            if team:
                cands.append((float(odd), team))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0])
    return cands[0][1]


def _find_cheapest_1x2_team(reg_entry: dict) -> str | None:
    opp1 = str(reg_entry.get("opp1") or "Team1")
    opp2 = str(reg_entry.get("opp2") or "Team2")
    bets = reg_entry.get("bets") if isinstance(reg_entry.get("bets"), list) else []
    cands = []
    for b in bets:
        meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
        odd = b.get("odd")
        if not isinstance(odd, (int, float)) or float(odd) <= 1.0:
            continue
        if meta.get("kind") == "1x2" and meta.get("side") in (1, 2):
            cands.append((float(odd), opp1 if meta.get("side") == 1 else opp2))
    if not cands:
        return None
    cands.sort(key=lambda x: x[0])
    return cands[0][1]


def _ensure_engine_state(state: dict) -> dict:
    eng = state.get("engine")
    if not isinstance(eng, dict):
        eng = {}
    cases = eng.get("cases")
    if not isinstance(cases, dict):
        cases = {}
    for key, title, short_lbl in CASE_DEFS:
        cur = cases.get(key)
        if not isinstance(cur, dict):
            cur = {}
        cases[key] = {
            "key": key,
            "title": title,
            "short": short_lbl,
            "wins": int(cur.get("wins", 0)),
            "losses": int(cur.get("losses", 0)),
            "total": int(cur.get("total", 0)),
            "win_pct": float(cur.get("win_pct", 0.0)),
            "streak": int(cur.get("streak", 0)),
            "max_win_streak": int(cur.get("max_win_streak", 0)),
            "max_loss_streak": int(cur.get("max_loss_streak", 0)),
            "last_10": list(cur.get("last_10") or [])[-10:],
        }
    eng["cases"] = cases
    eng["flip_count"] = int(eng.get("flip_count", 0))
    eng["all_matches"] = list(eng.get("all_matches") or [])
    eng["matches_history"] = list(eng.get("matches_history") or eng["all_matches"])[-10:]
    eng["last_10_totals"] = list(eng.get("last_10_totals") or [])[-10:]
    state["engine"] = eng
    return eng


def _apply_case_outcome(case_obj: dict, won: bool) -> None:
    case_obj["total"] = int(case_obj.get("total", 0)) + 1
    if won:
        case_obj["wins"] = int(case_obj.get("wins", 0)) + 1
        prev_s = int(case_obj.get("streak", 0))
        new_s = (prev_s + 1) if prev_s > 0 else 1
        case_obj["streak"] = new_s
        if new_s > int(case_obj.get("max_win_streak", 0)):
            case_obj["max_win_streak"] = new_s
        last_10 = list(case_obj.get("last_10") or [])
        last_10.append("✅")
        case_obj["last_10"] = last_10[-10:]
    else:
        case_obj["losses"] = int(case_obj.get("losses", 0)) + 1
        prev_s = int(case_obj.get("streak", 0))
        new_s = (prev_s - 1) if prev_s < 0 else -1
        case_obj["streak"] = new_s
        abs_loss = abs(new_s)
        if abs_loss > int(case_obj.get("max_loss_streak", 0)):
            case_obj["max_loss_streak"] = abs_loss
        last_10 = list(case_obj.get("last_10") or [])
        last_10.append("❌")
        case_obj["last_10"] = last_10[-10:]

    tot = int(case_obj["total"])
    wins = int(case_obj["wins"])
    case_obj["win_pct"] = round((wins / tot * 100.0) if tot > 0 else 0.0, 1)


def _format_streak_str(s: int) -> str:
    return f"+{s}" if s > 0 else str(s)


def _format_case_full_line(c: dict) -> str:
    wins = int(c.get("wins", 0))
    losses = int(c.get("losses", 0))
    tot = int(c.get("total", 0))
    pct = float(c.get("win_pct", 0.0))
    pct_str = f"{pct:.0f}%" if abs(pct - round(pct)) < 0.05 else f"{pct:.1f}%"
    st = _format_streak_str(int(c.get("streak", 0)))
    mw = _format_streak_str(int(c.get("max_win_streak", 0)))
    ml = f"-{int(c.get('max_loss_streak', 0))}" if int(c.get("max_loss_streak", 0)) > 0 else "0"
    l10 = "".join(c.get("last_10") or [])
    return (
        f"{c.get('short')}: {wins} / {losses} / {tot} = {pct_str} "
        f"| ستريك حالي {st} | max win {mw} | max loss {ml} | آخر 10: {l10}"
    )


def _format_case_short_line(c: dict) -> str:
    wins = int(c.get("wins", 0))
    tot = int(c.get("total", 0))
    pct = float(c.get("win_pct", 0.0))
    pct_str = f"{pct:.0f}%" if abs(pct - round(pct)) < 0.05 else f"{pct:.1f}%"
    st = _format_streak_str(int(c.get("streak", 0)))
    l10 = "".join(c.get("last_10") or [])
    return f"{c.get('short')}: {wins}/{tot} = {pct_str} | ستريك {st} | {l10}"


def _parse_time_sort_key(item: dict, idx: int) -> tuple[int, float, int]:
    """يرتب بالـ timestamp فقط لتجنب تكسر الترتيب عند عبور منتصف الليل."""
    ts = item.get("timestamp")
    if isinstance(ts, (int, float)) and ts > 0:
        return (0, float(ts), idx)
    return (1, float(idx), idx)


def predict_winner_before_match(reg_entry: dict, state: dict) -> dict:
    """التوقع قبل الماتش: توقع واحد فقط = مين راح يفوز في الماتش (Team1 ولا Team2)."""
    eng = _ensure_engine_state(state)
    cases = eng["cases"]
    opp1 = str(reg_entry.get("opp1") or "Team1")
    opp2 = str(reg_entry.get("opp2") or "Team2")
    gid = str(reg_entry.get("game_id") or "")

    cheap_first_team = _find_cheapest_first_team(reg_entry)
    cheap_1x2_team = _find_cheapest_1x2_team(reg_entry)
    cheap_team = cheap_first_team or cheap_1x2_team or opp1
    other_team = opp2 if cheap_team == opp1 else opp1

    scores: dict[str, float] = {opp1: 0.0, opp2: 0.0}
    cheap_votes = 0.0
    other_votes = 0.0
    reasons: list[str] = []

    fc_win = cases["first_cheap_win"]
    fc_streak = int(fc_win.get("streak", 0))
    if fc_streak <= -2:
        scores[cheap_team] += 2.0
        cheap_votes += 1.0
        reasons.append(f"First الرخيص في ستريك {_format_streak_str(fc_streak)} و لازم يربح")
    elif fc_streak >= 2:
        scores[other_team] += 1.8
        other_votes += 1.0
        reasons.append(f"First الرخيص في ستريك {_format_streak_str(fc_streak)} و السوق راح يقلبو")

    hcap_c = cases["hcap_m15_win"]
    hcap_streak = int(hcap_c.get("streak", 0))
    if hcap_streak <= -2:
        scores[cheap_team] += 1.5
        cheap_votes += 1.0
        reasons.append(f"-1.5 في ستريك {_format_streak_str(hcap_streak)} و لازم يربح بفارق 2+")
    elif hcap_streak >= 3:
        scores[other_team] += 1.0
        other_votes += 1.0
        reasons.append(f"-1.5 في ستريك {_format_streak_str(hcap_streak)} و يميل للعودة")

    cs_zone_c = cases["cs_zone_win"]
    cs_zone_streak = int(cs_zone_c.get("streak", 0))
    if cs_zone_streak <= -2 or (int(cs_zone_c.get("total", 0)) > 0 and float(cs_zone_c.get("win_pct", 0.0)) < 45.0):
        scores[cheap_team] += 1.0
        cheap_votes += 1.0
        reasons.append(f"Correct المنطقة في ستريك {_format_streak_str(cs_zone_streak)} و لازم تربح")

    cs_exp_c = cases["cs_exp_win"]
    cs_exp_streak = int(cs_exp_c.get("streak", 0))
    if cs_exp_streak >= 2 or float(cs_exp_c.get("win_pct", 0.0)) > 25.0:
        scores[other_team] += 0.9
        other_votes += 1.0
        reasons.append(f"Correct الغالي ({cs_exp_c.get('win_pct')}%) يضغط نحو كسر النمط")

    fav_1x2_c = cases["fav_1x2_win"]
    f1x2_streak = int(fav_1x2_c.get("streak", 0))
    if f1x2_streak <= -2:
        scores[cheap_team] += 1.2
        cheap_votes += 1.0
        reasons.append(f"1x2 المفضل في ستريك {_format_streak_str(f1x2_streak)} و لازم يرجع")
    elif f1x2_streak >= 3:
        scores[other_team] += 1.0
        other_votes += 1.0
        reasons.append(f"1x2 المفضل في ستريك {_format_streak_str(f1x2_streak)} و احتمال انقلاب")

    predicted_winner = opp1 if scores[opp1] >= scores[opp2] else opp2
    if scores[opp1] == scores[opp2]:
        predicted_winner = cheap_team

    mixed = (cheap_votes > 0 and other_votes > 0) or (not reasons)
    if mixed:
        prefix_mix = "مخلط، السوق ما زال ما قررش: "
    else:
        prefix_mix = ""

    why_text = prefix_mix + ("، و ".join(reasons) if reasons else f"النقاط تميل إلى {predicted_winner}")

    pred_obj = {
        "game_id": gid,
        "opp1": opp1,
        "opp2": opp2,
        "predicted_winner": predicted_winner,
        "scores": scores,
        "reason": why_text,
        "predicted_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    state["last_prediction_winner"] = pred_obj
    preds_by_gid = state.get("predictions_by_gid")
    if not isinstance(preds_by_gid, dict):
        preds_by_gid = {}
    preds_by_gid[gid] = pred_obj
    state["predictions_by_gid"] = preds_by_gid

    tg_msg = (
        f"🎯 توقع قبل الماتش: {opp1} vs {opp2}\n"
        f"الفائز المتوقع: {predicted_winner}\n"
        f"السبب: {why_text}، مالا الفائز هو {predicted_winner}"
    )
    tg_send_message(tg_msg)
    return pred_obj


def register_and_lock_bets(raw_list: list, headers: dict, state: dict) -> dict[str, dict]:
    registry: dict[str, dict] = dict(state.get("prematch_registry") or {})
    predicted_gids = set(state.get("predicted_gids") or [])

    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None:
            continue
        gid = str(g["I"])
        existing = registry.get(gid) if isinstance(registry.get(gid), dict) else {}

        if existing.get("locked"):
            continue

        opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
        opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
        ev_id = get_events_game_id(g)
        ref = build_game_referer(g, ev_id)
        pre_feed = is_prematch_feed(g)

        bets = existing.get("bets") or []
        ev_json = None

        if pre_feed:
            ev_json = fetch_game_events(ev_id, headers, referer=ref)
            is_fin = isinstance(ev_json, dict) and ev_json.get("isFinished") is True
            pre_ev = is_prematch_events(ev_json)
            if not is_fin and pre_ev:
                fresh = extract_bets_from_game(g, ev_json=ev_json)
                if fresh:
                    bets = fresh
            pre_now = pre_ev and (not is_fin)
            time.sleep(0.1)
        else:
            pre_now = False

        rec_entry = {
            "game_id": gid,
            "ev_id": ev_id,
            "referer": ref,
            "code_tag": extract_match_code_tag(g),
            "time_tag": extract_time_tag(g),
            "timestamp": existing.get("timestamp") or int(time.time()),
            "opp1": opp1,
            "opp2": opp2,
            "bets": bets,
            "captured_at": existing.get("captured_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "locked": not pre_now,
        }
        registry[gid] = rec_entry

        if pre_now and bets and gid not in predicted_gids:
            predict_winner_before_match(rec_entry, state)
            predicted_gids.add(gid)

    state["prematch_registry"] = registry
    state["predicted_gids"] = list(predicted_gids)[-500:]
    return registry


def evaluate_bet(bet: dict, s1: int, s2: int, ps5_s1: int | None = None, ps5_s2: int | None = None) -> bool | None:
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
        if ps5_s1 is None or ps5_s2 is None:
            return None
        outcome = meta.get("outcome")
        if outcome == "1":
            return ps5_s1 > ps5_s2
        if outcome == "2":
            return ps5_s2 > ps5_s1
        if outcome == "X":
            return ps5_s1 == ps5_s2

    return None


def parse_match_score_and_status(g: dict) -> tuple[int | None, int | None, bool, int | None, int | None]:
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}

    s1 = _to_int_safe(fs.get("S1"))
    s2 = _to_int_safe(fs.get("S2"))

    if s1 is None or s2 is None:
        s1 = _to_int_safe(sc.get("S1"))
        s2 = _to_int_safe(sc.get("S2"))

    ps = sc.get("PS")
    ps5_s1, ps5_s2 = _extract_after5_from_ps(ps)

    if (s1 is None or s2 is None) and isinstance(ps, list) and ps:
        last_p = ps[-1]
        if isinstance(last_p, dict):
            s1 = _to_int_safe(last_p.get("S1"))
            s2 = _to_int_safe(last_p.get("S2"))
        elif isinstance(last_p, str):
            m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", last_p)
            if m:
                s1, s2 = int(m.group(1)), int(m.group(2))

    cps = str(sc.get("CPS") or "").lower()
    sls = str(sc.get("SLS") or "").lower()
    is_finished = any(
        k in f"{cps} {sls}"
        for k in ("final", "finish", "end", "انته", "نهاية", "завершен")
    )
    return s1, s2, is_finished, ps5_s1, ps5_s2


def extract_from_game_events(ev_json: dict) -> tuple[int | None, int | None, bool, bool, int | None, int | None]:
    if not isinstance(ev_json, dict):
        return None, None, False, False, None, None

    non_started = is_prematch_events(ev_json)
    sc = ev_json.get("scores") if isinstance(ev_json.get("scores"), dict) else {}

    s1 = _to_int_safe(sc.get("scoreOpp1"))
    s2 = _to_int_safe(sc.get("scoreOpp2"))

    ps5_s1: int | None = None
    ps5_s2: int | None = None
    for p_key in ("periods", "penaltySeries", "shootout", "ps"):
        p_val = sc.get(p_key) or ev_json.get(p_key)
        a5_1, a5_2 = _extract_after5_from_ps(p_val)
        if a5_1 is not None and a5_2 is not None:
            ps5_s1, ps5_s2 = a5_1, a5_2
            break

    detail = sc.get("fullScoreDetail") if isinstance(sc.get("fullScoreDetail"), dict) else {}
    if s1 is None:
        s1 = _to_int_safe(detail.get("scoreOpp1"))
    if s2 is None:
        s2 = _to_int_safe(detail.get("scoreOpp2"))

    for key in ("fullScore", "score", "currentScore"):
        txt = str(sc.get(key) or "").strip()
        m = re.match(r"^(\d+)\s*[-:]\s*(\d+)$", txt)
        if m:
            s1, s2 = int(m.group(1)), int(m.group(2))
            break

    info_txt = str(sc.get("info") or "").lower()
    period_name = str(sc.get("currentPeriodName") or "").lower()
    game_status = _to_int_safe(sc.get("gameStatus"))

    is_finished = (not non_started) and (
        ev_json.get("isFinished") is True
        or bool(sc.get("isFinished"))
        or game_status == 1
        or any(
            k in f"{info_txt} {period_name}"
            for k in ("game finished", "full time", "full-time", "final", "finished", "ended", "انته", "نهاية")
        )
    )
    return s1, s2, is_finished, non_started, ps5_s1, ps5_s2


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


def merge_best_score(prev_s1, prev_s2, new_s1, new_s2) -> tuple[int | None, int | None]:
    if new_s1 is not None and new_s2 is not None:
        if prev_s1 is None or prev_s2 is None:
            return int(new_s1), int(new_s2)
        if int(new_s1) > 0 or int(new_s2) > 0:
            return int(new_s1), int(new_s2)
        if int(prev_s1) > 0 or int(prev_s2) > 0:
            return int(prev_s1), int(prev_s2)
        return 0, 0
    return prev_s1, prev_s2


def _recompute_cases_chronologically(all_matches: list[dict], cases_map: dict) -> None:
    for key, _, _ in CASE_DEFS:
        cases_map[key]["wins"] = 0
        cases_map[key]["losses"] = 0
        cases_map[key]["total"] = 0
        cases_map[key]["win_pct"] = 0.0
        cases_map[key]["streak"] = 0
        cases_map[key]["max_win_streak"] = 0
        cases_map[key]["max_loss_streak"] = 0
        cases_map[key]["last_10"] = []

    indexed = list(enumerate(all_matches))
    indexed.sort(key=lambda pair: _parse_time_sort_key(pair[1], pair[0]))
    ordered = [x[1] for x in indexed]

    for m_item in ordered:
        outcomes = m_item.get("case_outcomes") if isinstance(m_item.get("case_outcomes"), dict) else {}
        for k, won in outcomes.items():
            if k in cases_map and isinstance(won, bool):
                _apply_case_outcome(cases_map[k], won)


def update_engine_counters(rec: dict, state: dict) -> dict:
    """يحدّث العداد التراكمي الكامل بالترتيب الزمني (timestamp فقط) ويحفظ matches_history لآخر 10."""
    eng = _ensure_engine_state(state)
    cases = eng["cases"]

    s1 = int(rec["s1"])
    s2 = int(rec["s2"])
    ps5_s1 = _to_int_safe(rec.get("ps5_s1"))
    ps5_s2 = _to_int_safe(rec.get("ps5_s2"))
    total = s1 + s2
    opp1 = str(rec.get("opp1") or "Team1")
    opp2 = str(rec.get("opp2") or "Team2")
    raw_bets = rec.get("bets") if isinstance(rec.get("bets"), list) else []

    winner = opp1 if s1 > s2 else (opp2 if s2 > s1 else "Draw")
    margin = abs(s1 - s2)

    first_cands = []
    ind_o1_cands = []
    fav_1x2_cands = []
    fav_after5_cands = []
    actual_cs_odd = None

    for b in raw_bets:
        lbl = str(b.get("label") or "")
        meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
        odd_val = b.get("odd")
        won = evaluate_bet(b, s1, s2, ps5_s1=ps5_s1, ps5_s2=ps5_s2)
        if not isinstance(odd_val, (int, float)) or float(odd_val) <= 1.0:
            continue
        if meta.get("kind") == "first_unconverted" or "First Unconverted" in lbl:
            first_cands.append((float(odd_val), won))
        if "Individual Total" in lbl and "Over 1" in lbl:
            ind_o1_cands.append((float(odd_val), won))
        if meta.get("kind") == "1x2" and meta.get("side") in (1, 2):
            fav_1x2_cands.append((float(odd_val), won))
        if meta.get("kind") == "series5" and meta.get("outcome") in ("1", "2"):
            fav_after5_cands.append((float(odd_val), won))
        if meta.get("kind") == "exact_score" and meta.get("s1") == s1 and meta.get("s2") == s2:
            actual_cs_odd = float(odd_val)

    first_cands.sort(key=lambda x: x[0])
    ind_o1_cands.sort(key=lambda x: x[0], reverse=True)
    fav_1x2_cands.sort(key=lambda x: x[0])
    fav_after5_cands.sort(key=lambda x: x[0])

    fc_won = first_cands[0][1] if first_cands else None
    io_won = ind_o1_cands[0][1] if ind_o1_cands else None
    f1x2_won = fav_1x2_cands[0][1] if fav_1x2_cands else None
    fa5_won = fav_after5_cands[0][1] if fav_after5_cands else None

    case_outcomes: dict[str, bool | None] = {
        "first_cheap_win": fc_won,
        "ind_o1_exp_win": io_won,
        "cs_zone_win": (8.42 <= actual_cs_odd <= 10.20) if actual_cs_odd is not None else None,
        "cs_exp_win": (actual_cs_odd >= 21.00) if actual_cs_odd is not None else None,
        "both4_no_win": not (s1 >= 4 and s2 >= 4),
        "extra_no_win": not (s1 > 5 or s2 > 5),
        "hcap_m15_win": margin >= 2,
        "even_yes_win": (total % 2) == 0,
        "both2_yes_win": (s1 >= 2) and (s2 >= 2),
        "fav_1x2_win": f1x2_won,
        "fav_after5_win": fa5_won,
        "both_teams_score_win": (s1 >= 1) and (s2 >= 1),
    }

    gid = str(rec.get("id") or "")
    preds_by_gid = state.get("predictions_by_gid") if isinstance(state.get("predictions_by_gid"), dict) else {}
    pred_rec = preds_by_gid.get(gid)
    if isinstance(pred_rec, dict) and pred_rec.get("predicted_winner"):
        predicted_winner = str(pred_rec["predicted_winner"])
        flipped_winner = (winner != "Draw") and (predicted_winner != "Draw") and (predicted_winner != winner)
    else:
        predicted_winner = ""
        flipped_winner = False

    if flipped_winner:
        eng["flip_count"] = int(eng.get("flip_count", 0)) + 1

    match_entry = {
        "id": gid,
        "code_tag": rec.get("code_tag"),
        "time_tag": rec.get("time_tag"),
        "timestamp": rec.get("timestamp") or int(time.time()),
        "opp1": opp1,
        "opp2": opp2,
        "s1": s1,
        "s2": s2,
        "ps5_s1": ps5_s1,
        "ps5_s2": ps5_s2,
        "score": f"{s1}-{s2}",
        "total": total,
        "margin": margin,
        "winner": winner,
        "predicted_winner": predicted_winner,
        "flipped_winner": flipped_winner,
        "cs_odd": actual_cs_odd,
        "case_outcomes": case_outcomes,
    }

    all_matches = list(eng.get("all_matches") or [])
    all_matches.append(match_entry)
    all_matches.sort(key=lambda pair_item: _parse_time_sort_key(pair_item, 0))
    eng["all_matches"] = all_matches
    eng["matches_history"] = all_matches[-10:]

    totals_10 = list(eng.get("last_10_totals") or [])
    totals_10.append(total)
    eng["last_10_totals"] = totals_10[-10:]

    _recompute_cases_chronologically(eng["all_matches"], cases)
    state["engine"] = eng

    return {
        "engine": eng,
        "cases": cases,
        "match": match_entry,
        "predicted_winner": predicted_winner,
        "flipped_winner": flipped_winner,
        "flip_count": eng["flip_count"],
        "last_10_totals": eng["last_10_totals"],
    }


def analyze_with_ai(ai_ctx: dict) -> str:
    """يستدعي Gemini بالـ Prompt الموسع لتحليل كيفية توزيع السوق للفائز والأسواق."""
    eng = ai_ctx.get("engine") or {}
    cases = ai_ctx.get("cases") or {}
    m = ai_ctx.get("match") or {}
    pred_winner = ai_ctx.get("predicted_winner") or "لا يوجد توقع مسجل"
    flipped = bool(ai_ctx.get("flipped_winner"))
    flip_count = int(ai_ctx.get("flip_count") or 0)
    totals_10 = ai_ctx.get("last_10_totals") or []

    cases_lines = "\n".join(
        _format_case_full_line(cases[k]) for k, _, _ in CASE_DEFS if k in cases
    )

    fallback = (
        f"السوق خير الفائز ({m.get('winner', '-')}) في نتيجة {m.get('score', '-')} "
        f"(Total {m.get('total', 0)}، فارق {m.get('margin', 0)}) لموازنة العدادات.\n"
        f"التوقع قبل الماتش كان ({pred_winner}) والنتيجة ({m.get('winner', '-')}) -> "
        f"{'قلب الفائز ✅ قلبة رقم ' + str(flip_count) if flipped else 'لم يقلب الفائز'}.\n"
        f"{cases_lines}\n"
        f"آخر 10 Totals: {totals_10}"
    )

    if not GEMINI_API_KEY:
        return fallback

    prompt = (
        "أنت محلل محرك FIFA Penalty. المبدأ: السوق هو اللي يوزع الفائز، ماشي الفائز هو اللي يحدد السوق.\n"
        "بعد كل ماتش، حلل موسع كيما كنا نخدمو، سوق بسوق، حالة بحالة:\n\n"
        "1. مين فاز و علاش السوق خيرو؟ مثال: السوق خير PSG يربح 4-2 باش First الرخيص Bayern 1.41 يخسر و يطيح لـ 36%، و باش Correct الغالي 25.00 يربح و يطلع لـ 26.9%، و باش -1.5 يربح و يكسر ستريك الخسارة.\n"
        "2. واش المحرك قلب الفائز؟ قارن التوقع قبل الماتش مع النتيجة: توقعنا Bayern يفوز و جا PSG يفوز، نفس الشكل و قلب الفائز. هاذي هي القلبة، سجلها flip_count += 1.\n"
        "3. لكل حالة، اعطيني: نسبة الفوز الجديدة + الستريك الجديد + آخر 10 ✅❌. مثال: First الرخيص: 9/25 = 36% | ستريك -3 | آخر 10 ❌❌❌✅❌✅❌❌❌✅\n"
        "4. واش الدورة؟ بلوك صغير (Total 3-5) ولا كبير (Total 9-11)؟ آخر 10 Totals: [5,6,6,9,11,5,3,5,4,6]\n"
        "5. واش السوق راح يدير في الماتش الجاي؟ مين لازم يربح باش يعدل النسب؟\n\n"
        "اكتب التحليل موسع، 10-12 سطر، حالة بحالة، ما تختصرش، ما تلخصش. كل حالة بسطرها و نسبتها و ستريكها.\n\n"
        + json.dumps(
            {
                "match": m,
                "predicted_winner_before_match": pred_winner,
                "flipped_winner": flipped,
                "flip_count": flip_count,
                "last_10_totals": totals_10,
                "cases": cases,
                "recent_matches": (eng.get("matches_history") or [])[-10:],
            },
            ensure_ascii=False,
        )
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    res = http_post_json(url, {"contents": [{"parts": [{"text": prompt}]}]})
    if res and isinstance(res.get("candidates"), list) and res["candidates"]:
        parts = ((res["candidates"][0].get("content") or {}).get("parts")) or []
        txt = "\n".join(str(p.get("text") or "").strip() for p in parts if p.get("text")).strip()
        if txt:
            return txt
    return fallback


def format_match_message(rec: dict, ai_analysis: str = "", ai_ctx: dict | None = None) -> str | None:
    if rec.get("s1") is None or rec.get("s2") is None:
        return None

    code_tag = rec.get("code_tag") or f"#{rec.get('id')}"
    time_tag = rec.get("time_tag") or datetime.now().strftime("#t_%H_%M")
    opp1 = rec.get("opp1") or "Team1"
    opp2 = rec.get("opp2") or "Team2"
    s1 = int(rec["s1"])
    s2 = int(rec["s2"])
    ps5_s1 = _to_int_safe(rec.get("ps5_s1"))
    ps5_s2 = _to_int_safe(rec.get("ps5_s2"))

    score_str = f"{s1}:{s2}"
    score_hyphen = f"{s1}-{s2}"
    status_icon = "✅" if s1 != s2 else "❌"
    winner = opp1 if s1 > s2 else (opp2 if s2 > s1 else "Draw")

    raw_bets = rec.get("bets") if isinstance(rec.get("bets"), list) else []
    bet_lines: list[str] = []

    for b in raw_bets:
        won = evaluate_bet(b, s1, s2, ps5_s1=ps5_s1, ps5_s2=ps5_s2)
        mark = "✅" if won is True else ("❌" if won is False else "▫️")
        bet_lines.append(f"{mark} {b['label']} {float(b['odd']):.2f}")

    bets_text = "\n".join(bet_lines) if bet_lines else "لا توجد رهانات مسجلة قبل البداية"

    ctx = ai_ctx or {}
    pred_winner = str(ctx.get("predicted_winner") or "لا يوجد")
    flipped = bool(ctx.get("flipped_winner"))
    flip_count = int(ctx.get("flip_count") or 0)
    cases = ctx.get("cases") if isinstance(ctx.get("cases"), dict) else {}

    flip_status = f"قلب الفائز ✅ قلبة رقم {flip_count}" if flipped else "بدون قلبة"

    all_12_lines = [
        _format_case_full_line(cases[k])
        for k, _, _ in CASE_DEFS
        if isinstance(cases.get(k), dict)
    ]
    cases_block = "\n".join(all_12_lines) if all_12_lines else "لا توجد بيانات عدّاد بعد"
    ai_tail = f"\n\n🤖 تحليل AI:\n{ai_analysis}" if ai_analysis else ""

    return (
        f"🏁 {code_tag} {time_tag}\n"
        f"{status_icon} {opp1} ({score_str}) {opp2}\n"
        f"{bets_text}\n\n"
        f"🏆 {opp1} {score_hyphen} {opp2} | الفائز: {winner}\n"
        f"التوقع قبل: {pred_winner} | النتيجة: {flip_status}\n\n"
        f"📊 لكل حالة (12 حالة):\n"
        f"{cases_block}"
        f"{ai_tail}"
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


def _finalize_and_post(rec: dict, posted_ids: set, state: dict, headers: dict) -> None:
    gid = str(rec["id"])
    if gid in posted_ids or rec.get("s1") is None or rec.get("s2") is None:
        return
    ai_ctx = update_engine_counters(rec, state)
    ai_text = analyze_with_ai(ai_ctx)
    msg = format_match_message(rec, ai_analysis=ai_text, ai_ctx=ai_ctx)
    if msg:
        posted_ids.add(gid)
        tg_send_message(msg)


def sync_once(cookie: str, state: dict) -> None:
    headers = dict(DEFAULT_HEADERS)
    if cookie:
        headers["Cookie"] = cookie

    data = http_get_json(f"{BASE_URL}{FEED_PATH}", headers=headers)
    if not data:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Feed empty or blocked")
        return

    raw_list = data.get("Value") if isinstance(data.get("Value"), list) else []
    registry = register_and_lock_bets(raw_list, headers, state)

    posted_ids = set(state.get("posted_ids") or [])
    last_seen = dict(state.get("last_seen") or {})
    missing = dict(state.get("missing") or {})

    active_ids: set[str] = set()
    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None:
            continue
        gid = str(g["I"])
        active_ids.add(gid)
        missing[gid] = 0

        opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
        opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
        s1, s2, finished, ps5_s1, ps5_s2 = parse_match_score_and_status(g)

        reg_info = registry.get(gid) or {}
        ev_id = str(reg_info.get("ev_id") or get_events_game_id(g))
        ref = reg_info.get("referer") or build_game_referer(g, ev_id)

        ev_json = fetch_game_events(ev_id, headers, referer=ref)
        ev_s1, ev_s2, ev_finished, non_started, ev_ps5_s1, ev_ps5_s2 = extract_from_game_events(ev_json or {})

        if non_started:
            continue

        cand_s1, cand_s2 = merge_best_score(s1, s2, ev_s1, ev_s2)
        if ev_finished:
            finished = True

        prev = last_seen.get(gid, {})
        cur_s1, cur_s2 = merge_best_score(prev.get("s1"), prev.get("s2"), cand_s1, cand_s2)
        final_ps5_s1 = ev_ps5_s1 if ev_ps5_s1 is not None else (ps5_s1 if ps5_s1 is not None else prev.get("ps5_s1"))
        final_ps5_s2 = ev_ps5_s2 if ev_ps5_s2 is not None else (ps5_s2 if ps5_s2 is not None else prev.get("ps5_s2"))

        rec = {
            "id": gid,
            "ev_id": ev_id,
            "referer": ref,
            "code_tag": reg_info.get("code_tag") or prev.get("code_tag") or extract_match_code_tag(g),
            "time_tag": reg_info.get("time_tag") or prev.get("time_tag") or extract_time_tag(g),
            "timestamp": reg_info.get("timestamp") or prev.get("timestamp") or int(time.time()),
            "opp1": reg_info.get("opp1") or opp1,
            "opp2": reg_info.get("opp2") or opp2,
            "s1": cur_s1,
            "s2": cur_s2,
            "ps5_s1": final_ps5_s1,
            "ps5_s2": final_ps5_s2,
            "bets": reg_info.get("bets") or prev.get("bets") or [],
            "finished": finished or bool(prev.get("finished")),
        }
        last_seen[gid] = rec

        if rec["finished"] and gid not in posted_ids and rec.get("s1") is not None and rec.get("s2") is not None:
            _finalize_and_post(rec, posted_ids, state, headers)
        time.sleep(0.15)

    for gid, prev in list(last_seen.items()):
        if gid in active_ids or gid in posted_ids:
            continue
        missing[gid] = int(missing.get(gid) or 0) + 1
        if missing[gid] >= MISSING_CYCLES_TO_FINISH:
            for candidate_id in dict.fromkeys([str(prev.get("ev_id") or gid), gid]):
                ev_json = fetch_game_events(candidate_id, headers, referer=prev.get("referer"))
                ev_s1, ev_s2, _, ev_non_started, ev_ps5_s1, ev_ps5_s2 = extract_from_game_events(ev_json or {})
                if not ev_non_started:
                    m_s1, m_s2 = merge_best_score(prev.get("s1"), prev.get("s2"), ev_s1, ev_s2)
                    if m_s1 is not None and m_s2 is not None:
                        prev["s1"], prev["s2"] = m_s1, m_s2
                    if ev_ps5_s1 is not None and ev_ps5_s2 is not None:
                        prev["ps5_s1"], prev["ps5_s2"] = ev_ps5_s1, ev_ps5_s2

            prev["finished"] = True
            if prev.get("s1") is not None and prev.get("s2") is not None:
                _finalize_and_post(prev, posted_ids, state, headers)
            last_seen.pop(gid, None)

    state["posted_ids"] = list(posted_ids)[-500:]
    state["last_seen"] = {k: v for k, v in last_seen.items() if k not in posted_ids}
    state["missing"] = {k: v for k, v in missing.items() if k not in posted_ids}
    save_json(STATE_FILE, state)

    print(
        f"[{datetime.now().strftime('%H:%M:%S')}] Feed: {len(raw_list)} | "
        f"Tracked: {len(registry)} | Live: {len(active_ids)} | Posted: {len(posted_ids)}"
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
