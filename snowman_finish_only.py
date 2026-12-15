import json
import os
import random
import time
from dataclasses import dataclass, field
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

STATE_FILE = "islamov2_silent_acca_state.json"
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

BTN_BUILD_ACCA = "🧩 بناء تراكمي الآن"
BTN_MONITOR = "👁️ مراقبة التراكميات"
BTN_STATS = "📊 الرصيد والإحصائيات"
BTN_SETTINGS = "⚙️ الإعدادات"

MAIN_KEYBOARD = {
    "keyboard": [
        [{"text": BTN_BUILD_ACCA}, {"text": BTN_MONITOR}],
        [{"text": BTN_STATS}, {"text": BTN_SETTINGS}],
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
    consecutive_losses: int = 0
    cooldown_matches_left: int = 0
    stop_loss: float = -10.0
    take_profit: float = 5.0
    stake_per_match: float = 1.0

    def can_trade(self) -> Tuple[bool, str]:
        if self.units <= self.stop_loss:
            return False, f"Stop-Loss ({self.units:+.2f}u <= {self.stop_loss:+.2f}u)"
        if self.units >= self.take_profit:
            return False, f"Take-Profit ({self.units:+.2f}u >= {self.take_profit:+.2f}u)"
        if self.cooldown_matches_left > 0:
            return False, f"Cooldown ({self.cooldown_matches_left} متبقي)"
        return True, "نشط"

    def settle(self, won: bool) -> None:
        if won:
            self.units += self.stake_per_match
            self.wins += 1
            self.consecutive_losses = 0
        else:
            self.units -= self.stake_per_match
            self.losses += 1
            self.consecutive_losses += 1
            if self.consecutive_losses >= 2:
                self.cooldown_matches_left = 2
                self.consecutive_losses = 0

    def reset_session(self) -> None:
        self.units = 0.0
        self.wins = 0
        self.losses = 0
        self.consecutive_losses = 0
        self.cooldown_matches_left = 0

    def to_dict(self) -> dict:
        return {
            "units": self.units,
            "wins": self.wins,
            "losses": self.losses,
            "consecutive_losses": self.consecutive_losses,
            "cooldown_matches_left": self.cooldown_matches_left,
            "stop_loss": self.stop_loss,
            "take_profit": self.take_profit,
            "stake_per_match": self.stake_per_match,
        }

    @classmethod
    def from_dict(cls, d: dict | None) -> "BankrollState":
        d = d or {}
        return cls(
            units=float(d.get("units", 0.0)),
            wins=int(d.get("wins", 0)),
            losses=int(d.get("losses", 0)),
            consecutive_losses=int(d.get("consecutive_losses", 0)),
            cooldown_matches_left=int(d.get("cooldown_matches_left", 0)),
            stop_loss=float(d.get("stop_loss", -10.0)),
            take_profit=float(d.get("take_profit", 5.0)),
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
        "1x2_1": ("1x2", "Match Winner - Team 1", j(2.10)),
        "1x2_x": ("1x2", "Match Winner - Draw", j(3.80)),
        "1x2_2": ("1x2", "Match Winner - Team 2", j(2.65)),
        "dc_1x": ("Double Chance", "Double Chance 1X", j(1.40)),
        "dc_12": ("Double Chance", "Double Chance 12", j(1.28)),
        "dc_x2": ("Double Chance", "Double Chance X2", j(1.55)),
        "btts_1_y": ("BTTS", "Both 1+ Goals - Yes", j(1.32)),
        "btts_2_y": ("BTTS", "Both 2+ Goals - Yes", j(2.15)),
        "btts_6_y": ("BTTS", "Both 6+ Goals - Yes", j(5.20)),
        "btts_7_y": ("BTTS", "Both 7+ Goals - Yes", j(7.60)),
        "hcp_1_m15": ("Handicap", "Team 1 Handicap -1.5", j(2.45)),
        "hcp_2_m15": ("Handicap", "Team 2 Handicap -1.5", j(3.10)),
        "it1_o15": ("IT1", "Team 1 Over 1.5", j(1.50)),
        "it1_o25": ("IT1", "Team 1 Over 2.5", j(2.35)),
        "it1_o60": ("IT1", "Team 1 >= 6 Goals", j(4.90)),
        "it2_o15": ("IT2", "Team 2 Over 1.5", j(1.62)),
        "it2_o25": ("IT2", "Team 2 Over 2.5", j(2.65)),
        "it2_o60": ("IT2", "Team 2 >= 6 Goals", j(5.50)),
        "tot_o25": ("Total", "Total Over 2.5", j(1.48)),
        "tot_o35": ("Total", "Total Over 3.5", j(1.88)),
        "tot_o45": ("Total", "Total Over 4.5", j(2.45)),
        "tot_o55": ("Total", "Total Over 5.5", j(3.30)),
        "tot_o65": ("Total", "Total Over 6.5", j(1.65)),
        "tot_o75": ("Total", "Total Over 7.5", j(2.10)),
        "tot_o135": ("Total", "Total Over 13.5", j(1.96)),
        "tot_o145": ("Total", "Total Over 14.5", j(2.08)),
        "woh_1": ("Wins One Half", "Team 1 Wins One Half", j(1.45)),
        "woh_2": ("Wins One Half", "Team 2 Wins One Half", j(1.58)),
        "wbh_1": ("Wins Both Halves", "Team 1 Wins Both Halves", j(4.40)),
        "wbh_2": ("Wins Both Halves", "Team 2 Wins Both Halves", j(5.60)),
        "hm_1_1": ("Half-Match", "Half-Match P1/P1", j(3.10)),
        "h1_1x2_1": ("Half1 Full", "H1 Winner - Team 1", j(2.45)),
        "h1_1x2_2": ("Half1 Full", "H1 Winner - Team 2", j(2.95)),
        "h1_tot_o15": ("Half1 Full", "H1 Over 1.5", j(2.05)),
        "h1_btts_y": ("Half1 Full", "H1 BTTS Yes", j(2.75)),
        "h2_1x2_1": ("Half2 Full", "H2 Winner - Team 1", j(2.40)),
        "h2_1x2_2": ("Half2 Full", "H2 Winner - Team 2", j(2.85)),
        "h2_tot_o15": ("Half2 Full", "H2 Over 1.5", j(1.92)),
        "h2_btts_y": ("Half2 Full", "H2 BTTS Yes", j(2.55)),
        "et_3": ("Exact Total", "Exact Total 3 Goals", j(4.50)),
        "et_4": ("Exact Total", "Exact Total 4 Goals", j(4.80)),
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
            markets["1x2_1"] = ("1x2", "Match Winner - Team 1", odd)
        elif t == 2:
            markets["1x2_x"] = ("1x2", "Match Winner - Draw", odd)
        elif t == 3:
            markets["1x2_2"] = ("1x2", "Match Winner - Team 2", odd)
        elif t == 4:
            markets["dc_1x"] = ("Double Chance", "Double Chance 1X", odd)
        elif t == 5:
            markets["dc_12"] = ("Double Chance", "Double Chance 12", odd)
        elif t == 6:
            markets["dc_x2"] = ("Double Chance", "Double Chance X2", odd)
        elif t == 7 and p == -1.5:
            markets["hcp_1_m15"] = ("Handicap", "Team 1 Handicap -1.5", odd)
        elif t == 8 and p == -1.5:
            markets["hcp_2_m15"] = ("Handicap", "Team 2 Handicap -1.5", odd)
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


def analyze_match(
    raw_markets: Dict[str, Tuple[str, str, float]],
    mode: str = "fifa_4x4",
    bankroll: Optional[BankrollState] = None,
) -> Tuple[Optional[MarketEntry], str]:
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
            p_true = min(0.95, fair_or("it1_o60", 0.18) * fair_or("it2_o60", 0.16) + 0.06)
        elif mid == "btts_7_y":
            p_true = min(0.95, fair_or("it1_o60", 0.14) * fair_or("it2_o60", 0.12) + 0.09)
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
        "1x2_1": ["dc_1x", "dc_12", "hcp_1_m15", "woh_1", "wbh_1", "hm_1_1"],
        "1x2_2": ["dc_12", "dc_x2", "hcp_2_m15", "woh_2", "wbh_2"],
        "tot_o25": ["tot_o35", "tot_o45", "tot_o55", "btts_1_y", "btts_2_y", "h1_tot_o15", "h2_tot_o15"],
        "tot_o35": ["tot_o45", "tot_o55", "btts_2_y", "btts_6_y", "h1_tot_o15", "h2_tot_o15"],
        "tot_o65": ["tot_o75", "btts_2_y", "btts_6_y", "h1_tot_o15", "h2_tot_o15"],
        "btts_1_y": ["btts_2_y", "tot_o25", "tot_o35", "h1_btts_y", "h2_btts_y", "et_3"],
        "btts_2_y": ["btts_6_y", "tot_o35", "tot_o45", "h1_btts_y", "h2_btts_y", "et_4"],
        "it1_o15": ["it1_o25", "it1_o60", "btts_1_y", "1x2_1", "woh_1", "h1_1x2_1"],
        "it2_o15": ["it2_o25", "it2_o60", "btts_1_y", "1x2_2", "woh_2", "h1_1x2_2"],
    }
    rev_links: Dict[str, int] = {k: 0 for k in entries}
    for src, targets in linkage_map.items():
        if src in rev_links:
            rev_links[src] += len([t for t in targets if t in entries])
        for t in targets:
            if t in rev_links:
                rev_links[t] += 1

    can_trade, br_note = bankroll.can_trade() if bankroll else (True, "نشط")
    eligible: List[MarketEntry] = []
    for mid, e in entries.items():
        e.linked_count = rev_links.get(mid, 0)
        e.max_lose = bucket_max_lose(e.odd)
        if e.odd >= 1.60 and e.ev > 0.0 and e.linked_count >= 5 and (e.overround <= 1.22 or e.ev >= 0.20):
            e.score = e.ev * (1.0 / e.max_lose)
            e.reason = f"EV={e.ev*100:+.1f}% | P_True={e.p_true:.1%}"
            eligible.append(e)

    if not can_trade:
        return None, f"متوقف: {br_note}"
    if not eligible:
        return None, "لا يوجد خيار مؤهل"
    eligible.sort(key=lambda x: x.score, reverse=True)
    return eligible[0], br_note


def store_fifa_matches_silently(state: dict) -> int:
    """
    يسحب المباريات ويخزنها بصمت دون إرسال رسائل للمباريات الفردية.
    """
    feed_url = f"{BASE_URL}{FIFA_FEED_PATH}"
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie:
        headers["Cookie"] = cookie

    data = http_get_json(feed_url, headers=headers)
    raw_list = data.get("Value") if isinstance(data, dict) and isinstance(data.get("Value"), list) else []

    bankroll = BankrollState.from_dict(state.get("bankroll"))
    seen_ids: set[str] = set(state.get("seen_ids") or [])
    stored_picks: List[dict] = list(state.get("stored_picks") or [])
    added = 0

    for g in raw_list:
        if not is_not_started_match(g):
            continue
        gid = str(g["I"])
        if gid in seen_ids:
            continue

        ev_id = get_events_game_id(g)
        ev_json = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=ev_id)}", headers=headers)
        time.sleep(0.1)

        opp1 = str(g.get("O1") or g.get("O1E") or "Team 1").strip()
        opp2 = str(g.get("O2") or g.get("O2E") or "Team 2").strip()
        league = str(g.get("L") or g.get("LE") or "FIFA").strip()
        mode = "fifa_3x3" if "3x3" in league.lower() else "football"

        best, _ = analyze_match(extract_live_markets(g, ev_json), mode=mode, bankroll=bankroll)
        seen_ids.add(gid)

        if best:
            pick_id = len(stored_picks) + 1
            stored_picks.append({
                "id": pick_id,
                "game_id": gid,
                "league": league,
                "match": f"{opp1} vs {opp2}",
                "market": best.name,
                "odd": round(best.odd, 2),
                "ev": round(best.ev, 4),
                "used": False,
            })
            added += 1

    state["seen_ids"] = list(seen_ids)[-1000:]
    state["stored_picks"] = stored_picks[-300:]
    return added


def format_acca_message(acca: dict) -> str:
    status_icon = {
        "PENDING": "⏳ قيد المتابعة",
        "WON": "✅ فاز بالكامل",
        "LOST": "❌ خسر",
    }.get(str(acca.get("status") or "PENDING"), "⏳ قيد المتابعة")

    lines = [
        f"🧩 تراكمي #{acca['id']} — {status_icon}",
        f"📈 إجمالي Odd: {float(acca['total_odd']):.2f}",
        "",
    ]
    for idx, leg in enumerate(acca.get("legs") or [], start=1):
        st = leg.get("status") or "PENDING"
        icon = "⏳" if st == "PENDING" else ("✅" if st == "WON" else "❌")
        lines.append(f"{idx}. {icon} {leg['match']} | {leg['market']} @ {float(leg['odd']):.2f}")
    return "\n".join(lines)


def acca_inline_keyboard(acca: dict) -> dict:
    acca_id = acca["id"]
    rows = []
    leg_btns = []
    for idx, leg in enumerate(acca.get("legs") or [], start=1):
        leg_btns.append({"text": f"✅ {idx}", "callback_data": f"leg:{acca_id}:{idx}:win"})
        leg_btns.append({"text": f"❌ {idx}", "callback_data": f"leg:{acca_id}:{idx}:loss"})
    for i in range(0, len(leg_btns), 4):
        rows.append(leg_btns[i:i + 4])
    rows.append([
        {"text": "👁️ مراقبة التراكمي", "callback_data": f"mon:{acca_id}"},
        {"text": "✅ فاز الكل", "callback_data": f"acca:{acca_id}:win"},
        {"text": "❌ خسر الكل", "callback_data": f"acca:{acca_id}:loss"},
    ])
    return {"inline_keyboard": rows}


def build_accumulators_when_ready(state: dict, chat_id: str | None = None) -> int:
    acca_size = int(state.get("acca_size") or 3)
    stored_picks: List[dict] = list(state.get("stored_picks") or [])
    accumulators: List[dict] = list(state.get("accumulators") or [])

    available = [p for p in stored_picks if not p.get("used")]
    created = 0

    while len(available) >= acca_size:
        batch = available[:acca_size]
        available = available[acca_size:]
        total_odd = 1.0
        legs = []
        for item in batch:
            item["used"] = True
            total_odd *= float(item["odd"])
            legs.append({
                "match": item["match"],
                "market": item["market"],
                "odd": float(item["odd"]),
                "status": "PENDING",
            })

        acca_id = len(accumulators) + 1
        acca = {
            "id": acca_id,
            "total_odd": round(total_odd, 2),
            "status": "PENDING",
            "settled_bankroll": False,
            "legs": legs,
        }
        accumulators.append(acca)
        created += 1

        tg_send(
            format_acca_message(acca),
            chat_id=chat_id,
            reply_markup=acca_inline_keyboard(acca),
        )

    state["stored_picks"] = stored_picks[-300:]
    state["accumulators"] = accumulators[-150:]
    return created


def recalculate_acca_status(acca: dict, bankroll: BankrollState) -> None:
    legs = acca.get("legs") or []
    statuses = [str(l.get("status") or "PENDING") for l in legs]

    new_status = "PENDING"
    if any(s == "LOST" for s in statuses):
        new_status = "LOST"
    elif len(statuses) > 0 and all(s == "WON" for s in statuses):
        new_status = "WON"

    prev_status = str(acca.get("status") or "PENDING")
    acca["status"] = new_status

    if not acca.get("settled_bankroll") and new_status in ("WON", "LOST"):
        bankroll.settle(new_status == "WON")
        acca["settled_bankroll"] = True
    elif prev_status in ("WON", "LOST") and new_status == "PENDING":
        # تراجع عن تسوية سابقة إذا عُدلت مباراة إلى PENDING
        if prev_status == "WON":
            bankroll.units -= bankroll.stake_per_match
            bankroll.wins = max(0, bankroll.wins - 1)
        elif prev_status == "LOST":
            bankroll.units += bankroll.stake_per_match
            bankroll.losses = max(0, bankroll.losses - 1)
        acca["settled_bankroll"] = False


def send_monitor_summary(state: dict, chat_id: str | None = None, acca_id: str | None = None) -> None:
    accumulators: List[dict] = list(state.get("accumulators") or [])
    if not accumulators:
        tg_send("لا توجد تراكميات منشأة حتى الآن.", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
        return

    if acca_id is not None:
        target = next((a for a in accumulators if str(a.get("id")) == str(acca_id)), None)
        if target:
            tg_send(format_acca_message(target), chat_id=chat_id, reply_markup=acca_inline_keyboard(target))
            return

    latest_list = list(reversed(accumulators))[:5]
    for acca in latest_list:
        tg_send(format_acca_message(acca), chat_id=chat_id, reply_markup=acca_inline_keyboard(acca))


def format_stats_message(state: dict) -> str:
    br = BankrollState.from_dict(state.get("bankroll"))
    can_t, note = br.can_trade()
    stored_unused = len([p for p in (state.get("stored_picks") or []) if not p.get("used")])
    accas = list(state.get("accumulators") or [])
    won_c = len([a for a in accas if a.get("status") == "WON"])
    lost_c = len([a for a in accas if a.get("status") == "LOST"])
    pend_c = len([a for a in accas if (a.get("status") or "PENDING") == "PENDING"])

    return (
        f"📊 إحصائيات @ISLAMOV2BOT (FIFA 85)\n"
        f"💰 الرصيد: {br.units:+.2f}u ({note})\n"
        f"🚦 الحالة: {'نشط' if can_t else 'متوقف'}\n"
        f"🧩 التراكميات: {len(accas)} (✅ {won_c} | ❌ {lost_c} | ⏳ {pend_c})\n"
        f"🗄️ مباريات مخزنة بانتظار التراكمي: {stored_unused}"
    )


def settings_keyboard(acca_size: int) -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": f"{'✅ ' if acca_size == 2 else ''}تراكمي 2", "callback_data": "cfg:size:2"},
                {"text": f"{'✅ ' if acca_size == 3 else ''}تراكمي 3", "callback_data": "cfg:size:3"},
                {"text": f"{'✅ ' if acca_size == 4 else ''}تراكمي 4", "callback_data": "cfg:size:4"},
            ],
            [
                {"text": "🔄 تصفير الجلسة", "callback_data": "cfg:reset"},
            ],
        ]
    }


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
            br = BankrollState.from_dict(state.get("bankroll"))

            if data_str.startswith("leg:"):
                _, acca_id_s, leg_idx_s, outcome = data_str.split(":", 3)
                leg_idx = int(leg_idx_s) - 1
                target_acca = None
                for a in reversed(state.get("accumulators") or []):
                    if str(a.get("id")) == acca_id_s:
                        target_acca = a
                        break
                if target_acca and 0 <= leg_idx < len(target_acca.get("legs") or []):
                    target_acca["legs"][leg_idx]["status"] = "WON" if outcome == "win" else "LOST"
                    recalculate_acca_status(target_acca, br)
                    state["bankroll"] = br.to_dict()
                    tg_answer_callback(cb_id, "تم تحديث حالة المباراة")
                    tg_send(
                        format_acca_message(target_acca),
                        chat_id=chat_id,
                        reply_markup=acca_inline_keyboard(target_acca),
                    )

            elif data_str.startswith("acca:"):
                _, acca_id_s, outcome = data_str.split(":", 2)
                won = outcome == "win"
                target_acca = None
                for a in reversed(state.get("accumulators") or []):
                    if str(a.get("id")) == acca_id_s:
                        target_acca = a
                        break
                if target_acca:
                    for leg in target_acca.get("legs") or []:
                        leg["status"] = "WON" if won else "LOST"
                    recalculate_acca_status(target_acca, br)
                    state["bankroll"] = br.to_dict()
                    tg_answer_callback(cb_id, "تم تسجيل النتيجة")
                    tg_send(
                        f"{format_acca_message(target_acca)}\n💰 الرصيد الحالي: {br.units:+.2f}u",
                        chat_id=chat_id,
                        reply_markup=acca_inline_keyboard(target_acca),
                    )

            elif data_str.startswith("mon:"):
                acca_id_s = data_str.split(":", 1)[1]
                tg_answer_callback(cb_id, "تحديث حالة المراقبة")
                send_monitor_summary(state, chat_id=chat_id, acca_id=acca_id_s)

            elif data_str.startswith("cfg:size:"):
                new_size = int(data_str.split(":", 2)[2])
                state["acca_size"] = new_size
                tg_answer_callback(cb_id, f"تم ضبط التراكمي على {new_size}")
                tg_send(f"⚙️ تم ضبط حجم التراكمي على {new_size} مباريات.", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)

            elif data_str == "cfg:reset":
                br.reset_session()
                state["bankroll"] = br.to_dict()
                state["seen_ids"] = []
                state["stored_picks"] = []
                tg_answer_callback(cb_id, "تم تصفير الجلسة")
                tg_send("🔄 تم تصفير الرصيد والمباريات المخزنة.", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)

            continue

        msg = upd.get("message") or upd.get("channel_post") or {}
        txt = str(msg.get("text") or "").strip()
        chat_id = str((msg.get("chat") or {}).get("id") or DEFAULT_CHAT_ID)
        if not txt:
            continue

        if txt in ("/start", "/menu", BTN_STATS):
            tg_send(format_stats_message(state), chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
        elif txt == BTN_BUILD_ACCA:
            store_fifa_matches_silently(state)
            created = build_accumulators_when_ready(state, chat_id=chat_id)
            tg_send(
                f"🧩 تم إنشاء {created} تراكمي جديد." if created else "🗄️ المباريات تُخزّن بصمت، وبانتظار اكتمال العدد المطلوب للتراكمي.",
                chat_id=chat_id,
                reply_markup=MAIN_KEYBOARD,
            )
        elif txt == BTN_MONITOR:
            send_monitor_summary(state, chat_id=chat_id)
        elif txt == BTN_SETTINGS:
            acca_size = int(state.get("acca_size") or 3)
            tg_send("⚙️ إعدادات التراكمي والجلسة:", chat_id=chat_id, reply_markup=settings_keyboard(acca_size))


def main() -> None:
    state = load_json(STATE_FILE, {
        "acca_size": 3,
        "bankroll": BankrollState().to_dict(),
    })
    tg_api_call("deleteWebhook", {"drop_pending_updates": False})

    while True:
        try:
            process_updates(state)
            store_fifa_matches_silently(state)
            build_accumulators_when_ready(state, chat_id=DEFAULT_CHAT_ID)
            save_json(STATE_FILE, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
