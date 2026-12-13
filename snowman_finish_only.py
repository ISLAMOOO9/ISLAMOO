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
                "
