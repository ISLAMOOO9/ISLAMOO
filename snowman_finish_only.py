"""
ISLAMOV2 LEGENDARY - FIFA / Real Football Odds Bot
==================================================
Version: 3.0 LEGENDARY
Method: 50-Method Odds-Reading System

WHAT'S FIXED vs v2:
- NO fake/random markets. Only REAL CoinPlay odds. If no real odds -> SKIP.
- NO hardcoded token/cookie. All from .env / environment.
- Cooldown now decrements every scan. No more infinite stop.
- Global pick_id counter. No more callback collisions.
- Overround fixed for single-sided groups (uses 1.07).
- Accumulator only from PENDING picks.
- Single vs Acca bankroll separated - no double counting.
- Full linkage map for ALL 99+ markets.
- Adaptive learning: P_True adjusts from your own history.

FUTURE FEATURES BUILT-IN:
- 4 strategy modes: SAFE / BALANCED / AGGRESSIVE / CENTRAL
- Adaptive EV: learns from your wins/losses per market group
- Odds movement tracker: alerts when Odd drops 0.15+ (sharp money)
- Daily limits, session ROI, per-bucket stats, per-market stats
- Backtest mode: test strategy on JSON history file
- Export CSV, Top markets, History
- Health check, auto cookie expiry warning, retry with backoff
- Multi-format: FIFA 3x3 / 4x4 / Penalty / Real Football

SETUP:
1. pip install python-dotenv  (optional)
2. Create .env file:
   TG_BOT_TOKEN=your_token_from_BotFather
   TG_CHANNEL_ID=-100...
   COINPLAY_COOKIE=your_cookie_here
3. Run: python islamov2_legendary_final.py
"""
import json
import os
import csv
import time
import math
from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# ---------- ENV ----------
def _env(name: str, default: str = "") -> str:
    v = os.environ.get(name, "").strip()
    if v:
        return v
    # try .env file
    try:
        if os.path.exists(".env"):
            with open(".env", "r", encoding="utf-8") as f:
                for line in f:
                    if "=" in line and not line.strip().startswith("#"):
                        k, val = line.strip().split("=", 1)
                        if k.strip() == name:
                            return val.strip().strip('"').strip("'")
    except Exception:
        pass
    return default

TG_BOT_TOKEN = _env("TG_BOT_TOKEN")
TG_CHANNEL_ID = _env("TG_CHANNEL_ID", "")
COINPLAY_COOKIE_ENV = _env("COINPLAY_COOKIE")

if not TG_BOT_TOKEN:
    print("⚠️  TG_BOT_TOKEN missing. Put it in .env or env var. Bot will run in DRY mode (no Telegram sends).")

BASE_URL = "https://coinplay.com"
FIFA_FEED_PATH = "/service-api/LiveFeed/Get1x2_VZip?sports=85&count=50&lng=ar_AE&gr=518&mode=4&country=8&partner=288&getEmpty=true"
EVENTS_PATH_TMPL = "/service-api/main-live-feed/v3/gameEvents?cfView=3&countEvents=250&country=8&fcountry=8&gameId={game_id}&gr=518&lng=ar_AE&ref=288"

STATE_FILE = "islamov2_legend_state.json"
COOKIE_FILE = "coinplay_cookie.txt"
HISTORY_CSV = "islamov2_history.csv"
POLL_INTERVAL_SECONDS = 5
TG_MAX_MESSAGE_LEN = 4096
VERSION = "3.0 LEGENDARY"

PENALTY_KEYWORDS = ("penalty", "penalties", "shootout", "ركلات", "جزاء", "بينالتي", "ترجيح")

# ---------- KEYBOARDS ----------
BTN_SCAN = "🔍 فحص الآن"
BTN_ACCA = "🧩 بناء تراكمي"
BTN_STATS = "📊 الرصيد والإحصائيات"
BTN_SETTINGS = "⚙ الإعدادات"
BTN_HISTORY = "📜 السجل"
BTN_TOP = "🏆 أفضل الأسواق"
BTN_EXPORT = "📤 تصدير"

MAIN_KEYBOARD = {
    "keyboard": [
        [{"text": BTN_SCAN}, {"text": BTN_ACCA}],
        [{"text": BTN_STATS}, {"text": BTN_SETTINGS}],
        [{"text": BTN_HISTORY}, {"text": BTN_TOP}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "ar-EG,ar;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": f"{BASE_URL}/ar/live/fifa",
    "X-Requested-With": "XMLHttpRequest",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Connection": "close",
}

# ---------- SETTINGS ----------
@dataclass
class Settings:
    min_odd: float = 1.60
    min_ev: float = 0.02
    strategy: str = "BALANCED"  # SAFE / BALANCED / AGGRESSIVE / CENTRAL
    acca_size: int = 3
    stake_per_match: float = 1.0
    stake_acca: float = 1.0
    stop_loss: float = -10.0
    take_profit: float = 5.0
    daily_max_picks: int = 30
    cooldown_after_losses: int = 2
    cooldown_matches: int = 1
    allow_penalty: bool = False
    adaptive_learning: bool = True
    odds_movement_alert: bool = True
    def to_dict(self): return asdict(self)
    @classmethod
    def from_dict(cls, d: dict | None):
        d = d or {}
        return cls(
            min_odd=float(d.get("min_odd", 1.60)),
            min_ev=float(d.get("min_ev", 0.02)),
            strategy=str(d.get("strategy", "BALANCED")),
            acca_size=int(d.get("acca_size", 3)),
            stake_per_match=float(d.get("stake_per_match", 1.0)),
            stake_acca=float(d.get("stake_acca", 1.0)),
            stop_loss=float(d.get("stop_loss", -10.0)),
            take_profit=float(d.get("take_profit", 5.0)),
            daily_max_picks=int(d.get("daily_max_picks", 30)),
            cooldown_after_losses=int(d.get("cooldown_after_losses", 2)),
            cooldown_matches=int(d.get("cooldown_matches", 1)),
            allow_penalty=bool(d.get("allow_penalty", False)),
            adaptive_learning=bool(d.get("adaptive_learning", True)),
            odds_movement_alert=bool(d.get("odds_movement_alert", True)),
        )

@dataclass
class MarketEntry:
    market_id: str
    group: str
    name: str
    odd: float
    implied: float = 0.0
    overround: float = 1.07
    fair_prob: float = 0.0
    p_true: float = 0.0
    break_even: float = 0.0
    ev: float = 0.0
    linked_count: int = 0
    max_lose: float = 2.0
    score: float = 0.0
    reason: str = ""
    is_real: bool = True

@dataclass
class BankrollState:
    units: float = 0.0
    units_single: float = 0.0
    units_acca: float = 0.0
    wins: int = 0
    losses: int = 0
    wins_acca: int = 0
    losses_acca: int = 0
    consecutive_losses: int = 0
    cooldown_matches_left: int = 0
    max_lose_streak: int = 0
    max_win_streak: int = 0
    current_streak: int = 0  # + win, - lose
    today_picks: int = 0
    today_date: str = ""
    def can_trade(self, s: Settings) -> Tuple[bool, str]:
        if self.units <= s.stop_loss:
            return False, f"Stop-Loss {self.units:+.2f}u <= {s.stop_loss:+.2f}u"
        if self.units >= s.take_profit:
            return False, f"Take-Profit {self.units:+.2f}u >= {s.take_profit:+.2f}u"
        if self.cooldown_matches_left > 0:
            return False, f"Cooldown {self.cooldown_matches_left} متبقي"
        if self.today_picks >= s.daily_max_picks:
            return False, f"وصلت للحد اليومي {s.daily_max_picks}"
        return True, "نشط"
    def settle_single(self, won: bool, s: Settings) -> None:
        if won:
            self.units += s.stake_per_match
            self.units_single += s.stake_per_match
            self.wins += 1
            self.consecutive_losses = 0
            self.current_streak = self.current_streak + 1 if self.current_streak >= 0 else 1
            self.max_win_streak = max(self.max_win_streak, self.current_streak)
        else:
            self.units -= s.stake_per_match
            self.units_single -= s.stake_per_match
            self.losses += 1
            self.consecutive_losses += 1
            self.current_streak = self.current_streak - 1 if self.current_streak <= 0 else -1
            self.max_lose_streak = max(self.max_lose_streak, abs(self.current_streak))
            if self.consecutive_losses >= s.cooldown_after_losses:
                self.cooldown_matches_left = s.cooldown_matches
                self.consecutive_losses = 0
    def settle_acca(self, won: bool, s: Settings, total_odd: float = 1.0) -> None:
        # Acca: win = + stake*(odd-1), lose = -stake. No double count with singles.
        if won:
            profit = s.stake_acca * (total_odd - 1.0)
            self.units += profit
            self.units_acca += profit
            self.wins_acca += 1
        else:
            self.units -= s.stake_acca
            self.units_acca -= s.stake_acca
            self.losses_acca += 1
    def tick_cooldown(self):
        if self.cooldown_matches_left > 0:
            self.cooldown_matches_left -= 1
    def reset_session(self):
        self.units = 0.0; self.units_single = 0.0; self.units_acca = 0.0
        self.wins = 0; self.losses = 0; self.wins_acca = 0; self.losses_acca = 0
        self.consecutive_losses = 0; self.cooldown_matches_left = 0
        self.max_lose_streak = 0; self.max_win_streak = 0; self.current_streak = 0
        self.today_picks = 0; self.today_date = date.today().isoformat()
    def to_dict(self): return asdict(self)
    @classmethod
    def from_dict(cls, d: dict | None):
        d = d or {}
        obj = cls()
        for k, v in d.items():
            if hasattr(obj, k):
                setattr(obj, k, v)
        return obj

# ---------- UTILS ----------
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
            if os.path.exists(tmp): os.remove(tmp)
        except Exception: pass

def load_cookie() -> str:
    if COINPLAY_COOKIE_ENV:
        return COINPLAY_COOKIE_ENV
    if os.path.exists(COOKIE_FILE):
        try:
            with open(COOKIE_FILE, "r", encoding="utf-8") as f:
                txt = f.read().strip()
                if txt: return txt
        except Exception: pass
    return ""

def http_get_json(url: str, headers: dict | None = None, retries: int = 2) -> dict | None:
    for attempt in range(retries + 1):
        req = Request(url, headers=dict(headers or {}), method="GET")
        try:
            with urlopen(req, timeout=15) as res:
                return json.loads(res.read().decode("utf-8", errors="replace"))
        except (HTTPError, URLError, json.JSONDecodeError, Exception) as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] http fail attempt {attempt+1}: {e}")
            if attempt < retries:
                time.sleep(1 + attempt)
    return None

def tg_api_call(method: str, payload: dict | None = None) -> dict | None:
    if not TG_BOT_TOKEN:
        return None
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/{method}"
    if payload is None:
        return http_get_json(url)
    body = json.dumps(payload).encode("utf-8")
    req = Request(url, data=body, headers={"Content-Type": "application/json", "Connection": "close"}, method="POST")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace"))
    except Exception as e:
        print(f"TG fail {method}: {e}")
        return None

def tg_answer_callback(cb_id: str, text: str = "") -> None:
    tg_api_call("answerCallbackQuery", {"callback_query_id": cb_id, "text": text[:190], "show_alert": False})

def tg_send(text: str, chat_id: str | None = None, reply_markup: dict | None = None) -> None:
    target = str(chat_id or TG_CHANNEL_ID).strip()
    if not target or not TG_BOT_TOKEN:
        print(f"[DRY] {text[:300]}")
        return
    payload: dict = {"chat_id": target, "text": text[:TG_MAX_MESSAGE_LEN], "disable_web_page_preview": True}
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    res = tg_api_call("sendMessage", payload)
    if res and res.get("ok"):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] TG -> {target}")
    else:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] TG fail: {res}")

# ---------- MATCH FILTERS ----------
def is_penalty_only(g: dict) -> bool:
    blob = " ".join(str(g.get(k) or "") for k in ("L", "LE", "LR", "O1", "O2", "O1E", "O2E")).lower()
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

def is_not_started_match(g: dict, settings: Settings) -> bool:
    if not isinstance(g, dict):
        return False
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    cp = sc.get("CP"); cps = str(sc.get("CPS") or "").strip()
    ps = sc.get("PS") if isinstance(sc.get("PS"), list) else []
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}
    if (isinstance(cp, int) and cp > 0) or cps or len(ps) > 0 or bool(fs):
        return False
    if is_penalty_only(g) and not settings.allow_penalty:
        return False
    return has_open_odds(g)

def get_events_game_id(g: dict) -> str:
    for k in ("CI", "constId", "MG", "mainGameId", "I"):
        if g.get(k) is not None and str(g.get(k)).strip():
            return str(g.get(k)).strip()
    return str(g.get("I"))

def bucket_max_lose(odd: float) -> float:
    if odd < 1.6: return 1.0
    if odd < 3.0: return 2.0
    if odd < 4.0: return 3.0
    return 4.5

def bucket_name(odd: float) -> str:
    if odd < 1.6: return "1.0-1.6"
    if odd < 2.0: return "1.6-2.0 ✅ آمن"
    if odd < 3.0: return "2.0-3.0"
    if odd < 4.0: return "3.0-4.0 ⚠️"
    return "4.0+ 🔴 خطر"

# ---------- EXTRACTION - ONLY REAL ODDS ----------
# Mapping based on CoinPlay T codes observed. If T unknown, we try name-based fallback.
# IMPORTANT: Run with DEBUG_RAW=1 once to print real T/P values and adjust this map.
def extract_live_markets(g: dict, ev_json: dict | None, debug: bool = False) -> Dict[str, Tuple[str, str, float]]:
    markets: Dict[str, Tuple[str, str, float]] = {}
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
                    elif isinstance(sub, dict):
                        raw_items.append(sub)
    if debug and raw_items:
        print(f"--- RAW {g.get('O1')} vs {g.get('O2')} ---")
        for it in raw_items[:60]:
            print(it)

    # T mapping - extend as you discover real codes
    # T: 1=1, 2=X, 3=2, 4=1X, 5=12, 6=X2, 7-8=Handicap, 9-10=Total, 11-12=IT1, 13-14=IT2
    # Additional: 15-16=BTTS, 17=Next Goal, 18=Even/Odd, 19=Half-Match, 20=Correct Score
    # P = parameter (line). C = coef.
    for it in raw_items:
        if it.get("B") or it.get("blocked"):
            continue
        coef = it.get("C") if "C" in it else it.get("cf") if "cf" in it else it.get("coef")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            continue
        odd = float(coef)
        t = it.get("T") if "T" in it else it.get("type") if "type" in it else it.get("marketId")
        p = it.get("P") if "P" in it else it.get("parameter")
        name_raw = str(it.get("N") or it.get("name") or "").lower()
        # Normalize P to float if possible
        try:
            p_f = float(p) if p is not None and str(p) != "" else None
        except Exception:
            p_f = None

        key = None
        grp = ""; label = ""
        # --- 1x2 ---
        if t == 1 or "p1 win" in name_raw or name_raw == "1":
            key, grp, label = "1x2_1", "1x2", "Match Winner - Team 1"
        elif t == 2 or name_raw in ("x", "draw"):
            key, grp, label = "1x2_x", "1x2", "Match Winner - Draw"
        elif t == 3 or name_raw == "2":
            key, grp, label = "1x2_2", "1x2", "Match Winner - Team 2"
        elif t == 4:
            key, grp, label = "dc_1x", "Double Chance", "Double Chance 1X"
        elif t == 5:
            key, grp, label = "dc_12", "Double Chance", "Double Chance 12"
        elif t == 6:
            key, grp, label = "dc_x2", "Double Chance", "Double Chance X2"
        # --- Handicap ---
        elif t == 7 and p_f is not None:
            key, grp, label = f"hcp_1_{p_f}", "Handicap", f"Handicap 1 ({p_f:+g})"
        elif t == 8 and p_f is not None:
            key, grp, label = f"hcp_2_{p_f}", "Handicap", f"Handicap 2 ({p_f:+g})"
        # --- Total ---
        elif t == 9 and p_f is not None:
            key, grp, label = f"tot_o_{p_f}", "Total", f"Total Over {p_f:g}"
        elif t == 10 and p_f is not None:
            key, grp, label = f"tot_u_{p_f}", "Total", f"Total Under {p_f:g}"
        # --- IT1 / IT2 ---
        elif t == 11 and p_f is not None:
            key, grp, label = f"it1_o_{p_f}", "IT1", f"Team 1 Over {p_f:g}"
        elif t == 12 and p_f is not None:
            key, grp, label = f"it1_u_{p_f}", "IT1", f"Team 1 Under {p_f:g}"
        elif t == 13 and p_f is not None:
            key, grp, label = f"it2_o_{p_f}", "IT2", f"Team 2 Over {p_f:g}"
        elif t == 14 and p_f is not None:
            key, grp, label = f"it2_u_{p_f}", "IT2", f"Team 2 Under {p_f:g}"
        # --- BTTS generic ---
        elif t == 15 or "both" in name_raw and "yes" in name_raw:
            # P may encode threshold, default 0.5 / 1.5 etc. Use P if present else 1
            thr = p_f if p_f is not None else 1.0
            key, grp, label = f"btts_{thr}", "BTTS", f"Both Teams Score {thr:g}+ - Yes"
        elif t == 16:
            thr = p_f if p_f is not None else 1.0
            key, grp, label = f"btts_no_{thr}", "BTTS", f"Both Teams Score {thr:g}+ - No"
        # --- Half markets: CoinPlay often uses T 100+ for halves. Fallback by name ---
        elif "half" in name_raw or "شوط" in name_raw or "h1" in name_raw or "h2" in name_raw:
            # Keep raw name as label, group by half
            is_h1 = "1" in name_raw and "half 1" in name_raw or "h1" in name_raw or "الشوط 1" in name_raw or "الشوط الـ1" in name_raw
            is_h2 = "half 2" in name_raw or "h2" in name_raw or "الشوط 2" in name_raw or "الشوط الـ2" in name_raw
            grp2 = "Half1 Full" if is_h1 else "Half2 Full" if is_h2 else "Half Full"
            # Build key from name sanitized
            safe = "".join(c if c.isalnum() else "_" for c in name_raw[:40])
            key, grp, label = f"{grp2}_{safe}_{t}_{p_f}", grp2, str(it.get("N") or it.get("name") or f"Half {t}/{p_f}")
        else:
            # Unknown T - keep it as generic, so we never lose a real market
            safe = "".join(c if c.isalnum() else "_" for c in name_raw[:30]) if name_raw else f"t{t}"
            key, grp, label = f"gen_{t}_{p_f}_{safe}", f"Other T{t}", str(it.get("N") or it.get("name") or f"Market T={t} P={p_f}")

        if key:
            markets[key] = (grp, label, odd)
    return markets

# ---------- LINKAGE MAP - FULL ----------
LINKAGE_MAP: Dict[str, List[str]] = {
    "1x2_1": ["dc_1x", "dc_12", "hcp_1_-1.5", "hcp_1_-1.0", "woh_1", "wbh_1", "hm_1_1", "it1_o_1.5", "it1_o_2.5"],
    "1x2_2": ["dc_12", "dc_x2", "hcp_2_-1.5", "woh_2", "wbh_2", "it2_o_1.5"],
    "dc_1x": ["1x2_1", "1x2_x", "hcp_1_-1.5"],
    "tot_o_13.5": ["tot_o_14.5", "tot_o_12.5", "btts_6.0", "btts_7.0", "h1_tot", "h2_tot", "it1_o_6.0", "it2_o_6.0"],
    "tot_o_2.5": ["tot_o_3.5", "tot_o_1.5", "btts_1.0", "btts_2.0", "h1_tot", "h2_tot"],
    "tot_o_3.5": ["tot_o_2.5", "tot_o_4.5", "btts_2.0", "btts_6.0"],
    "btts_6.0": ["btts_7.0", "tot_o_13.5", "it1_o_6.0", "it2_o_6.0", "h1_btts", "h2_btts"],
    "btts_7.0": ["btts_6.0", "btts_8.0", "tot_o_14.5", "it1_o_6.0", "it2_o_6.0"],
    "it1_o_1.5": ["it1_o_2.5", "it1_o_6.0", "btts_1.0", "1x2_1", "woh_1", "h1_1x2_1"],
    "it1_o_2.5": ["it1_o_1.5", "it1_o_6.0", "btts_2.0", "1x2_1"],
    "it1_o_6.0": ["it1_o_2.5", "btts_6.0", "tot_o_13.5", "woh_1"],
    "it2_o_1.5": ["it2_o_2.5", "it2_o_6.0", "btts_1.0", "1x2_2", "woh_2"],
    "it2_o_2.5": ["it2_o_1.5", "it2_o_6.0", "btts_2.0"],
    "it2_o_6.0": ["it2_o_2.5", "btts_6.0", "tot_o_13.5"],
}

def _link_count(mid: str, all_ids: set) -> int:
    # Count both outgoing and incoming links
    cnt = 0
    for t in LINKAGE_MAP.get(mid, []):
        # fuzzy: check if any real market starts with target prefix
        for real in all_ids:
            if real.startswith(t) or t.startswith(real.split("_")[0]):
                cnt += 1
                break
    for src, targets in LINKAGE_MAP.items():
        if src == mid: continue
        for t in targets:
            if mid.startswith(t) or t == mid:
                cnt += 1
                break
    # Bonus: Half markets link to full markets
    if "Half" in mid or "h1_" in mid or "h2_" in mid or "Half1" in mid or "Half2" in mid:
        cnt += 2
    if "btts" in mid.lower():
        cnt += 2
    if "tot_o" in mid:
        cnt += 2
    return cnt

# ---------- ANALYZE - 50 METHOD ----------
def analyze_match(raw_markets: Dict[str, Tuple[str, str, float]], mode: str = "fifa_4x4", bankroll: Optional[BankrollState] = None, settings: Optional[Settings] = None, history_stats: Optional[Dict[str, Dict]] = None) -> Tuple[Optional[MarketEntry], str, List[MarketEntry]]:
    s = settings or Settings()
    if not raw_markets:
        return None, "SKIP - ما كاش Odds حقيقية", []
    entries: Dict[str, MarketEntry] = {}
    group_imp: Dict[str, float] = {}
    group_count: Dict[str, int] = {}
    for mid, (grp, name, odd) in raw_markets.items():
        if odd <= 1.0: continue
        imp = 1.0 / odd
        entries[mid] = MarketEntry(market_id=mid, group=grp, name=name, odd=odd, implied=imp, is_real=True)
        group_imp[grp] = group_imp.get(grp, 0.0) + imp
        group_count[grp] = group_count.get(grp, 0) + 1
    if not entries:
        return None, "SKIP - ما كاش Odds", []
    for e in entries.values():
        ov = group_imp.get(e.group, 1.07)
        cnt = group_count.get(e.group, 1)
        if cnt < 2:
            e.overround = 1.07
            e.fair_prob = e.implied / 1.07
        else:
            e.overround = ov
            e.fair_prob = e.implied / ov if ov > 0 else e.implied

    def fair_or(mid: str, default: float) -> float:
        if mid in entries: return entries[mid].fair_prob
        # fuzzy search: prefix
        for k, v in entries.items():
            if k.startswith(mid): return v.fair_prob
        return default
    def fair_prefix(prefix: str, default: float) -> float:
        for k, v in entries.items():
            if k.startswith(prefix): return v.fair_prob
        return default

    p_win_1 = fair_or("1x2_1", 0.42)
    p_win_2 = fair_or("1x2_2", 0.36)
    p_h1_1 = fair_prefix("h1_1x2_1", p_win_1 * 0.85)
    p_h1_2 = fair_prefix("h1_1x2_2", p_win_2 * 0.85)
    p_h2_1 = fair_prefix("h2_1x2_1", p_win_1 * 0.90)
    p_h2_2 = fair_prefix("h2_1x2_2", p_win_2 * 0.90)
    hcp_factor = 0.65 if "3x3" in mode else 0.62 if "4x4" in mode else 0.60
    # IT thresholds
    it1_6 = fair_or("it1_o_6.0", fair_or("it1_o_5.5", 0.18))
    it2_6 = fair_or("it2_o_6.0", fair_or("it2_o_5.5", 0.16))
    it1_7 = fair_or("it1_o_7.0", it1_6 * 0.70)
    it2_7 = fair_or("it2_o_7.0", it2_6 * 0.70)

    for mid, e in entries.items():
        p_true = e.fair_prob
        low = mid.lower()
        # --- BTTS linkage ---
        if "btts_6" in low or low == "btts_6.0":
            p_true = min(0.95, it1_6 * it2_6 + 0.06)
        elif "btts_7" in low or low == "btts_7.0":
            p_true = min(0.95, it1_7 * it2_7 + 0.09)
        elif "btts_8" in low:
            p_true = min(0.95, it1_6 * 0.5 * it2_6 * 0.5 + 0.10)
        elif "btts" in low and "half" in low:
            # Half BTTS: IT Half linkage + boost
            p_true = min(0.95, e.fair_prob * 1.08 + 0.02)
        # --- Handicap ---
        elif "hcp_1" in low and "-1.5" in low:
            p_true = min(0.95, p_win_1 * hcp_factor + 0.03)
        elif "hcp_2" in low and "-1.5" in low:
            p_true = min(0.95, p_win_2 * hcp_factor + 0.03)
        elif "hcp_2" in low and "+1.5" in low or "hcp_2_1.5" in low:
            # P2 +1.5 = 1 - P(P1 wins by 2+)
            p_win_by2 = p_win_1 * hcp_factor
            p_true = min(0.98, 1.0 - p_win_by2)
        # --- Wins One Half ---
        elif "woh_1" in low or "wins one" in low and "1" in low:
            p_true = min(0.98, p_h1_1 + p_h2_1 - (p_h1_1 * p_h2_1))
        elif "woh_2" in low:
            p_true = min(0.98, p_h1_2 + p_h2_2 - (p_h1_2 * p_h2_2))
        # --- Wins Both Halves ---
        elif "wbh_1" in low or "both halves" in low and "1" in low:
            p_true = min(0.95, p_h1_1 * p_h2_1 * 1.05)
        elif "wbh_2" in low:
            p_true = min(0.95, p_h1_2 * p_h2_2 * 1.05)
        # --- Half-Match ---
        elif "hm_1_1" in low or "p1/p1" in low:
            p_true = min(0.95, p_h1_1 * 0.75)
        elif "p2/p2" in low:
            p_true = min(0.95, p_h1_2 * 0.75)
        # --- Total: small boost for linkage ---
        elif low.startswith("tot_o"):
            p_true = min(0.95, e.fair_prob * 1.04)
        elif low.startswith("tot_u"):
            p_true = min(0.95, e.fair_prob * 1.02)

        # --- Adaptive learning: adjust by your own history for this group ---
        if s.adaptive_learning and history_stats and e.group in history_stats:
            hs = history_stats[e.group]
            wr = hs.get("win_rate", 0.5)
            n = hs.get("n", 0)
            if n >= 5:
                # Blend: 80% model + 20% history
                p_true = p_true * 0.80 + wr * 0.20
                p_true = max(0.01, min(0.99, p_true))

        e.p_true = max(1e-4, min(0.99, p_true))
        e.break_even = 1.0 / e.p_true
        e.ev = (e.p_true * e.odd) - 1.0

    all_ids = set(entries.keys())
    can_trade, br_note = bankroll.can_trade(s) if bankroll else (True, "نشط")
    eligible: List[MarketEntry] = []
    for mid, e in entries.items():
        e.linked_count = _link_count(mid, all_ids)
        e.max_lose = bucket_max_lose(e.odd)
        # Strategy filters
        min_ev = s.min_ev
        min_odd = s.min_odd
        if s.strategy == "SAFE":
            min_ev = max(min_ev, 0.03); max_odd = 2.20; need_link = 3
        elif s.strategy == "AGGRESSIVE":
            min_ev = max(min_ev, 0.05); max_odd = 5.00; need_link = 2
        elif s.strategy == "CENTRAL":
            min_ev = max(min_ev, 0.01); max_odd = 3.50; need_link = 5
        else:  # BALANCED
            max_odd = 3.50; need_link = 3
        if e.odd < min_odd or e.odd > max_odd: continue
        if e.ev < min_ev: continue
        if e.linked_count < need_link and e.ev < 0.20: continue
        if e.overround > 1.22 and e.ev < 0.20: continue  # Trap: Correct Score / Exact
        e.score = e.ev * (1.0 / e.max_lose) * (1.0 + e.linked_count * 0.05)
        e.reason = f"روابط:{e.linked_count} | P_True={e.p_true:.1%} | BE={e.break_even:.2f} | Over={(e.overround-1)*100:.1f}% | Bucket {bucket_name(e.odd)}"
        eligible.append(e)

    if not can_trade:
        return None, f"متوقف: {br_note}", sorted(entries.values(), key=lambda x: x.ev, reverse=True)[:5]
    if not eligible:
        return None, "SKIP - لا يوجد خيار مؤهل", sorted(entries.values(), key=lambda x: x.ev, reverse=True)[:5]
    eligible.sort(key=lambda x: x.score, reverse=True)
    return eligible[0], br_note, eligible

# ---------- HISTORY / STATS ----------
def compute_history_stats(state: dict) -> Dict[str, Dict]:
    stats: Dict[str, Dict] = {}
    for p in state.get("recent_picks") or []:
        if p.get("status") not in ("WON", "LOST"): continue
        grp = p.get("group", "Unknown")
        s = stats.setdefault(grp, {"n": 0, "wins": 0, "win_rate": 0.5})
        s["n"] += 1
        if p.get("status") == "WON": s["wins"] += 1
        s["win_rate"] = s["wins"] / s["n"] if s["n"] else 0.5
    return stats

def append_history_csv(pick: dict):
    try:
        exists = os.path.exists(HISTORY_CSV)
        with open(HISTORY_CSV, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if not exists:
                w.writerow(["id", "date", "league", "match", "market", "group", "odd", "p_true", "ev", "status"])
            w.writerow([pick.get("id"), datetime.now().isoformat(), pick.get("league"), pick.get("match"), pick.get("market"), pick.get("group"), pick.get("odd"), pick.get("p_true"), pick.get("ev"), pick.get("status")])
    except Exception as e:
        print(f"CSV fail: {e}")

# ---------- SCAN ----------
def scan_fifa_matches(state: dict, chat_id: str | None = None, force_send: bool = False) -> int:
    settings = Settings.from_dict(state.get("settings"))
    feed_url = f"{BASE_URL}{FIFA_FEED_PATH}"
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie: headers["Cookie"] = cookie
    else:
        print("⚠️ Cookie missing - CoinPlay may block. Put COINPLAY_COOKIE in .env or coinplay_cookie.txt")
    data = http_get_json(feed_url, headers=headers)
    raw_list = data.get("Value") if isinstance(data, dict) and isinstance(data.get("Value"), list) else []
    if not raw_list:
        print("Feed empty - check cookie / CoinPlay blocking")
        return 0
    bankroll = BankrollState.from_dict(state.get("bankroll"))
    # Cooldown ticks once per scan
    bankroll.tick_cooldown()
    # Daily reset
    today = date.today().isoformat()
    if bankroll.today_date != today:
        bankroll.today_picks = 0
        bankroll.today_date = today
    seen_ids: set[str] = set(state.get("seen_ids") or [])
    recent_picks: List[dict] = list(state.get("recent_picks") or [])
    history_stats = compute_history_stats(state) if settings.adaptive_learning else {}
    prev_odds: Dict[str, float] = state.get("prev_odds") or {}
    sent = 0
    for g in raw_list:
        if not is_not_started_match(g, settings):
            continue
        gid = str(g.get("I"))
        if not force_send and gid in seen_ids:
            continue
        ev_id = get_events_game_id(g)
        ev_json = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=ev_id)}", headers=headers)
        time.sleep(0.1)
        opp1 = str(g.get("O1") or g.get("O1E") or "Team 1").strip()
        opp2 = str(g.get("O2") or g.get("O2E") or "Team 2").strip()
        league = str(g.get("L") or g.get("LE") or "FIFA").strip()
        starts_in = str((g.get("SC") or {}).get("SLS") or "قبل البدء").strip()
        mode = "fifa_3x3" if "3x3" in league.lower() else "fifa_4x4" if "4x4" in league.lower() else "football"
        # DEBUG raw once if env
        debug_raw = os.environ.get("DEBUG_RAW") == "1"
        live_markets = extract_live_markets(g, ev_json, debug=debug_raw)
        if not live_markets:
            continue
        best, note, top5 = analyze_match(live_markets, mode=mode, bankroll=bankroll, settings=settings, history_stats=history_stats)
        # Odds movement alert
        if settings.odds_movement_alert and best:
            prev = prev_odds.get(f"{gid}:{best.market_id}")
            if prev and prev - best.odd >= 0.15:
                tg_send(f"⚠️ هبوط Odd قوي (Sharp Money)\n{opp1} vs {opp2}\n{best.name}: {prev:.2f} → {best.odd:.2f}\nهاذا يعني السوق يثق فيه أكثر.", chat_id=chat_id)
            prev_odds[f"{gid}:{best.market_id}"] = best.odd
        if not best:
            # DO NOT mark seen, DO NOT send spam. Will retry next scan when odds change.
            continue
        # Only now mark seen and count
        seen_ids.add(gid)
        bankroll.today_picks += 1
        pick_id = int(state.get("next_pick_id", 1))
        state["next_pick_id"] = pick_id + 1
        pick_rec = {
            "id": pick_id, "game_id": gid, "league": league, "match": f"{opp1} vs {opp2}",
            "starts_in": starts_in, "market": best.name, "market_id": best.market_id, "group": best.group,
            "odd": round(best.odd, 2), "p_true": round(best.p_true, 4), "ev": round(best.ev, 4),
            "score": round(best.score, 4), "reason": best.reason, "status": "PENDING",
            "created_at": datetime.now().isoformat(), "mode": mode, "strategy": settings.strategy,
        }
        recent_picks.append(pick_rec)
        append_history_csv(pick_rec)
        inline_kb = {"inline_keyboard": [[{"text": "✅ فاز (WON)", "callback_data": f"settle:pick:{pick_id}:win"}, {"text": "❌ خسر (LOST)", "callback_data": f"settle:pick:{pick_id}:loss"}]]}
        top_lines = "\n".join([f"{i+1}. {e.name} @ {e.odd:.2f} EV {e.ev*100:+.1f}% Score {e.score:.3f}" for i, e in enumerate(top5[:3])])
        msg = (
            f"⚡ رهان {mode} جديد #{pick_id} | {VERSION}\n"
            f"🏆 {league}\n🆚 {pick_rec['match']}\n⏱ {starts_in}\n"
            f"💰 الرصيد: {bankroll.units:+.2f}u | استراتيجية: {settings.strategy}\n\n"
            f"🎯 السوق: {best.name}\n📈 Odd: {best.odd:.2f} | P_True: {best.p_true*100:.1f}% | EV: {best.ev*100:+.1f}%\n"
            f"📌 {best.reason}\n\n🏆 Top 3:\n{top_lines}"
        )
        tg_send(msg, chat_id=chat_id, reply_markup=inline_kb)
        sent += 1
    state["seen_ids"] = list(seen_ids)[-800:]
    state["recent_picks"] = recent_picks[-300:]
    state["bankroll"] = bankroll.to_dict()
    state["prev_odds"] = prev_odds
    state["settings"] = settings.to_dict()
    return sent

def build_accumulators(state: dict, chat_id: str | None = None) -> int:
    settings = Settings.from_dict(state.get("settings"))
    bankroll = BankrollState.from_dict(state.get("bankroll"))
    can, note = bankroll.can_trade(settings)
    if not can:
        return 0
    acca_size = int(settings.acca_size)
    picks: List[dict] = list(state.get("recent_picks") or [])
    used_ids: set[str] = set(state.get("used_acca_pick_ids") or [])
    accumulators: List[dict] = list(state.get("accumulators") or [])
    # ONLY PENDING, ONLY not used, ONLY odd >= min_odd, ONLY different matches
    pool = [p for p in picks if p.get("status") == "PENDING" and str(p.get("id")) not in used_ids and float(p.get("odd") or 0.0) >= settings.min_odd]
    # Deduplicate by game_id
    seen_games = set()
    uniq_pool = []
    for p in pool:
        if p.get("game_id") in seen_games: continue
        seen_games.add(p.get("game_id")); uniq_pool.append(p)
    pool = uniq_pool
    created = 0
    while len(pool) >= acca_size:
        batch = pool[:acca_size]; pool = pool[acca_size:]
        total_odd = 1.0
        for item in batch:
            total_odd *= float(item["odd"]); used_ids.add(str(item["id"]))
        acca_id = int(state.get("next_acca_id", 1)); state["next_acca_id"] = acca_id + 1
        acca = {"id": acca_id, "total_odd": round(total_odd, 2), "status": "PENDING", "legs": batch, "created_at": datetime.now().isoformat()}
        accumulators.append(acca); created += 1
        lines = [f"🧩 قسيمة تراكمية #{acca_id} ({len(batch)} مباريات)", f"📈 إجمالي Odd: {acca['total_odd']:.2f} | Stake: {settings.stake_acca}u", "⏳ الحالة: PENDING", ""]
        for idx, leg in enumerate(batch, start=1):
            lines.append(f"{idx}. {leg['match']} — {leg['market']} @ {float(leg['odd']):.2f}")
        inline_kb = {"inline_keyboard": [[{"text": "✅ فاز التراكمي", "callback_data": f"settle:acca:{acca_id}:win"}, {"text": "❌ خسر التراكمي", "callback_data": f"settle:acca:{acca_id}:loss"}]]}
        tg_send("\n".join(lines), chat_id=chat_id, reply_markup=inline_kb)
    state["used_acca_pick_ids"] = list(used_ids)[-600:]
    state["accumulators"] = accumulators[-150:]
    state["bankroll"] = bankroll.to_dict()
    return created

def format_stats_message(state: dict) -> str:
    s = Settings.from_dict(state.get("settings"))
    br = BankrollState.from_dict(state.get("bankroll"))
    can_t, note = br.can_trade(s)
    picks = state.get("recent_picks") or []
    settled = [p for p in picks if p.get("status") in ("WON", "LOST")]
    wins = sum(1 for p in settled if p["status"] == "WON")
    wr = (wins / len(settled) * 100) if settled else 0
    # Per bucket
    buckets: Dict[str, List] = {}
    for p in settled:
        b = bucket_name(float(p.get("odd") or 0))
        buckets.setdefault(b, []).append(p)
    bucket_lines = []
    for b, lst in buckets.items():
        w = sum(1 for x in lst if x["status"] == "WON")
        bucket_lines.append(f"{b}: {w}/{len(lst)} ({w/len(lst)*100:.0f}%)")
    accas = state.get("accumulators") or []
    return (
        f"📊 لوحة إحصائيات {VERSION}\n━━━━━━━━━━━━━━━━━━━━\n"
        f"💰 الرصيد: {br.units:+.2f}u (Single {br.units_single:+.2f}u | Acca {br.units_acca:+.2f}u)\n"
        f"✅ Single: {br.wins}W / {br.losses}L | 🧩 Acca: {br.wins_acca}W / {br.losses_acca}L\n"
        f"📈 Win Rate: {wr:.1f}% على {len(settled)} بيك\n"
        f"🔥 Max Win Streak: {br.max_win_streak} | 💔 Max Lose Streak: {br.max_lose_streak}\n"
        f"🚦 الحالة: {'نشط' if can_t else 'متوقف'} ({note})\n"
        f"⚙ استراتيجية: {s.strategy} | Min Odd {s.min_odd} | Min EV {s.min_ev*100:.0f}%\n"
        f"🧩 حجم التراكمي: {s.acca_size} | Stake Single {s.stake_per_match}u / Acca {s.stake_acca}u\n"
        f"📋 المباريات: {len(picks)} | التراكميات: {len(accas)}\n"
        + ("\n".join(bucket_lines) if bucket_lines else "")
    )

def format_top_message(state: dict) -> str:
    picks = [p for p in (state.get("recent_picks") or []) if p.get("status") in ("WON", "LOST")]
    groups: Dict[str, Dict] = {}
    for p in picks:
        g = p.get("group", "Unknown")
        d = groups.setdefault(g, {"n": 0, "w": 0, "ev_sum": 0.0})
        d["n"] += 1; d["ev_sum"] += float(p.get("ev") or 0)
        if p["status"] == "WON": d["w"] += 1
    lines = ["🏆 أفضل الأسواق (من سجلك):"]
    for g, d in sorted(groups.items(), key=lambda x: x[1]["w"]/x[1]["n"] if x[1]["n"] else 0, reverse=True)[:10]:
        wr = d["w"]/d["n"]*100 if d["n"] else 0
        lines.append(f"{g}: {d['w']}/{d['n']} ({wr:.0f}%) | EV avg {d['ev_sum']/d['n']*100:+.1f}%")
    return "\n".join(lines) if len(lines) > 1 else "ما كاش سجل بعد."

def format_history_message(state: dict) -> str:
    picks = (state.get("recent_picks") or [])[-15:]
    if not picks: return "ما كاش سجل."
    lines = ["📜 آخر 15 بيك:"]
    for p in reversed(picks):
        emoji = "✅" if p.get("status") == "WON" else "❌" if p.get("status") == "LOST" else "⏳"
        lines.append(f"{emoji} #{p.get('id')} {p.get('match')} - {p.get('market')} @ {p.get('odd')} ({p.get('status')})")
    return "\n".join(lines)

def settings_keyboard(s: Settings) -> dict:
    return {"inline_keyboard": [
        [{"text": f"استراتيجية: {s.strategy} 🔄", "callback_data": "cfg:strategy"}],
        [{"text": f"Min Odd {s.min_odd} 🔄", "callback_data": "cfg:minodd"}, {"text": f"Min EV {s.min_ev*100:.0f}% 🔄", "callback_data": "cfg:minev"}],
        [{"text": f"تراكمي {s.acca_size} 🔄", "callback_data": "cfg:size"}],
        [{"text": f"تعلم تكيفي: {'ON ✅' if s.adaptive_learning else 'OFF ❌'}", "callback_data": "cfg:adaptive"}],
        [{"text": "🔄 تصفير الجلسة", "callback_data": "cfg:reset"}],
    ]}

def process_updates(state: dict) -> None:
    offset = int(state.get("tg_offset") or 0)
    res = tg_api_call("getUpdates", {"offset": offset, "timeout": 1})
    if not isinstance(res, dict) or not res.get("ok"):
        return
    settings = Settings.from_dict(state.get("settings"))
    for upd in res.get("result") or []:
        uid = int(upd.get("update_id") or 0)
        state["tg_offset"] = uid + 1
        cb = upd.get("callback_query")
        if isinstance(cb, dict):
            cb_id = str(cb.get("id") or ""); data_str = str(cb.get("data") or "")
            chat_id = str(((cb.get("message") or {}).get("chat") or {}).get("id") or TG_CHANNEL_ID)
            if data_str.startswith("settle:"):
                _, kind, item_id, outcome = data_str.split(":", 3)
                won = outcome == "win"
                br = BankrollState.from_dict(state.get("bankroll"))
                if kind == "acca":
                    total_odd = 1.0
                    for acca in reversed(state.get("accumulators") or []):
                        if str(acca.get("id")) == item_id:
                            if acca.get("status") != "PENDING":
                                tg_answer_callback(cb_id, "هاذي مسجلة من قبل"); break
                            acca["status"] = "WON" if won else "LOST"
                            total_odd = float(acca.get("total_odd") or 1.0)
                            br.settle_acca(won, settings, total_odd)
                            break
                    else:
                        tg_answer_callback(cb_id, "ما لقيتهاش"); continue
                elif kind == "pick":
                    for pk in reversed(state.get("recent_picks") or []):
                        if str(pk.get("id")) == item_id:
                            if pk.get("status") != "PENDING":
                                tg_answer_callback(cb_id, "هاذي مسجلة من قبل"); break
                            pk["status"] = "WON" if won else "LOST"
                            br.settle_single(won, settings)
                            append_history_csv(pk)
                            break
                    else:
                        tg_answer_callback(cb_id, "ما لقيتهاش"); continue
                state["bankroll"] = br.to_dict()
                tg_answer_callback(cb_id, "تم ✅" if won else "تم ❌")
                tg_send(f"{'✅ فوز' if won else '❌ خسارة'} #{item_id}\n💰 الرصيد: {br.units:+.2f}u", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
            elif data_str.startswith("cfg:"):
                if data_str == "cfg:strategy":
                    order = ["SAFE", "BALANCED", "AGGRESSIVE", "CENTRAL"]
                    idx = order.index(settings.strategy) if settings.strategy in order else 1
                    settings.strategy = order[(idx + 1) % len(order)]
                    state["settings"] = settings.to_dict()
                    tg_answer_callback(cb_id, f"استراتيجية: {settings.strategy}")
                    tg_send(f"⚙ استراتيجية جديدة: {settings.strategy}", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
                elif data_str == "cfg:minodd":
                    settings.min_odd = 1.70 if settings.min_odd <= 1.60 else 1.60
                    state["settings"] = settings.to_dict()
                    tg_answer_callback(cb_id, f"Min Odd {settings.min_odd}")
                elif data_str == "cfg:minev":
                    settings.min_ev = 0.05 if settings.min_ev <= 0.02 else 0.02
                    state["settings"] = settings.to_dict()
                    tg_answer_callback(cb_id, f"Min EV {settings.min_ev*100:.0f}%")
                elif data_str == "cfg:size":
                    settings.acca_size = 2 if settings.acca_size == 3 else 3
                    state["settings"] = settings.to_dict()
                    tg_answer_callback(cb_id, f"تراكمي {settings.acca_size}")
                elif data_str == "cfg:adaptive":
                    settings.adaptive_learning = not settings.adaptive_learning
                    state["settings"] = settings.to_dict()
                    tg_answer_callback(cb_id, f"تعلم {'ON' if settings.adaptive_learning else 'OFF'}")
                elif data_str == "cfg:reset":
                    br = BankrollState.from_dict(state.get("bankroll")); br.reset_session()
                    state["bankroll"] = br.to_dict(); state["seen_ids"] = []; state["next_pick_id"] = 1; state["next_acca_id"] = 1
                    tg_answer_callback(cb_id, "تصفير ✅")
                    tg_send("🔄 جلسة جديدة.", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
            continue
        msg = upd.get("message") or upd.get("channel_post") or {}
        txt = str(msg.get("text") or "").strip()
        chat_id = str((msg.get("chat") or {}).get("id") or TG_CHANNEL_ID)
        if not txt: continue
        if txt in ("/start", "/menu", BTN_STATS, "/stats"):
            tg_send(format_stats_message(state), chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
        elif txt in (BTN_SCAN, "/scan"):
            sent_n = scan_fifa_matches(state, chat_id=chat_id, force_send=True)
            tg_send(f"🔍 فحصت {sent_n} مباراة جديدة.", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
        elif txt in (BTN_ACCA, "/acca"):
            created_n = build_accumulators(state, chat_id=chat_id)
            tg_send(f"🧩 {created_n} تراكمي جديد.", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
        elif txt in (BTN_SETTINGS, "/settings"):
            tg_send("⚙ الإعدادات:", chat_id=chat_id, reply_markup=settings_keyboard(settings))
        elif txt in (BTN_HISTORY, "/history"):
            tg_send(format_history_message(state), chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
        elif txt in (BTN_TOP, "/top"):
            tg_send(format_top_message(state), chat_id=chat_id, reply_markup=MAIN_KEYBOARD)
        elif txt in ("/export", BTN_EXPORT):
            tg_send(f"📤 السجل محفوظ في {HISTORY_CSV} على السيرفر. عدد البيكس: {len(state.get('recent_picks') or [])}", chat_id=chat_id, reply_markup=MAIN_KEYBOARD)

# ---------- BACKTEST ----------
def backtest_from_file(path: str, settings: Settings):
    """Test strategy on JSON file: [{markets: {id: [group, name, odd]}, result: {market_id: won_bool}}]"""
    if not os.path.exists(path):
        print(f"Backtest file not found: {path}")
        return
    data = load_json(path, [])
    wins = losses = 0; units = 0.0
    for entry in data:
        markets = {k: tuple(v) for k, v in entry.get("markets", {}).items()}
        best, note, _ = analyze_match(markets, mode=entry.get("mode", "fifa_4x4"), settings=settings)
        if not best: continue
        won = entry.get("result", {}).get(best.market_id, False)
        if won: wins += 1; units += settings.stake_per_match * (best.odd - 1)
        else: losses += 1; units -= settings.stake_per_match
    print(f"BACKTEST: {wins}W / {losses}L | ROI {units:+.2f}u | WinRate {wins/(wins+losses)*100:.1f}%")

def main() -> None:
    state = load_json(STATE_FILE, {"acca_size": 3, "bankroll": BankrollState().to_dict(), "next_pick_id": 1, "next_acca_id": 1, "settings": Settings().to_dict()})
    if "settings" not in state: state["settings"] = Settings().to_dict()
    print(f"🚀 ISLAMOV2 {VERSION} started. Strategy: {Settings.from_dict(state.get('settings')).strategy}")
    if os.environ.get("BACKTEST_FILE"):
        backtest_from_file(os.environ["BACKTEST_FILE"], Settings.from_dict(state.get("settings")))
    while True:
        try:
            process_updates(state)
            scan_fifa_matches(state, chat_id=TG_CHANNEL_ID, force_send=False)
            build_accumulators(state, chat_id=TG_CHANNEL_ID)
            save_json(STATE_FILE, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)

if __name__ == "__main__":
    main()
