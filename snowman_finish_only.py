import json
import os
import re
import time
from datetime import datetime
from typing import Any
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
_RUNTIME_STATS = {
    "tg_sent": 0,
    "tg_failed": 0,
    "closed_by_missing": 0,
    "consecutive_feed_failures": 0,
}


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
    parts = _split_telegram_message(text)
    for part in parts:
        res = http_post_json(
            f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage",
            {
                "chat_id": str(CHANNEL_ID),
                "text": part,
                "disable_web_page_preview": True,
            },
        )
        if res and res.get("ok"):
            _RUNTIME_STATS["tg_sent"] += 1
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Sent to Telegram")
        else:
            _RUNTIME_STATS["tg_failed"] += 1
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


def _normalize_label(lbl: str) -> str:
    return re.sub(r"\s+", " ", (lbl or "").strip()).lower()


def extract_match_timestamp(g: dict, fallback: int | None = None) -> int:
    for field in ("S", "U"):
        ts_val = g.get(field)
        if isinstance(ts_val, (int, float)) and ts_val > 0:
            return int(ts_val)
    return int(fallback) if fallback is not None else int(time.time())


def _extract_after5_from_ps(ps_val: Any) -> tuple[int | None, int | None]:
    if not isinstance(ps_val, list) or not ps_val:
        return None, None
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


def extract_bets_from_game(
    g: dict,
    ev_json: dict | None = None,
    prev_bets: list[dict] | None = None,
) -> list[dict]:
    opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
    raw_items = collect_raw_market_items(g, ev_json=ev_json)

    prev_by_key: dict[str, dict] = {}
    prev_by_norm: dict[str, dict] = {}
    if isinstance(prev_bets, list):
        for pb in prev_bets:
            if isinstance(pb, dict):
                if pb.get("key"):
                    prev_by_key[str(pb["key"])] = pb
                if pb.get("label"):
                    prev_by_norm[_normalize_label(str(pb["label"]))] = pb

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
        norm_lbl = _normalize_label(label)
        if norm_lbl in seen_labels:
            continue
        seen_labels.add(norm_lbl)

        cur_odd = round(float(coef), 2)
        prior = prev_by_key.get(uniq) or prev_by_norm.get(norm_lbl)
        open_odd = float(prior["open_odd"]) if (prior and prior.get("open_odd") is not None) else cur_odd

        bets.append({
            "key": uniq,
            "label": label,
            "meta": meta,
            "odd": cur_odd,
            "open_odd": round(open_odd, 2),
            "lock_odd": cur_odd,
        })

    return bets


def _prune_old_entries(state: dict) -> None:
    registry = state.get("prematch_registry")
    if isinstance(registry, dict) and len(registry) > MAX_REGISTRY_ENTRIES:
        ordered_keys = sorted(
            registry.keys(),
            key=lambda k: int((registry.get(k) or {}).get("timestamp") or 0),
        )
        for k in ordered_keys[: len(registry) - MAX_REGISTRY_ENTRIES]:
            registry.pop(k, None)


def register_and_lock_bets(raw_list: list, headers: dict, state: dict) -> dict[str, dict]:
    registry: dict[str, dict] = dict(state.get("prematch_registry") or {})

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
                fresh = extract_bets_from_game(g, ev_json=ev_json, prev_bets=bets)
                if fresh:
                    bets = fresh
            pre_now = pre_ev and (not is_fin)
            time.sleep(0.1)
        else:
            pre_now = False

        registry[gid] = {
            "game_id": gid,
            "ev_id": ev_id,
            "referer": ref,
            "code_tag": extract_match_code_tag(g),
            "time_tag": extract_time_tag(g),
            "timestamp": existing.get("timestamp") or extract_match_timestamp(g),
            "opp1": opp1,
            "opp2": opp2,
            "bets": bets,
            "captured_at": existing.get("captured_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "locked": not pre_now,
        }

    state["prematch_registry"] = registry
    _prune_old_entries(state)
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


def _fmt_streak(val: int) -> str:
    return f"+{val}" if val > 0 else str(val)


def _step_streak(cur: int, won: bool) -> int:
    if won:
        return (cur + 1) if cur > 0 else 1
    return (cur - 1) if cur < 0 else -1


def _ensure_stats(state: dict) -> dict:
    st = state.get("stats")
    if not isinstance(st, dict):
        st = {}
    if not isinstance(st.get("teams"), dict):
        st["teams"] = {}
    if not isinstance(st.get("markets"), dict):
        st["markets"] = {}
    if not isinstance(st.get("streaks"), dict):
        st["streaks"] = {}
    if not isinstance(st.get("totals_history"), list):
        st["totals_history"] = []
    if not isinstance(st.get("h2h"), dict):
        st["h2h"] = {}
    state["stats"] = st
    return st


def _ensure_team_row(teams_map: dict, team: str) -> dict:
    row = teams_map.get(team)
    if not isinstance(row, dict):
        row = {
            "played": 0,
            "wins": 0,
            "losses": 0,
            "draws": 0,
            "streak": 0,
            "last_match": "-",
        }
        teams_map[team] = row
    return row


def _ensure_market_row(markets_map: dict, key: str, label: str) -> dict:
    row = markets_map.get(key)
    if not isinstance(row, dict):
        row = {
            "label": label,
            "played": 0,
            "wins": 0,
            "losses": 0,
            "streak": 0,
        }
        markets_map[key] = row
    else:
        row["label"] = label
    return row


def _ensure_streak_row(streaks_map: dict, key: str, title: str) -> dict:
    row = streaks_map.get(key)
    if not isinstance(row, dict):
        row = {
            "title": title,
            "streak": 0,
        }
        streaks_map[key] = row
    else:
        row["title"] = title
    return row


def _h2h_key(opp1: str, opp2: str) -> str:
    a, b = sorted([opp1.strip(), opp2.strip()])
    return f"{a} || {b}"


def _classify_market_group(bet: dict) -> str:
    meta = bet.get("meta") if isinstance(bet.get("meta"), dict) else {}
    kind = meta.get("kind")
    if kind == "1x2":
        return "1X2"
    if kind in ("total", "even_odd"):
        return "Total"
    if kind == "btts_min":
        return "Both"
    if kind == "extra_penalties":
        return "Extra"
    if kind == "handicap":
        return "Handicap"
    if kind == "exact_score":
        return "Correct"
    if kind == "win_to_nil":
        return "Win To Nil"
    return "Other"


def _unevaluable_type_name(bet: dict) -> str:
    meta = bet.get("meta") if isinstance(bet.get("meta"), dict) else {}
    kind = meta.get("kind")
    if kind == "series5":
        return "After 5 Penalties"
    if kind == "first_unconverted":
        return "First Unconverted Penalty"
    if kind == "penalty_shot":
        return "To Score Its Penalty"
    if kind == "unconverted_total":
        return "Total Unconverted Penalties"
    if kind == "total":
        return "Total (Push)"
    return str(bet.get("label") or kind or "Unevaluable")


def _format_market_stat_line(m_row: dict, match_res_txt: str) -> str:
    m_played = int(m_row["played"])
    m_wins = int(m_row["wins"])
    m_losses = int(m_row["losses"])
    m_pct = (m_wins / m_played * 100.0) if m_played > 0 else 0.0
    m_streak = _fmt_streak(int(m_row["streak"]))
    return (
        f"  • {m_row['label']}: {match_res_txt} | لعب {m_played} | "
        f"فايز {m_wins} | خاسر {m_losses} | نسبة {m_pct:.1f}% | سلسلة {m_streak}"
    )


def build_stats_report_and_update(rec: dict, state: dict) -> str:
    st = _ensure_stats(state)
    teams_map: dict[str, dict] = st["teams"]
    markets_map: dict[str, dict] = st["markets"]
    streaks_map: dict[str, dict] = st["streaks"]
    totals_history: list[int] = list(st["totals_history"])
    h2h_map: dict[str, dict] = st["h2h"]

    code_tag = str(rec.get("code_tag") or f"#{rec.get('id')}")
    time_tag = str(rec.get("time_tag") or datetime.now().strftime("#t_%H_%M"))
    opp1 = str(rec.get("opp1") or "Team1").strip()
    opp2 = str(rec.get("opp2") or "Team2").strip()
    s1 = int(rec["s1"])
    s2 = int(rec["s2"])
    ps5_s1 = _to_int_safe(rec.get("ps5_s1"))
    ps5_s2 = _to_int_safe(rec.get("ps5_s2"))

    total = s1 + s2
    diff = abs(s1 - s2)
    is_extended = (s1 > 5) or (s2 > 5)

    if s1 > s2:
        winner = opp1
        winner_type = "إضافي" if is_extended else "عادي"
    elif s2 > s1:
        winner = opp2
        winner_type = "إضافي" if is_extended else "عادي"
    else:
        winner = "تعادل"
        winner_type = "تعادل"

    # 2. الفرق
    t1_row = _ensure_team_row(teams_map, opp1)
    t2_row = _ensure_team_row(teams_map, opp2)

    t1_row["played"] = int(t1_row.get("played", 0)) + 1
    t2_row["played"] = int(t2_row.get("played", 0)) + 1

    if s1 > s2:
        t1_row["wins"] = int(t1_row.get("wins", 0)) + 1
        t1_row["streak"] = _step_streak(int(t1_row.get("streak", 0)), True)
        t2_row["losses"] = int(t2_row.get("losses", 0)) + 1
        t2_row["streak"] = _step_streak(int(t2_row.get("streak", 0)), False)
    elif s2 > s1:
        t2_row["wins"] = int(t2_row.get("wins", 0)) + 1
        t2_row["streak"] = _step_streak(int(t2_row.get("streak", 0)), True)
        t1_row["losses"] = int(t1_row.get("losses", 0)) + 1
        t1_row["streak"] = _step_streak(int(t1_row.get("streak", 0)), False)
    else:
        t1_row["draws"] = int(t1_row.get("draws", 0)) + 1
        t2_row["draws"] = int(t2_row.get("draws", 0)) + 1
        t1_row["streak"] = 0
        t2_row["streak"] = 0

    t1_row["last_match"] = f"{opp1} {s1}-{s2} {opp2}"
    t2_row["last_match"] = f"{opp1} {s1}-{s2} {opp2}"

    # 3 & 4. تجميع الأسواق حسب النوع + استبعاد غير القابل للتقييم + الـ Odds المهمة
    raw_bets = rec.get("bets") if isinstance(rec.get("bets"), list) else []

    grouped_entries: dict[str, list[dict]] = {
        "1X2": [],
        "Total": [],
        "Both": [],
        "Extra": [],
        "Handicap": [],
        "Correct": [],
        "Win To Nil": [],
    }
    unevaluable_types: list[str] = []
    seen_uneval_types: set[str] = set()
    unevaluable_count = 0

    imp_1x2: list[str] = []
    imp_correct_win: list[str] = []
    imp_total_ou: list[str] = []
    imp_extra: list[str] = []
    imp_both: list[str] = []

    for b in raw_bets:
        b_key = str(b.get("key") or _normalize_label(str(b.get("label") or "")))
        b_label = str(b.get("label") or b_key)
        b_odd = float(b.get("odd") or 0.0)
        meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
        kind = meta.get("kind")
        won = evaluate_bet(b, s1, s2, ps5_s1=ps5_s1, ps5_s2=ps5_s2)

        if won is None:
            unevaluable_count += 1
            utype = _unevaluable_type_name(b)
            if utype not in seen_uneval_types:
                seen_uneval_types.add(utype)
                unevaluable_types.append(utype)
            continue

        m_row = _ensure_market_row(markets_map, b_key, b_label)
        m_row["played"] = int(m_row.get("played", 0)) + 1
        if won:
            m_row["wins"] = int(m_row.get("wins", 0)) + 1
            m_row["streak"] = _step_streak(int(m_row.get("streak", 0)), True)
            match_res_txt = "فاز"
        else:
            m_row["losses"] = int(m_row.get("losses", 0)) + 1
            m_row["streak"] = _step_streak(int(m_row.get("streak", 0)), False)
            match_res_txt = "خسر"

        grp = _classify_market_group(b)
        entry = {
            "label": b_label,
            "odd": b_odd,
            "won": bool(won),
            "res_txt": match_res_txt,
            "m_row": m_row,
        }
        if grp in grouped_entries:
            grouped_entries[grp].append(entry)

        # جمع الـ Odds المهمة فقط
        if kind == "1x2":
            imp_1x2.append(f"{b_label} ({b_odd:.2f}) — {match_res_txt}")
        elif kind == "exact_score" and won:
            imp_correct_win.append(f"{b_label} ({b_odd:.2f}) — {match_res_txt}")
        elif kind == "total" and meta.get("scope") == "total":
            imp_total_ou.append(f"{b_label} ({b_odd:.2f}) — {match_res_txt}")
        elif kind == "extra_penalties":
            imp_extra.append(f"{b_label} ({b_odd:.2f}) — {match_res_txt}")
        elif kind == "btts_min":
            imp_both.append(f"{b_label} ({b_odd:.2f}) — {match_res_txt}")

    # بناء نص قسم 3: الأسواق مجموعة
    market_sections_lines: list[str] = []
    for grp_name in ("1X2", "Total", "Both", "Extra", "Handicap", "Correct", "Win To Nil"):
        items = grouped_entries.get(grp_name) or []
        market_sections_lines.append(f"- {grp_name}:")
        if not items:
            market_sections_lines.append("  • لا يوجد")
            continue

        if grp_name == "Correct":
            won_correct = [it for it in items if it["won"]]
            lost_correct_count = sum(1 for it in items if not it["won"])
            for wc in won_correct:
                market_sections_lines.append(_format_market_stat_line(wc["m_row"], wc["res_txt"]))
            if lost_correct_count > 0:
                market_sections_lines.append(f"  • باقي Correct Scores: عدد {lost_correct_count} كلهم خسر")
        else:
            for it in items:
                market_sections_lines.append(_format_market_stat_line(it["m_row"], it["res_txt"]))

    if unevaluable_count > 0:
        types_str = "، ".join(unevaluable_types) if unevaluable_types else "-"
        market_sections_lines.append(
            f"- غير قابل للتقييم من النتيجة النهائية: عدد {unevaluable_count} ({types_str}) — غير محسوبة في لعب/فايز/خاسر"
        )

    # بناء نص قسم 4: الـ Odds المهمة
    odds_lines = [
        "- 1X2: " + (" | ".join(imp_1x2) if imp_1x2 else "لا يوجد"),
        "- Correct الفايز: " + (" | ".join(imp_correct_win) if imp_correct_win else "لا يوجد"),
        "- Total Over/Under: " + (" | ".join(imp_total_ou) if imp_total_ou else "لا يوجد"),
        "- Extra: " + (" | ".join(imp_extra) if imp_extra else "لا يوجد"),
        "- Both: " + (" | ".join(imp_both) if imp_both else "لا يوجد"),
    ]

    # 5. السلاسل (قبل المباراة و بعد المباراة)
    streak_defs = [
        ("total_even", "Total زوجي", (total % 2) == 0),
        ("btts", "كلا الفريقين يسجل", (s1 >= 1 and s2 >= 1)),
        ("diff_2plus", "فارق 2+", diff >= 2),
        ("extended_yes", "أشواط/ركلات إضافية", is_extended),
        ("total_6", "Total 6", total == 6),
    ]
    streak_lines: list[str] = []
    for sk, stitle, s_won in streak_defs:
        s_row = _ensure_streak_row(streaks_map, sk, stitle)
        before_val = int(s_row.get("streak", 0))
        after_val = _step_streak(before_val, s_won)
        s_row["streak"] = after_val
        streak_lines.append(
            f"- {stitle}: قبل {_fmt_streak(before_val)} -> بعد {_fmt_streak(after_val)}"
        )

    # 6. المحرك (آخر 10 Totals، Total 6 في آخر 100، المواجهة)
    totals_history.append(total)
    totals_history = totals_history[-100:]
    st["totals_history"] = totals_history

    last_10_totals = totals_history[-10:]
    total_6_in_last_100 = sum(1 for x in totals_history if x == 6)

    hkey = _h2h_key(opp1, opp2)
    hrow = h2h_map.get(hkey)
    if not isinstance(hrow, dict):
        hrow = {"played": 0, "t1_wins": 0, "t2_wins": 0, "draws": 0, "last_score": "-"}
    hrow["played"] = int(hrow.get("played", 0)) + 1
    if s1 > s2:
        if opp1 <= opp2:
            hrow["t1_wins"] = int(hrow.get("t1_wins", 0)) + 1
        else:
            hrow["t2_wins"] = int(hrow.get("t2_wins", 0)) + 1
    elif s2 > s1:
        if opp2 <= opp1:
            hrow["t1_wins"] = int(hrow.get("t1_wins", 0)) + 1
        else:
            hrow["t2_wins"] = int(hrow.get("t2_wins", 0)) + 1
    else:
        hrow["draws"] = int(hrow.get("draws", 0)) + 1
    hrow["last_score"] = f"{opp1} {s1}-{s2} {opp2}"
    h2h_map[hkey] = hrow

    teams_lines = [
        f"- {tname}: لعب {int(tdata['played'])} | فايز {int(tdata['wins'])} | خاسر {int(tdata['losses'])} | تعادل {int(tdata['draws'])} | سلسلة {_fmt_streak(int(tdata['streak']))} | آخر مباراة: {tdata['last_match']}"
        for tname, tdata in teams_map.items()
    ]

    h2h_text = (
        f"{opp1} vs {opp2}: لعب {hrow['played']} | "
        f"تعادل {hrow['draws']} | آخر نتيجة: {hrow['last_score']}"
    )

    sections = [
        "1. المباراة:\n"
        f"- رقم: {code_tag}\n"
        f"- وقت: {time_tag}\n"
        f"- فريق أول: {opp1}\n"
        f"- فريق ثاني: {opp2}\n"
        f"- نتيجة: {s1}-{s2}\n"
        f"- Total: {total}\n"
        f"- فرق: {diff}\n"
        f"- فائز: {winner}\n"
        f"- نوع الفائز: {winner_type}",
        "2. الفرق:\n" + ("\n".join(teams_lines) if teams_lines else "- لا توجد بيانات"),
        "3. الأسواق مجموعة:\n" + "\n".join(market_sections_lines),
        "4. الـ Odds المهمة:\n" + "\n".join(odds_lines),
        "5. السلاسل:\n" + "\n".join(streak_lines),
        "6. المحرك:\n"
        f"- آخر 10 Totals: {last_10_totals}\n"
        f"- Total 6 في آخر 100: {total_6_in_last_100}\n"
        f"- المواجهة: {h2h_text}",
    ]
    return "\n\n".join(sections)


def format_match_message(rec: dict, state: dict | None = None) -> str | None:
    if rec.get("s1") is None or rec.get("s2") is None:
        return None
    target_state = state if isinstance(state, dict) else {}
    return build_stats_report_and_update(rec, target_state)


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
        _RUNTIME_STATS["consecutive_feed_failures"] += 1
        print(
            f"[{datetime.now().strftime('%H:%M:%S')}] Feed empty or blocked "
            f"(fails={_RUNTIME_STATS['consecutive_feed_failures']})"
        )
        return

    _RUNTIME_STATS["consecutive_feed_failures"] = 0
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
        prev = last_seen.get(gid, {})
        ev_id = str(reg_info.get("ev_id") or get_events_game_id(g))
        ref = reg_info.get("referer") or build_game_referer(g, ev_id)

        need_events = (
            not reg_info.get("locked")
            or finished
            or s1 is None
            or s2 is None
            or (ps5_s1 is None and prev.get("ps5_s1") is None)
        )
        if need_events:
            ev_json = fetch_game_events(ev_id, headers, referer=ref)
            ev_s1, ev_s2, ev_finished, non_started, ev_ps5_s1, ev_ps5_s2 = extract_from_game_events(ev_json or {})
            time.sleep(0.15)
        else:
            ev_s1 = ev_s2 = ev_ps5_s1 = ev_ps5_s2 = None
            ev_finished = False
            non_started = False

        if non_started:
            continue

        cand_s1, cand_s2 = merge_best_score(s1, s2, ev_s1, ev_s2)
        if ev_finished:
            finished = True

        cur_s1, cur_s2 = merge_best_score(prev.get("s1"), prev.get("s2"), cand_s1, cand_s2)
        final_ps5_s1 = (
            ev_ps5_s1
            if ev_ps5_s1 is not None
            else (ps5_s1 if ps5_s1 is not None else prev.get("ps5_s1"))
        )
        final_ps5_s2 = (
            ev_ps5_s2
            if ev_ps5_s2 is not None
            else (ps5_s2 if ps5_s2 is not None else prev.get("ps5_s2"))
        )

        rec = {
            "id": gid,
            "ev_id": ev_id,
            "referer": ref,
            "code_tag": reg_info.get("code_tag") or prev.get("code_tag") or extract_match_code_tag(g),
            "time_tag": reg_info.get("time_tag") or prev.get("time_tag") or extract_time_tag(g),
            "timestamp": reg_info.get("timestamp") or prev.get("timestamp") or extract_match_timestamp(g),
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
            msg = format_match_message(rec, state)
            if msg:
                posted_ids.add(gid)
                tg_send_message(msg)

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
            _RUNTIME_STATS["closed_by_missing"] += 1
            if prev.get("s1") is not None and prev.get("s2") is not None:
                msg = format_match_message(prev, state)
                if msg:
                    posted_ids.add(gid)
                    tg_send_message(msg)
            last_seen.pop(gid, None)

    state["posted_ids"] = list(posted_ids)[-500:]
    state["last_seen"] = {k: v for k, v in last_seen.items() if k not in posted_ids}
    state["missing"] = {k: v for k, v in missing.items() if k not in posted_ids}
    _prune_old_entries(state)
    save_json(STATE_FILE, state)

    print(
        f"[{datetime.now().strftime('%H:%M:%S')}] Feed: {len(raw_list)} | "
        f"Tracked: {len(registry)} | Live: {len(active_ids)} | Posted: {len(posted_ids)} | "
        f"TG ok/fail: {_RUNTIME_STATS['tg_sent']}/{_RUNTIME_STATS['tg_failed']} | "
        f"MissingClosed: {_RUNTIME_STATS['closed_by_missing']}"
    )


def main() -> None:
    cookie = load_cookie()
    state = load_json(STATE_FILE, {})
    while True:
        try:
            sync_once(cookie, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: {exc}")
        fails = int(_RUNTIME_STATS.get("consecutive_feed_failures") or 0)
        sleep_sec = min(POLL_INTERVAL_SECONDS * (2 ** min(fails, 4)), 60) if fails > 0 else POLL_INTERVAL_SECONDS
        time.sleep(sleep_sec)


if __name__ == "__main__":
    main()
