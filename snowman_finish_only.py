import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = os.environ.get("COINPLAY_BASE_URL", "https://coinplay.com").rstrip("/")
FIFA_FEED_URLS = [
    f"{BASE_URL}/service-api/LiveFeed/Get1x2_VZip?sports=85&count=300&lng=en&gr=518&mode=4&country=8&partner=288&getEmpty=true",
    f"{BASE_URL}/service-api/LiveFeed/Get1x2_VZip?sports=85&count=300&lng=en&gr=518&mode=4&country=8&partner=288&getEmpty=true&tf=1",
]
EVENTS_PATH_TMPL = (
    "/service-api/main-live-feed/v3/gameEvents"
    "?cfView=3&countEvents=750&country=8&fcountry=8&gameId={game_id}&gr=518&lng=en_GB&ref=288"
)

DEFAULT_COOKIE = (
    "typeBetNames=full; coefview=0; _ga=GA1.1.900544651.1795307418; "
    "_ym_uid=1795307421848430833; _ym_d=1795307421; _gcl_au=1.1.1761369671.1795307421; "
    "__user_id=uid-3588082060.5633251995; uplifto_vid=bc4e979f-5c2c-4154-848f-c8bc6d0cde04; "
    "_cs_c=0; _fbp=fb.1.1795307428998.526040968895882046.AQYAAQMC; "
    "che_g=9d93f746-63b5-e11c-dafd-173635432a3f; sh.session.id=c374ca03-1c79-4971-94e8-2583df8e67f9; "
    "cur=USDT; afterRegistration=10; fatman_uuid=f1f6e6b2-fa52-4067-8cb9-7ca642994ccb; "
    "right_side=right; uhash=ba2da71fcc9dc87ec4898eab0c703e44; firstAuthRedirect=1; "
    "application_locale=en; platform_type=desktop; v3fr=1; "
    "_cs_id=d9c2f990-54c5-a890-fee1-f724c5273759.1795307429.20.1797194746.1797194327.1.1829471429918.1.x; "
    "_ga_4ZQBC78SDY=GS2.1.s1797194319$o23$g1$t1797194948$j60$l0$h0; "
    "_ga_N1MP920VBJ=GS2.1.s1797194320$o22$g1$t1797194948$j60$l0$h0; "
    "visit=1-b9b2bdf6898d8b41cc9764735d22a566; SESSION=5176707fb5dd10644462bd2394a5f052; "
    "completed_user_settings=true; tzo=0; ggru=188; lng=en; flaglng=en; "
    "leftMenuClosedGroupsId=%5B%5D; new_view_score=false; "
    'g_state={"i_l":0,"i_ll":1797276321303,"i_e":{"enable_itp_optimization":24},"i_et":1797276321303,"i_b":"PsuJ9eylcDJHOqF+t550+fEVIwVHpPbFzS17otT41kE"}'
)

TG_BOT_TOKEN = os.environ.get(
    "TG_BOT_TOKEN",
    "9175186220:AAGwa8q_g9wanP5lBTIIdU8j12QXopH5qv0",
).strip()
DEFAULT_CHAT_ID = os.environ.get(
    "TG_CHANNEL_ID",
    "-1005841616300",
).strip()

STATE_FILE = "islamov2_category_picker_state.json"
COOKIE_FILE = "coinplay_cookie.txt"
TG_MAX_MESSAGE_LEN = 4096
EVENTS_CACHE_TTL_SECONDS = 8.0
SHOW_RAW_CODES = False

PENALTY_KEYWORDS = (
    "penalty",
    "penalties",
    "shootout",
    "ركلات",
    "جزاء",
    "بينالتي",
    "ترجيح",
)

BTN_CATEGORIES = "Leagues"
BTN_REFRESH = "Refresh"
BTN_BANKROLL = "Balance"

MAIN_KEYBOARD = {
    "keyboard": [
        [{"text": BTN_CATEGORIES}, {"text": BTN_REFRESH}],
        [{"text": BTN_BANKROLL}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-GB,en;q=0.9",
    "Referer": f"{BASE_URL}/en/live/fifa",
    "X-Requested-With": "XMLHttpRequest",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Connection": "keep-alive",
}

TYPE_LABELS: Dict[int, str] = {
    1: "1X2 1",
    2: "1X2 X",
    3: "1X2 2",
    4: "DC 1X",
    5: "DC 12",
    6: "DC X2",
    7: "HCP 1",
    8: "HCP 2",
    9: "Total O",
    10: "Total U",
    11: "IT1 O",
    12: "IT1 U",
    13: "IT2 O",
    14: "IT2 U",
    182: "Even",
    183: "Odd",
    184: "T1 Score Y",
    185: "T1 Score N",
    186: "T2 Score Y",
    187: "T2 Score N",
    188: "H1>H2",
    189: "H1=H2",
    190: "H1<H2",
    478: "GBH Y",
    479: "GBH N",
    5298: "Exact Goals",
}

GROUP_LABELS: Dict[int, str] = {
    1: "1X2",
    2: "Handicap",
    5: "Exact",
    8: "DC",
    11: "HTFT",
    14: "EvenOdd",
    15: "IT1",
    17: "Total",
    18: "HalvesCmp",
    19: "BTTS/Extra",
    20: "Sub20",
    32: "BothHalves",
    43: "T1 Half",
    44: "T2 Half",
    62: "IT2",
    136: "Correct Score",
    8015: "First Goal",
    9939: "Exact Goals",
    10046: "Both Halves Win",
}

M731_MAP: Dict[Optional[float], str] = {
    None: "CS 0-0",
    0.001: "CS 0-1",
    0.002: "CS 0-2",
    0.003: "CS 0-3",
    0.004: "CS 0-4",
    1.0: "CS 1-0",
    1.001: "CS 1-1",
    1.002: "CS 1-2",
    1.003: "CS 1-3",
    1.004: "CS 1-4",
    2.0: "CS 2-0",
    2.001: "CS 2-1",
    2.002: "CS 2-2",
    2.003: "CS 2-3",
    2.004: "CS 2-4",
    3.0: "CS 3-0",
    3.001: "CS 3-1",
    3.002: "CS 3-2",
    3.003: "CS 3-3",
    4.0: "CS 4-0",
    4.001: "CS 4-1",
    4.002: "CS 4-2",
    5.0: "CS 5-0",
    5.001: "CS 5-1",
    5.002: "CS 5-2",
}

EVENTS_CACHE: Dict[str, Tuple[float, Optional[dict]]] = {}
EXECUTOR = ThreadPoolExecutor(max_workers=8)


@dataclass
class BankrollState:
    units: float = 0.0
    wins: int = 0
    losses: int = 0
    stake_per_match: float = 1.0

    def settle(self, won: bool, odd: Optional[float] = None) -> float:
        stake = self.stake_per_match
        if won:
            eff_odd = odd if (odd is not None and odd > 1.0) else 1.9
            delta = stake * (eff_odd - 1.0)
            self.units += delta
            self.wins += 1
            return delta
        delta = -stake
        self.units += delta
        self.losses += 1
        return delta

    def to_dict(self) -> dict:
        return {
            "units": round(self.units, 4),
            "wins": self.wins,
            "losses": self.losses,
            "stake_per_match": self.stake_per_match,
        }

    @classmethod
    def from_dict(cls, d: dict | None) -> "BankrollState":
        d = d or {}
        return cls(
            units=float(d.get("units", 0.0)),
            wins=int(d.get("wins", 0)),
            losses=int(d.get("losses", 0)),
            stake_per_match=float(d.get("stake_per_match", 1.0)),
        )


def load_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data: Any) -> None:
    tmp = f"{path}.tmp"
    try:
        if isinstance(data, dict) and isinstance(data.get("copy_cache"), dict):
            cc = data["copy_cache"]
            if len(cc) > 100:
                keys = list(cc.keys())[-100:]
                data["copy_cache"] = {k: cc[k] for k in keys}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, path)
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


def load_cookie() -> str:
    env_cookie = os.environ.get("COINPLAY_COOKIE", "").strip()
    if env_cookie:
        return env_cookie
    if os.path.exists(COOKIE_FILE):
        try:
            with open(COOKIE_FILE, "r", encoding="utf-8") as f:
                txt = f.read().strip()
                if txt:
                    return txt
        except Exception:
            pass
    return DEFAULT_COOKIE


def http_get_json(url: str, headers: dict | None = None, timeout: float = 6.0) -> Tuple[dict | None, str]:
    req = Request(url, headers=dict(headers or {}), method="GET")
    try:
        with urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8", errors="replace")), ""
    except HTTPError as e:
        return None, f"HTTP {e.code}"
    except URLError as e:
        return None, f"NET {e.reason}"
    except Exception as e:
        return None, str(e)


def tg_api_call(method: str, payload: dict | None = None, timeout: float = 12.0) -> dict | None:
    if not TG_BOT_TOKEN:
        return None
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/{method}"
    if payload is None:
        data, _ = http_get_json(url, timeout=timeout)
        return data
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=timeout) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def tg_answer_callback(callback_query_id: str, text: str = "") -> None:
    if not callback_query_id:
        return
    EXECUTOR.submit(
        tg_api_call,
        "answerCallbackQuery",
        {"callback_query_id": callback_query_id, "text": text[:180], "show_alert": False},
        4.0,
    )


def tg_send(
    text: str,
    chat_id: str | None = None,
    reply_markup: dict | None = None,
    parse_mode: str | None = None,
) -> None:
    target = str(chat_id or DEFAULT_CHAT_ID).strip()
    if not target:
        return
    payload: dict = {
        "chat_id": target,
        "text": text[:TG_MAX_MESSAGE_LEN],
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    res = tg_api_call("sendMessage", payload, timeout=8.0)
    if res and res.get("ok"):
        return
    if parse_mode:
        fallback = dict(payload)
        fallback.pop("parse_mode", None)
        fallback["text"] = text.replace("```", "")[:TG_MAX_MESSAGE_LEN]
        tg_api_call("sendMessage", fallback, timeout=8.0)


def tg_edit_message(
    chat_id: str,
    message_id: int,
    text: str,
    reply_markup: dict | None = None,
    parse_mode: str | None = None,
) -> bool:
    payload: dict = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text[:TG_MAX_MESSAGE_LEN],
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    res = tg_api_call("editMessageText", payload, timeout=8.0)
    if res and res.get("ok"):
        return True
    if parse_mode:
        fallback = dict(payload)
        fallback.pop("parse_mode", None)
        fallback["text"] = text.replace("```", "")[:TG_MAX_MESSAGE_LEN]
        res2 = tg_api_call("editMessageText", fallback, timeout=8.0)
        return bool(res2 and res2.get("ok"))
    return False


def is_penalty_only(g: dict) -> bool:
    blob = " ".join(
        str(g.get(k) or "") for k in ("L", "LE", "LR", "CN", "O1", "O2", "O1E", "O2E")
    ).lower()
    return any(kw in blob for kw in PENALTY_KEYWORDS)


def _league_name(g: dict) -> str:
    for k in ("L", "LE", "LR", "CN"):
        val = str(g.get(k) or "").strip()
        if val:
            return val
    return "FIFA"


def _league_priority(name: str) -> Tuple[int, str]:
    low = name.lower()
    if "5x5" in low or "rush" in low:
        return (0, low)
    if "4x4" in low:
        return (1, low)
    if "3x3" in low:
        return (2, low)
    if "simulation" in low:
        return (3, low)
    return (4, low)


def get_events_game_id(g: dict) -> str:
    for k in ("CI", "constId", "MG", "mainGameId", "I"):
        if g.get(k) is not None and str(g.get(k)).strip():
            return str(g.get(k)).strip()
    return str(g.get("I"))


def _parse_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _market_label(it: dict, group_name: str = "", period_prefix: str = "") -> Tuple[str, str]:
    custom_name = str(it.get("N") or it.get("name") or "").strip()
    t = it.get("T") if "T" in it else it.get("type")
    p = it.get("P") if "P" in it else (it.get("parameter") if "parameter" in it else it.get("param"))
    try:
        ti = int(t)
    except (TypeError, ValueError):
        ti = -1

    grp = group_name.strip() or "Main"
    pfx = f"{period_prefix} " if period_prefix else ""

    if ti == 731:
        pf = _parse_float(p)
        if pf is None:
            cs_label = M731_MAP[None]
        else:
            cs_label = M731_MAP.get(round(pf, 3)) or M731_MAP.get(float(int(pf))) or f"CS M731 {pf}"
        return (f"{period_prefix} CS".strip() if period_prefix else "FT CS"), cs_label

    if custom_name:
        param_str = f" {p}" if p not in (None, "") and str(p) not in custom_name else ""
        return grp, f"{pfx}{custom_name}{param_str}"

    if ti in (180, 181):
        base = "BTTS Y" if ti == 180 else "BTTS N"
        if period_prefix:
            base = f"{period_prefix} {base}" if SHOW_RAW_CODES else ""
        return grp, base

    base = TYPE_LABELS.get(ti, f"M{t}" if SHOW_RAW_CODES else "")
    if not base:
        return grp, ""
    param_str = f" {p}" if p not in (None, "") and str(p) not in base else ""
    return grp, f"{pfx}{base}{param_str}"


def extract_all_markets(m_info: dict, ev_json: dict | None) -> Dict[str, List[Tuple[str, float]]]:
    grouped: Dict[str, Dict[str, float]] = {}
    main_btts: Tuple[Optional[float], Optional[float]] = (None, None)

    def ingest_item(it: dict, fallback_group: str = "Main", period_prefix: str = "") -> None:
        if not isinstance(it, dict) or it.get("B") or it.get("blocked"):
            return
        coef = it.get("C") if "C" in it else it.get("cf")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            return
        odd = float(coef)
        ti_raw = it.get("T") if "T" in it else it.get("type")
        try:
            ti = int(ti_raw)
        except (TypeError, ValueError):
            ti = -1

        nonlocal main_btts
        if not period_prefix and fallback_group in ("Main", "BTTS/Extra"):
            if ti == 180:
                main_btts = (odd, main_btts[1])
            elif ti == 181:
                main_btts = (main_btts[0], odd)

        grp, label = _market_label(it, fallback_group, period_prefix=period_prefix)
        if not label:
            return
        if ti in (180, 181) and not period_prefix:
            ref_y, ref_n = main_btts
            ok = (ti == 180 and (ref_y is None or abs(odd - ref_y) <= 0.08)) or (
                ti == 181 and (ref_n is None or abs(odd - ref_n) <= 0.08)
            )
            if not ok and not SHOW_RAW_CODES:
                return
        grouped.setdefault(grp, {})[label] = odd

    for it in (m_info.get("E") or []):
        ingest_item(it, "FT Main", "")

    for grp in (m_info.get("AE") or []):
        if isinstance(grp, dict):
            gname = str(grp.get("GN") or grp.get("N") or "FT Extra")
            for it in (grp.get("ME") or []):
                ingest_item(it, gname, "")

    def walk_events(node: Any, period_prefix: str = "FT", group_name: str = "Events") -> None:
        if isinstance(node, list):
            for elem in node:
                walk_events(elem, period_prefix, group_name)
        elif isinstance(node, dict):
            gid = node.get("groupId")
            g_tag = ""
            if gid is not None:
                try:
                    g_tag = GROUP_LABELS.get(int(gid), f"G{gid}" if SHOW_RAW_CODES else "")
                except (TypeError, ValueError):
                    g_tag = f"G{gid}" if SHOW_RAW_CODES else ""
            raw_gname = str(node.get("name") or node.get("GN") or node.get("N") or g_tag or "")
            gname = f"{period_prefix} {raw_gname}".strip() if raw_gname else period_prefix

            if ("C" in node or "cf" in node) and ("T" in node or "type" in node or "N" in node):
                ingest_item(node, gname, period_prefix=period_prefix)
            for k in ("events", "eventGroups", "ME", "items", "markets"):
                if k in node:
                    walk_events(node[k], period_prefix, gname)

    if isinstance(ev_json, dict):
        walk_events(ev_json.get("eventGroups"), "FT", "FT Events")
        sub_games = ev_json.get("subGamesForMainGame") or []
        for idx, sg in enumerate(sub_games, start=1):
            if isinstance(sg, dict):
                period = str(sg.get("periodName") or sg.get("gameTypeName") or "").strip().upper()
                if "1" in period or "FIRST" in period:
                    pfx = "H1"
                elif "2" in period or "SECOND" in period:
                    pfx = "H2"
                else:
                    pfx = "H1" if idx == 1 else ("H2" if idx == 2 else f"SUB{idx}")
                walk_events(sg.get("eventGroups") or sg.get("events") or [], pfx, f"{pfx} Markets")

    return {grp: sorted(items.items()) for grp, items in grouped.items() if items}


def _norm_key(label: str) -> str:
    return re.sub(r"\s+", " ", str(label or "").strip().lower())


def _pick_odds(items: List[Tuple[str, float]], patterns: List[str], limit: int = 6) -> List[Tuple[str, float]]:
    picked: List[Tuple[str, float]] = []
    used = set()
    for pat in patterns:
        rx = re.compile(pat, re.IGNORECASE)
        for lbl, odd in items:
            if lbl in used:
                continue
            if rx.search(lbl):
                picked.append((lbl, odd))
                used.add(lbl)
                if len(picked) >= limit:
                    return picked
    return picked


def _fmt_pairs(pairs: List[Tuple[str, float]]) -> str:
    return " | ".join(f"{lbl} {odd:.2f}" for lbl, odd in pairs)


def _extract_period_buckets(
    grouped: Dict[str, List[Tuple[str, float]]],
    prefix_mode: str,
) -> Dict[str, List[Tuple[str, float]]]:
    merged: List[Tuple[str, float]] = []

    for grp, pairs in grouped.items():
        g_up = grp.upper()
        is_h1 = g_up.startswith("H1") or "1ST HALF" in g_up
        is_h2 = g_up.startswith("H2") or "2ND HALF" in g_up

        if prefix_mode == "FT":
            if is_h1 or is_h2:
                continue
            merged.extend(pairs)
        elif prefix_mode == "H1":
            if is_h1:
                merged.extend(pairs)
        elif prefix_mode == "H2":
            if is_h2:
                merged.extend(pairs)

    by_norm: Dict[str, Tuple[str, float]] = {}
    for lbl, odd in merged:
        clean_lbl = re.sub(r"^(H1|H2|FT)\s+", "", lbl).strip()
        if not clean_lbl or re.fullmatch(r"M\d+(\s+[\d.]+)?", clean_lbl):
            continue
        nk = _norm_key(clean_lbl)
        if nk not in by_norm:
            by_norm[nk] = (clean_lbl, odd)

    all_items = list(by_norm.values())
    buckets: Dict[str, List[Tuple[str, float]]] = {}

    x12 = _pick_odds(all_items, [r"^1x2\s*1$", r"^1x2\s*x$", r"^1x2\s*2$"], 3)
    dc = _pick_odds(all_items, [r"^dc\s*1x$", r"^dc\s*12$", r"^dc\s*x2$"], 3)
    tot = _pick_odds(
        all_items,
        [r"total\s*o\s*1\.5", r"total\s*o\s*2\.5", r"total\s*o\s*3\.5", r"total\s*u\s*2\.5", r"total\s*u\s*3\.5"],
        5,
    )
    btts = _pick_odds(all_items, [r"^btts\s*y$", r"^btts\s*n$", r"^gbh\s*y$", r"^gbh\s*n$"], 4)
    hcp = _pick_odds(all_items, [r"^hcp\s*1\s*-1\.0", r"^hcp\s*1\s*-1\.5", r"^hcp\s*2\s*1\.0", r"^hcp\s*1\b", r"^hcp\s*2\b"], 4)
    eo = _pick_odds(all_items, [r"^even$", r"^odd$"], 2)
    cs = _pick_odds(all_items, [r"^cs\s*1-0$", r"^cs\s*2-0$", r"^cs\s*1-1$", r"^cs\s*2-1$", r"^cs\s*0-0$"], 5)

    if x12:
        buckets["1X2"] = x12
    if dc:
        buckets["DC"] = dc
    if tot:
        buckets["Total"] = tot
    if btts:
        buckets["BTTS"] = btts
    if hcp:
        buckets["HCP"] = hcp
    if eo:
        buckets["EO"] = eo
    if cs:
        buckets["CS"] = cs
    return buckets


def build_copy_text(m_info: dict, grouped: Dict[str, List[Tuple[str, float]]]) -> str:
    lines = [f"{m_info['match_label']} | {m_info['league']} | {m_info['starts_in']}"]
    for title, mode in (("FULL TIME", "FT"), ("1ST HALF", "H1"), ("2ND HALF", "H2")):
        buckets = _extract_period_buckets(grouped, mode)
        if not buckets:
            continue
        lines.append(f"--- {title} ---")
        for b_name, pairs in buckets.items():
            lines.append(f"[{b_name}] {_fmt_pairs(pairs)}")
    return "\n".join(lines)[:3650]


def fetch_events_cached(ev_id: str, headers: dict, force: bool = False) -> Tuple[dict | None, str]:
    now = time.monotonic()
    cached = EVENTS_CACHE.get(ev_id)
    if not force and cached and (now - cached[0]) <= EVENTS_CACHE_TTL_SECONDS:
        return cached[1], ""
    data, err = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=ev_id)}", headers=headers, timeout=4.5)
    if data is not None:
        EVENTS_CACHE[ev_id] = (now, data)
        return data, ""
    if cached:
        return cached[1], err
    return None, err


def refresh_categories_catalog(state: dict) -> Tuple[Dict[str, List[dict]], str]:
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie:
        headers["Cookie"] = cookie

    raw_list: List[dict] = []
    seen_ids = set()
    last_err = ""

    for url in FIFA_FEED_URLS:
        data, err = http_get_json(url, headers=headers, timeout=6.0)
        if err:
            last_err = err
            continue
        items = data.get("Value") if isinstance(data, dict) and isinstance(data.get("Value"), list) else []
        for g in items:
            if not isinstance(g, dict):
                continue
            gid = str(g.get("I") or "")
            if not gid or gid in seen_ids:
                continue
            seen_ids.add(gid)
            raw_list.append(g)

    if not raw_list and last_err:
        return state.get("categories") or {}, last_err

    raw_cats: Dict[str, List[dict]] = {}
    matches_cache: Dict[str, dict] = {}

    for g in raw_list:
        if is_penalty_only(g):
            continue
        gid = str(g["I"])
        league = _league_name(g)
        opp1 = str(g.get("O1") or g.get("O1E") or "Team 1").strip()
        opp2 = str(g.get("O2") or g.get("O2E") or "Team 2").strip()
        sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
        starts_in = str(sc.get("SLS") or ("LIVE" if sc.get("CP") else "PRE")).strip()

        compact_e = [x for x in (g.get("E") or []) if isinstance(x, dict)]
        compact_ae = []
        for grp in (g.get("AE") or []):
            if isinstance(grp, dict):
                compact_ae.append({
                    "GN": grp.get("GN") or grp.get("N") or "Extra",
                    "ME": [x for x in (grp.get("ME") or []) if isinstance(x, dict)],
                })

        item = {
            "game_id": gid,
            "events_id": get_events_game_id(g),
            "league": league,
            "opp1": opp1,
            "opp2": opp2,
            "match_label": f"{opp1} vs {opp2}",
            "starts_in": starts_in,
            "E": compact_e,
            "AE": compact_ae,
        }
        raw_cats.setdefault(league, []).append(item)
        matches_cache[gid] = item

    ordered_names = sorted(raw_cats.keys(), key=_league_priority)
    categories: Dict[str, List[dict]] = {k: raw_cats[k] for k in ordered_names}

    state["categories"] = categories
    state["matches_cache"] = matches_cache
    return categories, ""


def categories_keyboard(categories: Dict[str, List[dict]], page: int = 0) -> dict:
    cat_names = list(categories.keys())
    per_page = 24
    total_pages = max(1, (len(cat_names) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    end = min(len(cat_names), start + per_page)

    rows = []
    for idx in range(start, end, 2):
        row = []
        for c_idx in (idx, idx + 1):
            if c_idx < end:
                cname = cat_names[c_idx]
                row.append({
                    "text": f"{cname[:24]} ({len(categories[cname])})",
                    "callback_data": f"cat:{c_idx}:0",
                })
        rows.append(row)

    nav = []
    if page > 0:
        nav.append({"text": "< Prev", "callback_data": f"catpage:{page - 1}"})
    nav.append({"text": f"{page + 1}/{total_pages}", "callback_data": "noop"})
    if page + 1 < total_pages:
        nav.append({"text": "Next >", "callback_data": f"catpage:{page + 1}"})
    rows.append(nav)
    rows.append([{"text": "Reload Leagues", "callback_data": "refresh_cats"}])
    return {"inline_keyboard": rows}


def matches_keyboard(cat_idx: int, matches: List[dict], page: int = 0) -> dict:
    per_page = 20
    total_pages = max(1, (len(matches) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    end = min(len(matches), start + per_page)

    rows = []
    for m_idx in range(start, end):
        m = matches[m_idx]
        rows.append([{
            "text": f"{m['match_label']} [{m['starts_in']}]",
            "callback_data": f"pick:{cat_idx}:{m_idx}",
        }])

    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append({"text": "< Prev", "callback_data": f"cat:{cat_idx}:{page - 1}"})
        nav.append({"text": f"{page + 1}/{total_pages}", "callback_data": "noop"})
        if page + 1 < total_pages:
            nav.append({"text": "Next >", "callback_data": f"cat:{cat_idx}:{page + 1}"})
        rows.append(nav)

    rows.append([
        {"text": "< Leagues", "callback_data": "back_cats"},
        {"text": "Refresh", "callback_data": f"cat:{cat_idx}:{page}"},
    ])
    return {"inline_keyboard": rows}


def build_match_panel(state: dict, game_id: str, force_events: bool = False) -> Tuple[str, dict, Optional[str], str]:
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie:
        headers["Cookie"] = cookie

    cache = state.get("matches_cache") or {}
    m_info = cache.get(str(game_id))
    if not m_info:
        return (
            "Match not found. Reload leagues.",
            categories_keyboard(state.get("categories") or {}, 0),
            None,
            "",
        )

    ev_id = str(m_info.get("events_id") or game_id)
    ev_json, ev_err = fetch_events_cached(ev_id, headers=headers, force=force_events)
    grouped = extract_all_markets(m_info, ev_json)
    total_markets = sum(len(v) for v in grouped.values())

    if not total_markets:
        err_note = f" ({ev_err})" if ev_err else ""
        return (
            f"{m_info['match_label']} | {m_info['league']}\nNo open odds{err_note}.",
            {"inline_keyboard": [[{"text": "< Leagues", "callback_data": "back_cats"}]]},
            None,
            "",
        )

    first_grp = next(iter(grouped.values()))
    first_odd = first_grp[0][1] if first_grp else 1.9
    state.setdefault("last_picks", {})[str(game_id)] = {"odd": first_odd}

    copy_block = build_copy_text(m_info, grouped)
    state.setdefault("copy_cache", {})[str(game_id)] = copy_block

    text = (
        f"{m_info['match_label']}  |  {m_info['league']}  |  {total_markets} MKT\n"
        f"```text\n{copy_block}\n```"
    )
    kb = {
        "inline_keyboard": [
            [
                {"text": "Copy", "callback_data": f"copy:{game_id}"},
                {"text": "Re-Fetch", "callback_data": f"repick:{game_id}"},
            ],
            [
                {"text": "Win", "callback_data": f"br:win:{game_id}"},
                {"text": "Loss", "callback_data": f"br:loss:{game_id}"},
            ],
            [{"text": "< Leagues", "callback_data": "back_cats"}],
        ]
    }
    return text, kb, "Markdown", copy_block


def handle_callback(state: dict, cb: dict) -> None:
    cb_id = str(cb.get("id") or "")
    data_str = str(cb.get("data") or "")
    msg_obj = cb.get("message") or {}
    chat_id = str(((msg_obj.get("chat") or {}).get("id")) or DEFAULT_CHAT_ID)
    message_id = msg_obj.get("message_id")

    if data_str == "noop":
        tg_answer_callback(cb_id, "")
        return

    try:
        if data_str in ("back_cats", "refresh_cats"):
            cats, err = refresh_categories_catalog(state)
            tg_answer_callback(cb_id, "Updated")
            txt = f"FIFA LEAGUES  ({len(cats)})" + (f"  |  {err}" if err else "")
            kb = categories_keyboard(cats, 0)
            if message_id and tg_edit_message(chat_id, int(message_id), txt, reply_markup=kb):
                return
            tg_send(txt, chat_id=chat_id, reply_markup=kb)

        elif data_str.startswith("catpage:"):
            page = int(data_str.split(":", 1)[1])
            cats = state.get("categories") or {}
            tg_answer_callback(cb_id, f"Page {page + 1}")
            txt = f"FIFA LEAGUES  ({len(cats)})"
            kb = categories_keyboard(cats, page)
            if message_id and tg_edit_message(chat_id, int(message_id), txt, reply_markup=kb):
                return
            tg_send(txt, chat_id=chat_id, reply_markup=kb)

        elif data_str.startswith("cat:"):
            parts = data_str.split(":")
            cat_idx = int(parts[1])
            page = int(parts[2]) if len(parts) > 2 else 0
            cats = state.get("categories") or {}
            cat_names = list(cats.keys())
            if 0 <= cat_idx < len(cat_names):
                cname = cat_names[cat_idx]
                tg_answer_callback(cb_id, cname[:40])
                txt = f"{cname}  ({len(cats[cname])})"
                kb = matches_keyboard(cat_idx, cats[cname], page)
                if message_id and tg_edit_message(chat_id, int(message_id), txt, reply_markup=kb):
                    return
                tg_send(txt, chat_id=chat_id, reply_markup=kb)

        elif data_str.startswith("pick:"):
            _, cat_idx_s, m_idx_s = data_str.split(":", 2)
            cat_idx, m_idx = int(cat_idx_s), int(m_idx_s)
            cats = state.get("categories") or {}
            cat_names = list(cats.keys())
            if 0 <= cat_idx < len(cat_names):
                mlist = cats[cat_names[cat_idx]]
                if 0 <= m_idx < len(mlist):
                    gid = str(mlist[m_idx]["game_id"])
                    tg_answer_callback(cb_id, "Copied")
                    txt_out, kb_out, pm, copy_block = build_match_panel(state, gid, force_events=False)
                    if message_id and tg_edit_message(chat_id, int(message_id), txt_out, reply_markup=kb_out, parse_mode=pm):
                        if copy_block:
                            tg_send(f"```text\n{copy_block}\n```", chat_id=chat_id, parse_mode="Markdown")
                        return
                    tg_send(txt_out, chat_id=chat_id, reply_markup=kb_out, parse_mode=pm)

        elif data_str.startswith("copy:"):
            gid = data_str.split(":", 1)[1]
            copy_txt = (state.get("copy_cache") or {}).get(gid)
            if not copy_txt:
                _, _, _, copy_txt = build_match_panel(state, gid, force_events=False)
            tg_answer_callback(cb_id, "Copied")
            if copy_txt:
                tg_send(f"```text\n{copy_txt}\n```", chat_id=chat_id, parse_mode="Markdown")

        elif data_str.startswith("repick:"):
            gid = data_str.split(":", 1)[1]
            tg_answer_callback(cb_id, "Synced")
            txt_out, kb_out, pm, _ = build_match_panel(state, gid, force_events=True)
            if message_id and tg_edit_message(chat_id, int(message_id), txt_out, reply_markup=kb_out, parse_mode=pm):
                return
            tg_send(txt_out, chat_id=chat_id, reply_markup=kb_out, parse_mode=pm)

        elif data_str.startswith("br:"):
            _, outcome, gid = data_str.split(":", 2)
            pick = (state.get("last_picks") or {}).get(gid) or {}
            odd = float(pick.get("odd") or 1.9)
            br = BankrollState.from_dict(state.get("bankroll"))
            delta = br.settle(outcome == "win", odd=odd)
            state["bankroll"] = br.to_dict()
            tg_answer_callback(cb_id, "Saved")
            txt = f"BALANCE: {br.units:+.2f}u  ({delta:+.2f}u)\nW: {br.wins}  |  L: {br.losses}"
            if message_id and tg_edit_message(chat_id, int(message_id), txt, reply_markup=MAIN_KEYBOARD):
                return
            tg_send(txt, chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
    except Exception as exc:
        tg_answer_callback(cb_id, "Error")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] CB error: {exc}")


def process_updates(state: dict) -> None:
    offset = int(state.get("tg_offset") or 0)
    res = tg_api_call("getUpdates", {"offset": offset, "timeout": 15}, timeout=20.0)
    if not isinstance(res, dict) or not res.get("ok"):
        return

    for upd in res.get("result") or []:
        uid = int(upd.get("update_id") or 0)
        state["tg_offset"] = uid + 1

        cb = upd.get("callback_query")
        if isinstance(cb, dict):
            handle_callback(state, cb)
            continue

        msg = upd.get("message") or upd.get("channel_post") or {}
        txt = str(msg.get("text") or "").strip()
        chat_id = str((msg.get("chat") or {}).get("id") or DEFAULT_CHAT_ID)
        if not txt:
            continue

        if txt in ("/start", "/menu", BTN_CATEGORIES, BTN_REFRESH):
            cats, err = refresh_categories_catalog(state)
            body = f"FIFA LEAGUES  ({len(cats)})" + (f"\n{err}" if err else "")
            tg_send(body, chat_id=chat_id, reply_markup=categories_keyboard(cats, 0))
        elif txt == BTN_BANKROLL:
            br = BankrollState.from_dict(state.get("bankroll"))
            tg_send(
                f"BALANCE: {br.units:+.2f}u\nW: {br.wins}  |  L: {br.losses}",
                chat_id=chat_id,
                reply_markup=MAIN_KEYBOARD,
            )


def main() -> None:
    state = load_json(STATE_FILE, {
        "bankroll": BankrollState().to_dict(),
        "last_picks": {},
        "copy_cache": {},
    })
    tg_api_call("deleteWebhook", {"drop_pending_updates": False}, timeout=6.0)
    refresh_categories_catalog(state)
    save_json(STATE_FILE, state)

    while True:
        try:
            process_updates(state)
            save_json(STATE_FILE, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Loop error: {exc}")
            time.sleep(1.0)


if __name__ == "__main__":
    main()
