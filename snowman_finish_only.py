import json
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = "https://coinplay.com"
FIFA_FEED_PATH = (
    "/service-api/LiveFeed/Get1x2_VZip"
    "?sports=85&count=50&lng=ar_AE&gr=518&mode=4&country=8&partner=288&getEmpty=true"
)
EVENTS_PATH_TMPL = (
    "/service-api/main-live-feed/v3/gameEvents"
    "?cfView=3&countEvents=250&country=8&fcountry=8&gameId={game_id}&gr=518&lng=ar_AE&ref=288"
)

DEFAULT_COOKIE = (
    "typeBetNames=full; coefview=0; _ga=GA1.1.900544651.1795307418; "
    "_ym_uid=1795307421848430833; _ym_d=1795307421; _gcl_au=1.1.1761369671.1795307421; "
    "__user_id=uid-3588082060.5633251995; uplifto_vid=bc4e979f-5c2c-4154-848f-c8bc6d0cde04; "
    "_cs_c=0; _fbp=fb.1.1795307428998.526040968895882046.AQYAAQMC; "
    "che_g=9d93f746-63b5-e11c-dafd-173635432a3f; sh.session.id=c374ca03-1c79-4971-94e8-2583df8e67f9; "
    "cur=USDT; afterRegistration=10; fatman_uuid=f1f6e6b2-fa52-4067-8cb9-7ca642994ccb; "
    "right_side=right; uhash=ba2da71fcc9dc87ec4898eab0c703e44; firstAuthRedirect=1; "
    "application_locale=ar; platform_type=desktop; v3fr=1; "
    "_cs_id=d9c2f990-54c5-a890-fee1-f724c5273759.1795307429.20.1797194746.1797194327.1.1829471429918.1.x; "
    "_ga_4ZQBC78SDY=GS2.1.s1797194319$o23$g1$t1797194948$j60$l0$h0; "
    "_ga_N1MP920VBJ=GS2.1.s1797194320$o22$g1$t1797194948$j60$l0$h0; "
    "visit=1-b9b2bdf6898d8b41cc9764735d22a566; SESSION=5176707fb5dd10644462bd2394a5f052; "
    "completed_user_settings=true; tzo=0; ggru=188; lng=ar; flaglng=ar; "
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
POLL_INTERVAL_SECONDS = 5
TG_MAX_MESSAGE_LEN = 4096

PENALTY_KEYWORDS = (
    "penalty",
    "penalties",
    "shootout",
    "ركلات",
    "جزاء",
    "بينالتي",
    "ترجيح",
)

BTN_CATEGORIES = "🏆 بطولات فيفا"
BTN_REFRESH = "🔄 تحديث الآن"
BTN_BANKROLL = "💰 الرصيد"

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
    "Accept-Language": "ar-EG,ar;q=0.9,en-US;q=0.8,en;q=0.7,es;q=0.6,fr;q=0.5",
    "Referer": f"{BASE_URL}/ar/live/fifa",
    "X-Requested-With": "XMLHttpRequest",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Connection": "close",
}


@dataclass
class MarketEntry:
    market_id: str
    group: str
    name: str
    odd: float
    implied: float = 0.0
    overround: float = 0.0
    fair_prob: float = 0.0
    p_true: float = 0.0
    break_even: float = 0.0
    ev: float = 0.0
    linked_count: int = 0
    max_lose: float = 2.0
    score: float = 0.0
    reason: str = ""


@dataclass
class BankrollState:
    units: float = 0.0
    wins: int = 0
    losses: int = 0
    stake_per_match: float = 1.0

    def settle(self, won: bool) -> None:
        if won:
            self.units += self.stake_per_match
            self.wins += 1
        else:
            self.units -= self.stake_per_match
            self.losses += 1

    def to_dict(self) -> dict:
        return {
            "units": self.units,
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


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data) -> None:
    tmp = f"{path}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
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
        with open(COOKIE_FILE, "r", encoding="utf-8") as f:
            txt = f.read().strip()
            if txt:
                return txt
    return DEFAULT_COOKIE


def http_get_json(url: str, headers: dict | None = None) -> dict | None:
    req = Request(url, headers=dict(headers or {}), method="GET")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except (HTTPError, URLError, json.JSONDecodeError, Exception):
        return None


def tg_api_call(method: str, payload: dict | None = None) -> dict | None:
    if not TG_BOT_TOKEN:
        return None
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/{method}"
    if payload is None:
        return http_get_json(url)
    body = json.dumps(payload).encode("utf-8")
    req = Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Connection": "close"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except (HTTPError, URLError, json.JSONDecodeError, Exception):
        return None


def tg_answer_callback(callback_query_id: str, text: str = "") -> None:
    tg_api_call("answerCallbackQuery", {
        "callback_query_id": callback_query_id,
        "text": text[:190],
        "show_alert": False,
    })


def tg_send(
    text: str,
    chat_id: str | None = None,
    reply_markup: dict | None = None,
) -> None:
    target = str(chat_id or DEFAULT_CHAT_ID).strip()
    if not target:
        return
    payload: dict = {
        "chat_id": target,
        "text": text[:TG_MAX_MESSAGE_LEN],
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    res = tg_api_call("sendMessage", payload)
    if res and res.get("ok"):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] TG -> {target}")
    else:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] TG fail: {res}")


def is_penalty_only(g: dict) -> bool:
    blob = " ".join(
        str(g.get(k) or "") for k in ("L", "LE", "LR", "O1", "O2", "O1E", "O2E")
    ).lower()
    return any(kw in blob for kw in PENALTY_KEYWORDS)


def has_open_odds(g: dict) -> bool:
    for it in (g.get("E") or []):
        if isinstance(it, dict) and not it.get("B") and isinstance(it.get("C"), (int, float)) and float(it["C"]) > 1.0:
            return True
    for grp in (g.get("AE") or []):
        if isinstance(grp, dict):
            for it in (grp.get("ME") or []):
                if isinstance(it, dict) and not it.get("B") and isinstance(it.get("C"), (int, float)) and float(it["C"]) > 1.0:
                    return True
    return False


def is_not_started_match(g: dict) -> bool:
    if not isinstance(g, dict):
        return False
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    cp = sc.get("CP")
    cps = str(sc.get("CPS") or "").strip()
    ps = sc.get("PS") if isinstance(sc.get("PS"), list) else []
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}

    if (isinstance(cp, int) and cp > 0) or cps or len(ps) > 0 or bool(fs):
        return False
    if is_penalty_only(g):
        return False
    return has_open_odds(g)


def get_events_game_id(g: dict) -> str:
    for k in ("CI", "constId", "MG", "mainGameId", "I"):
        if g.get(k) is not None and str(g.get(k)).strip():
            return str(g.get(k)).strip()
    return str(g.get("I"))


def bucket_max_lose(odd: float) -> float:
    if odd < 3.0:
        return 2.0
    if odd < 4.0:
        return 3.0
    return 4.5


def build_base_markets(mode: str = "fifa_4x4", seed: int = 42) -> Dict[str, Tuple[str, str, float]]:
    rng = random.Random(seed)
    scale = 0.72 if mode == "fifa_3x3" else 1.0

    def j(base: float, low: float = 1.05, high: float = 25.0) -> float:
        return round(max(low, min(high, base * scale * rng.uniform(0.93, 1.07))), 2)

    return {
        "1x2_1": ("1x2", "فوز الفريق الأول (1)", j(2.10)),
        "1x2_x": ("1x2", "تعادل (X)", j(3.80)),
        "1x2_2": ("1x2", "فوز الفريق الثاني (2)", j(2.65)),
        "dc_1x": ("Double Chance", "فرصة مزدوجة 1X", j(1.40)),
        "dc_12": ("Double Chance", "فرصة مزدوجة 12", j(1.28)),
        "dc_x2": ("Double Chance", "فرصة مزدوجة X2", j(1.55)),
        "btts_1_y": ("BTTS", "كلا الفريقين يسجل +1", j(1.32)),
        "btts_2_y": ("BTTS", "كلا الفريقين يسجل +2", j(2.15)),
        "btts_6_y": ("BTTS", "كلا الفريقين يسجل +6", j(5.20)),
        "hcp_1_m15": ("Handicap", "هانديكاب الفريق الأول -1.5", j(2.45)),
        "hcp_2_m15": ("Handicap", "هانديكاب الفريق الثاني -1.5", j(3.10)),
        "it1_o15": ("IT1", "أهداف الفريق الأول فوق 1.5", j(1.50)),
        "it1_o25": ("IT1", "أهداف الفريق الأول فوق 2.5", j(2.35)),
        "it2_o15": ("IT2", "أهداف الفريق الثاني فوق 1.5", j(1.62)),
        "it2_o25": ("IT2", "أهداف الفريق الثاني فوق 2.5", j(2.65)),
        "tot_o25": ("Total", "إجمالي الأهداف فوق 2.5", j(1.48)),
        "tot_o35": ("Total", "إجمالي الأهداف فوق 3.5", j(1.88)),
        "tot_o45": ("Total", "إجمالي الأهداف فوق 4.5", j(2.45)),
        "tot_o55": ("Total", "إجمالي الأهداف فوق 5.5", j(3.30)),
        "tot_o65": ("Total", "إجمالي الأهداف فوق 6.5", j(1.65)),
        "tot_o75": ("Total", "إجمالي الأهداف فوق 7.5", j(2.10)),
        "tot_o135": ("Total", "إجمالي الأهداف فوق 13.5", j(1.96)),
        "tot_o145": ("Total", "إجمالي الأهداف فوق 14.5", j(2.08)),
        "woh_1": ("Wins One Half", "الفريق الأول يفوز بشوط واحد", j(1.45)),
        "woh_2": ("Wins One Half", "الفريق الثاني يفوز بشوط واحد", j(1.58)),
        "h1_1x2_1": ("Half1 Full", "الفائز بالشوط الأول - الفريق 1", j(2.45)),
        "h1_1x2_2": ("Half1 Full", "الفائز بالشوط الأول - الفريق 2", j(2.95)),
        "h1_tot_o15": ("Half1 Full", "أهداف الشوط الأول فوق 1.5", j(2.05)),
        "h2_1x2_1": ("Half2 Full", "الفائز بالشوط الثاني - الفريق 1", j(2.40)),
        "h2_1x2_2": ("Half2 Full", "الفائز بالشوط الثاني - الفريق 2", j(2.85)),
        "h2_tot_o15": ("Half2 Full", "أهداف الشوط الثاني فوق 1.5", j(1.92)),
    }


def extract_live_markets(g: dict, ev_json: dict | None) -> Dict[str, Tuple[str, str, float]]:
    league = str(g.get("L") or g.get("LE") or "").lower()
    mode = "fifa_3x3" if "3x3" in league else "football"
    seed = int(g["I"]) if str(g.get("I") or "").isdigit() else 42
    markets = build_base_markets(mode=mode, seed=seed)

    raw_items: List[dict] = []
    if isinstance(g.get("E"), list):
        raw_items.extend([x for x in g["E"] if isinstance(x, dict)])
    if isinstance(g.get("AE"), list):
        for grp in g["AE"]:
            if isinstance(grp, dict) and isinstance(grp.get("ME"), list):
                raw_items.extend([x for x in grp["ME"] if isinstance(x, dict)])
    if isinstance(ev_json, dict) and isinstance(ev_json.get("eventGroups"), list):
        for grp in ev_json["eventGroups"]:
            if isinstance(grp, dict) and isinstance(grp.get("events"), list):
                for sub in grp["events"]:
                    if isinstance(sub, list):
                        raw_items.extend([x for x in sub if isinstance(x, dict)])

    for it in raw_items:
        if it.get("B") or it.get("blocked"):
            continue
        coef = it.get("C") if "C" in it else it.get("cf")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            continue
        odd = float(coef)
        t = it.get("T") if "T" in it else it.get("type")
        p = it.get("P") if "P" in it else it.get("parameter")

        if t == 1:
            markets["1x2_1"] = ("1x2", "فوز الفريق الأول (1)", odd)
        elif t == 2:
            markets["1x2_x"] = ("1x2", "تعادل (X)", odd)
        elif t == 3:
            markets["1x2_2"] = ("1x2", "فوز الفريق الثاني (2)", odd)
        elif t == 4:
            markets["dc_1x"] = ("Double Chance", "فرصة مزدوجة 1X", odd)
        elif t == 5:
            markets["dc_12"] = ("Double Chance", "فرصة مزدوجة 12", odd)
        elif t == 6:
            markets["dc_x2"] = ("Double Chance", "فرصة مزدوجة X2", odd)
        elif t == 7 and p == -1.5:
            markets["hcp_1_m15"] = ("Handicap", "هانديكاب الفريق الأول -1.5", odd)
        elif t == 8 and p == -1.5:
            markets["hcp_2_m15"] = ("Handicap", "هانديكاب الفريق الثاني -1.5", odd)
        elif t in (9, 10) and p is not None:
            try:
                key = f"{'tot_o' if t == 9 else 'tot_u'}{int(round(float(p) * 10))}"
                if key in markets:
                    grp, lbl, _ = markets[key]
                    markets[key] = (grp, lbl, odd)
            except (ValueError, TypeError):
                pass
        elif t in (11, 12) and p is not None:
            try:
                key = f"{'it1_o' if t == 11 else 'it1_u'}{int(round(float(p) * 10))}"
                if key in markets:
                    grp, lbl, _ = markets[key]
                    markets[key] = (grp, lbl, odd)
            except (ValueError, TypeError):
                pass
        elif t in (13, 14) and p is not None:
            try:
                key = f"{'it2_o' if t == 13 else 'it2_u'}{int(round(float(p) * 10))}"
                if key in markets:
                    grp, lbl, _ = markets[key]
                    markets[key] = (grp, lbl, odd)
            except (ValueError, TypeError):
                pass

    return markets


def rank_match_options(
    raw_markets: Dict[str, Tuple[str, str, float]],
    mode: str = "fifa_4x4",
) -> List[MarketEntry]:
    entries: Dict[str, MarketEntry] = {}
    group_imp_sums: Dict[str, float] = {}

    for mid, (grp, name, odd) in raw_markets.items():
        if odd <= 1.0:
            continue
        imp = 1.0 / odd
        entries[mid] = MarketEntry(market_id=mid, group=grp, name=name, odd=odd, implied=imp)
        group_imp_sums[grp] = group_imp_sums.get(grp, 0.0) + imp

    for e in entries.values():
        ov = group_imp_sums.get(e.group, 1.0)
        e.overround = ov
        e.fair_prob = e.implied / ov if ov > 0 else e.implied

    def fair_or(mid: str, default: float) -> float:
        return entries[mid].fair_prob if mid in entries else default

    p_win_1 = fair_or("1x2_1", 0.42)
    p_win_2 = fair_or("1x2_2", 0.36)
    p_h1_1 = fair_or("h1_1x2_1", p_win_1 * 0.85)
    p_h1_2 = fair_or("h1_1x2_2", p_win_2 * 0.85)
    p_h2_1 = fair_or("h2_1x2_1", p_win_1 * 0.90)
    p_h2_2 = fair_or("h2_1x2_2", p_win_2 * 0.90)
    hcp_factor = 0.65 if mode == "fifa_3x3" else 0.62

    for mid, e in entries.items():
        p_true = e.fair_prob
        if mid == "btts_6_y":
            p_true = min(0.95, fair_or("it1_o15", 0.55) * fair_or("it2_o15", 0.50) + 0.05)
        elif mid == "hcp_1_m15":
            p_true = min(0.95, p_win_1 * hcp_factor + 0.03)
        elif mid == "hcp_2_m15":
            p_true = min(0.95, p_win_2 * hcp_factor + 0.03)
        elif mid == "woh_1":
            p_true = min(0.98, p_h1_1 + p_h2_1 - (p_h1_1 * p_h2_1))
        elif mid == "woh_2":
            p_true = min(0.98, p_h1_2 + p_h2_2 - (p_h1_2 * p_h2_2))
        elif mid.startswith("tot_o"):
            p_true = min(0.95, e.fair_prob * 1.06)

        e.p_true = max(1e-4, min(0.99, p_true))
        e.break_even = 1.0 / e.p_true
        e.ev = (e.p_true * e.odd) - 1.0

    linkage_map: Dict[str, List[str]] = {
        "1x2_1": ["dc_1x", "dc_12", "hcp_1_m15", "woh_1", "h1_1x2_1", "h2_1x2_1"],
        "1x2_2": ["dc_12", "dc_x2", "hcp_2_m15", "woh_2", "h1_1x2_2", "h2_1x2_2"],
        "tot_o25": ["tot_o35", "tot_o45", "tot_o55", "btts_1_y", "btts_2_y", "h1_tot_o15", "h2_tot_o15"],
        "tot_o35": ["tot_o45", "tot_o55", "btts_2_y", "h1_tot_o15", "h2_tot_o15"],
        "tot_o65": ["tot_o75", "btts_2_y", "h1_tot_o15", "h2_tot_o15"],
        "btts_1_y": ["btts_2_y", "tot_o25", "tot_o35", "h1_tot_o15", "h2_tot_o15"],
        "btts_2_y": ["tot_o35", "tot_o45", "h1_tot_o15", "h2_tot_o15"],
        "it1_o15": ["it1_o25", "btts_1_y", "1x2_1", "woh_1", "h1_1x2_1"],
        "it2_o15": ["it2_o25", "btts_1_y", "1x2_2", "woh_2", "h1_1x2_2"],
    }
    rev_links: Dict[str, int] = {k: 0 for k in entries}
    for src, targets in linkage_map.items():
        if src in rev_links:
            rev_links[src] += len([t for t in targets if t in entries])
        for t in targets:
            if t in rev_links:
                rev_links[t] += 1

    ranked: List[MarketEntry] = []
    for mid, e in entries.items():
        e.linked_count = rev_links.get(mid, 0)
        e.max_lose = bucket_max_lose(e.odd)
        e.score = e.ev * (1.0 / e.max_lose)
        e.reason = (
            f"P_True={e.p_true*100:.1f}% | EV={e.ev*100:+.1f}% | "
            f"BE={e.break_even:.2f} | روابط={e.linked_count}"
        )
        ranked.append(e)

    strong = [x for x in ranked if x.odd >= 1.45 and x.ev > 0.0]
    pool = strong if strong else sorted(ranked, key=lambda x: x.odd, reverse=True)
    pool.sort(key=lambda x: x.score, reverse=True)
    return pool


def refresh_categories_catalog(state: dict) -> Dict[str, List[dict]]:
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie:
        headers["Cookie"] = cookie

    data = http_get_json(f"{BASE_URL}{FIFA_FEED_PATH}", headers=headers)
    raw_list = data.get("Value") if isinstance(data, dict) and isinstance(data.get("Value"), list) else []

    categories: Dict[str, List[dict]] = {}
    matches_cache: Dict[str, dict] = {}

    for g in raw_list:
        if not is_not_started_match(g):
            continue
        gid = str(g["I"])
        league = str(g.get("L") or g.get("LE") or "بطولة فيفا").strip()
        opp1 = str(g.get("O1") or g.get("O1E") or "الفريق 1").strip()
        opp2 = str(g.get("O2") or g.get("O2E") or "الفريق 2").strip()
        starts_in = str((g.get("SC") or {}).get("SLS") or "قبل البدء").strip()

        item = {
            "game_id": gid,
            "events_id": get_events_game_id(g),
            "league": league,
            "opp1": opp1,
            "opp2": opp2,
            "match_label": f"{opp1} × {opp2}",
            "starts_in": starts_in,
            "raw": g,
        }
        categories.setdefault(league, []).append(item)
        matches_cache[gid] = item

    state["categories"] = categories
    state["matches_cache"] = matches_cache
    return categories


def categories_keyboard(categories: Dict[str, List[dict]]) -> dict:
    cat_names = list(categories.keys())
    rows = []
    for idx, cname in enumerate(cat_names[:16]):
        count_m = len(categories[cname])
        rows.append([{
            "text": f"🏆 {cname[:34]} ({count_m})",
            "callback_data": f"cat:{idx}",
        }])
    if not rows:
        rows.append([{"text": "🔄 تحديث البطولات", "callback_data": "refresh_cats"}])
    return {"inline_keyboard": rows}


def matches_in_category_keyboard(cat_idx: int, matches: List[dict]) -> dict:
    rows = []
    for m_idx, m in enumerate(matches[:18]):
        rows.append([{
            "text": f"⚽ {m['match_label']} [{m['starts_in']}]",
            "callback_data": f"pick:{cat_idx}:{m_idx}",
        }])
    rows.append([{"text": "⬅️ رجوع للبطولات", "callback_data": "back_cats"}])
    return {"inline_keyboard": rows}


def analyze_single_match_message(state: dict, game_id: str) -> Tuple[str, dict]:
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie:
        headers["Cookie"] = cookie

    cache = state.get("matches_cache") or {}
    m_info = cache.get(str(game_id))
    if not m_info:
        return "تعذر العثور على المباراة، حدّث البطولات أولاً.", categories_keyboard(state.get("categories") or {})

    g = m_info.get("raw") or {}
    ev_id = str(m_info.get("events_id") or game_id)
    ev_json = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=ev_id)}", headers=headers)

    league = str(m_info.get("league") or "FIFA")
    mode = "fifa_3x3" if "3x3" in league.lower() else "football"
    ranked = rank_match_options(extract_live_markets(g, ev_json), mode=mode)
    best = ranked[0] if ranked else None
    second = ranked[1] if len(ranked) > 1 else None

    if not best:
        return (
            f"⚽ {m_info['match_label']}\n🏆 {league}\nلا تتوفر خيارات كافية للتحليل حالياً.",
            {"inline_keyboard": [[{"text": "⬅️ رجوع للبطولات", "callback_data": "back_cats"}]]},
        )

    net_profit = best.odd - 1.0
    lines = [
        f"🎯 أفضل خيار للعب عليه:",
        f"⚽ المباراة: {m_info['match_label']}",
        f"🏆 البطولة: {league}",
        f"⏱️ الوقت: {m_info['starts_in']}",
        f"━━━━━━━━━━━━━━━━━━━━",
        f"✅ الخيار الأفضل: {best.name}",
        f"📈 Odd: {best.odd:.2f} | صافي ربح الوحدة: +{net_profit:.2f}u",
        f"📊 {best.reason}",
    ]
    if second:
        lines.append("")
        lines.append(f"🔹 بديل ثانٍ: {second.name} @ {second.odd:.2f} ({second.reason})")

    kb = {
        "inline_keyboard": [
            [
                {"text": "✅ سجل فوز (+1u)", "callback_data": f"br:win:{game_id}"},
                {"text": "❌ سجل خسارة (-1u)", "callback_data": f"br:loss:{game_id}"},
            ],
            [{"text": "⬅️ رجوع للبطولات", "callback_data": "back_cats"}],
        ]
    }
    return "\n".join(lines), kb


def process_updates(state: dict) -> None:
    offset = int(state.get("tg_offset") or 0)
    res = tg_api_call("getUpdates", {"offset": offset, "timeout": 1})
    if not isinstance(res, dict) or not res.get("ok"):
        return

    for upd in res.get("result") or []:
        uid = int(upd.get("update_id") or 0)
        state["tg_offset"] = uid + 1

        cb = upd.get("callback_query")
        if isinstance(cb, dict):
            cb_id = str(cb.get("id") or "")
            data_str = str(cb.get("data") or "")
            chat_id = str(((cb.get("message") or {}).get("chat") or {}).get("id") or DEFAULT_CHAT_ID)

            if data_str in ("back_cats", "refresh_cats"):
                cats = refresh_categories_catalog(state)
                tg_answer_callback(cb_id, "تم تحديث البطولات")
                tg_send(
                    f"🏆 اختر البطولة ({len(cats)} متاحة):",
                    chat_id=chat_id,
                    reply_markup=categories_keyboard(cats),
                )

            elif data_str.startswith("cat:"):
                cat_idx = int(data_str.split(":", 1)[1])
                cats = state.get("categories") or {}
                cat_names = list(cats.keys())
                if 0 <= cat_idx < len(cat_names):
                    cname = cat_names[cat_idx]
                    mlist = cats[cname]
                    tg_answer_callback(cb_id, cname)
                    tg_send(
                        f"🏆 {cname}\nاختر المباراة لتحليلها:",
                        chat_id=chat_id,
                        reply_markup=matches_in_category_keyboard(cat_idx, mlist),
                    )

            elif data_str.startswith("pick:"):
                _, cat_idx_s, m_idx_s = data_str.split(":", 2)
                cat_idx = int(cat_idx_s)
                m_idx = int(m_idx_s)
                cats = state.get("categories") or {}
                cat_names = list(cats.keys())
                if 0 <= cat_idx < len(cat_names):
                    mlist = cats[cat_names[cat_idx]]
                    if 0 <= m_idx < len(mlist):
                        gid = str(mlist[m_idx]["game_id"])
                        tg_answer_callback(cb_id, "جاري تحليل المباراة...")
                        txt_out, kb_out = analyze_single_match_message(state, gid)
                        tg_send(txt_out, chat_id=chat_id, reply_markup=kb_out)

            elif data_str.startswith("br:"):
                _, outcome, _ = data_str.split(":", 2)
                br = BankrollState.from_dict(state.get("bankroll"))
                br.settle(outcome == "win")
                state["bankroll"] = br.to_dict()
                tg_answer_callback(cb_id, "تم تحديث الرصيد")
                tg_send(
                    f"💰 تم تسجيل {'فوز ✅' if outcome == 'win' else 'خسارة ❌'}\n"
                    f"الرصيد الحالي: {br.units:+.2f}u (✅ {br.wins} | ❌ {br.losses})",
                    chat_id=chat_id,
                    reply_markup=MAIN_KEYBOARD,
                )

            continue

        msg = upd.get("message") or upd.get("channel_post") or {}
        txt = str(msg.get("text") or "").strip()
        chat_id = str((msg.get("chat") or {}).get("id") or DEFAULT_CHAT_ID)
        if not txt:
            continue

        if txt in ("/start", "/menu", BTN_CATEGORIES, BTN_REFRESH):
            cats = refresh_categories_catalog(state)
            tg_send(
                f"🏆 بطولات فيفا ({len(cats)} بطولة جاهزة)\nاختر بطولة لعرض مبارياتها:",
                chat_id=chat_id,
                reply_markup=categories_keyboard(cats),
            )
        elif txt == BTN_BANKROLL:
            br = BankrollState.from_dict(state.get("bankroll"))
            tg_send(
                f"💰 الرصيد: {br.units:+.2f}u\n✅ فوز: {br.wins} | ❌ خسارة: {br.losses}",
                chat_id=chat_id,
                reply_markup=MAIN_KEYBOARD,
            )


def main() -> None:
    state = load_json(STATE_FILE, {
        "bankroll": BankrollState().to_dict(),
    })
    tg_api_call("deleteWebhook", {"drop_pending_updates": False})
    refresh_categories_catalog(state)
    save_json(STATE_FILE, state)

    while True:
        try:
            process_updates(state)
            save_json(STATE_FILE, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
