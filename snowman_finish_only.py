import json
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = os.environ.get("COINPLAY_BASE_URL", "https://coinplay.com").rstrip("/")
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
    "visit=1-b9b2bdf6898d8b41cc9764735d2a5f052; SESSION=5176707fb5dd10644462bd2394a5f052; "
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
USE_MOCK = os.environ.get("USE_MOCK", "0").strip() == "1"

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

TYPE_LABELS: Dict[int, str] = {
    1: "1X2 - 1",
    2: "1X2 - X",
    3: "1X2 - 2",
    4: "DC - 1X",
    5: "DC - 12",
    6: "DC - X2",
    7: "HCP - 1",
    8: "HCP - 2",
    9: "Total Over",
    10: "Total Under",
    11: "IT1 Over",
    12: "IT1 Under",
    13: "IT2 Over",
    14: "IT2 Under",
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
    max_lose: float = 2.0
    score: float = 0.0
    reason: str = ""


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
    except Exception as exc:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] State load error: {exc}")
        return default


def save_json(path: str, data: Any) -> None:
    tmp = f"{path}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as exc:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] State save error: {exc}")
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


def http_get_json(url: str, headers: dict | None = None) -> Tuple[dict | None, str]:
    req = Request(url, headers=dict(headers or {}), method="GET")
    try:
        with urlopen(req, timeout=15) as res:
            raw = res.read().decode("utf-8", errors="replace")
            return json.loads(raw), ""
    except HTTPError as e:
        return None, f"HTTP {e.code}"
    except URLError as e:
        return None, f"Network error: {e.reason}"
    except Exception as e:
        return None, str(e)


def tg_api_call(method: str, payload: dict | None = None) -> dict | None:
    if not TG_BOT_TOKEN:
        return None
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/{method}"
    if payload is None:
        data, _ = http_get_json(url)
        return data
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
    except Exception as exc:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] TG API error ({method}): {exc}")
        return None


def tg_answer_callback(callback_query_id: str, text: str = "") -> None:
    if not callback_query_id:
        return
    tg_api_call("answerCallbackQuery", {
        "callback_query_id": callback_query_id,
        "text": text[:190],
        "show_alert": False,
    })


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
    res = tg_api_call("sendMessage", payload)
    if res and res.get("ok"):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] TG -> {target}")
        return
    if parse_mode:
        fallback_payload = dict(payload)
        fallback_payload.pop("parse_mode", None)
        fallback_payload["text"] = text.replace("```text\n", "").replace("\n```", "")[:TG_MAX_MESSAGE_LEN]
        res2 = tg_api_call("sendMessage", fallback_payload)
        if res2 and res2.get("ok"):
            print(f"[{datetime.now().strftime('%H:%M:%S')}] TG fallback -> {target}")
            return
        res = res2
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


def build_mock_markets(seed: int = 42) -> Dict[str, Tuple[str, str, float]]:
    rng = random.Random(seed)

    def j(base: float) -> float:
        return round(max(1.05, min(25.0, base * rng.uniform(0.93, 1.07))), 2)

    return {
        "1x2_1": ("1x2", "فوز الفريق الأول (1)", j(2.10)),
        "1x2_x": ("1x2", "تعادل (X)", j(3.80)),
        "1x2_2": ("1x2", "فوز الفريق الثاني (2)", j(2.65)),
        "tot_o135": ("Total", "إجمالي الأهداف فوق 13.5", j(1.96)),
        "tot_o145": ("Total", "إجمالي الأهداف فوق 14.5", j(2.08)),
    }


def _market_label(it: dict, group_name: str = "") -> Tuple[str, str]:
    custom_name = str(it.get("N") or it.get("name") or "").strip()
    t = it.get("T") if "T" in it else it.get("type")
    p = it.get("P") if "P" in it else it.get("parameter")
    try:
        ti = int(t)
    except (TypeError, ValueError):
        ti = -1
    base = custom_name or TYPE_LABELS.get(ti, f"Market T={t}")
    param_str = f" ({p})" if p not in (None, "") and str(p) not in base else ""
    grp = group_name.strip() or ("Main" if ti in (1, 2, 3, 4, 5, 6) else f"Group_{ti}")
    return grp, f"{base}{param_str}"


def extract_all_live_markets(g: dict, ev_json: dict | None) -> Dict[str, Tuple[str, str, float]]:
    markets: Dict[str, Tuple[str, str, float]] = {}

    def ingest_item(it: dict, fallback_group: str = "Main") -> None:
        if not isinstance(it, dict) or it.get("B") or it.get("blocked"):
            return
        coef = it.get("C") if "C" in it else it.get("cf")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            return
        odd = float(coef)
        t = it.get("T") if "T" in it else it.get("type")
        p = it.get("P") if "P" in it else it.get("parameter")
        grp, label = _market_label(it, fallback_group)
        key = f"{grp}|{t}|{p}|{label}"
        markets[key] = (grp, label, odd)

    for it in (g.get("E") or []):
        ingest_item(it, "Main")

    for grp in (g.get("AE") or []):
        if isinstance(grp, dict):
            gname = str(grp.get("GN") or grp.get("N") or "Extra")
            for it in (grp.get("ME") or []):
                ingest_item(it, gname)

    def walk_events(node: Any, group_name: str = "Events") -> None:
        if isinstance(node, list):
            for elem in node:
                walk_events(elem, group_name)
        elif isinstance(node, dict):
            gname = str(node.get("name") or node.get("GN") or node.get("N") or group_name)
            if ("C" in node or "cf" in node) and ("T" in node or "type" in node or "N" in node):
                ingest_item(node, gname)
            for k in ("events", "eventGroups", "ME", "items", "markets"):
                if k in node:
                    walk_events(node[k], gname)

    if isinstance(ev_json, dict):
        walk_events(ev_json.get("eventGroups"), "Events")

    if not markets and USE_MOCK:
        seed = int(g["I"]) if str(g.get("I") or "").isdigit() else 42
        return build_mock_markets(seed=seed)

    return markets


def rank_match_options(raw_markets: Dict[str, Tuple[str, str, float]]) -> List[MarketEntry]:
    entries: List[MarketEntry] = []
    group_sums: Dict[str, float] = {}

    for mid, (grp, name, odd) in raw_markets.items():
        if odd <= 1.0:
            continue
        imp = 1.0 / odd
        entries.append(MarketEntry(market_id=mid, group=grp, name=name, odd=odd, implied=imp))
        group_sums[grp] = group_sums.get(grp, 0.0) + imp

    for e in entries:
        ov = group_sums.get(e.group, 1.0)
        e.overround = ov
        e.fair_prob = e.implied / ov if ov > 0 else e.implied
        e.p_true = e.fair_prob
        e.break_even = 1.0 / e.p_true if e.p_true > 0 else e.odd
        e.ev = (e.p_true * e.odd) - 1.0
        e.max_lose = bucket_max_lose(e.odd)
        e.score = e.ev / e.max_lose
        e.reason = f"Fair={e.fair_prob*100:.1f}% | EV={e.ev*100:+.1f}% | BE={e.break_even:.2f}"

    entries.sort(key=lambda x: (1 if 1.45 <= x.odd <= 2.40 else 0, x.score), reverse=True)
    return entries


def refresh_categories_catalog(state: dict) -> Tuple[Dict[str, List[dict]], str]:
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie:
        headers["Cookie"] = cookie

    data, err = http_get_json(f"{BASE_URL}{FIFA_FEED_PATH}", headers=headers)
    if err:
        return state.get("categories") or {}, err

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
            "match_label": f"{opp1} × {opp2}",
            "starts_in": starts_in,
            "E": compact_e,
            "AE": compact_ae,
        }
        categories.setdefault(league, []).append(item)
        matches_cache[gid] = item

    state["categories"] = categories
    state["matches_cache"] = matches_cache
    return categories, ""


def categories_keyboard(categories: Dict[str, List[dict]]) -> dict:
    cat_names = list(categories.keys())
    rows = []
    for idx, cname in enumerate(cat_names[:16]):
        rows.append([{
            "text": f"🏆 {cname[:34]} ({len(categories[cname])})",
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


def format_copyable_odds_block(m_info: dict, markets: Dict[str, Tuple[str, str, float]]) -> str:
    grouped: Dict[str, List[str]] = {}
    for _, (grp, label, odd) in markets.items():
        clean_label = label.replace("```", "").strip()
        grouped.setdefault(grp, []).append(f"{clean_label}: {odd:.2f}")

    lines = [
        f"{m_info['match_label']} | {m_info['league']} | {m_info['starts_in']}",
        "-" * 36,
    ]
    for grp, items in grouped.items():
        lines.append(f"[{grp}]")
        lines.append(" / ".join(items))
    return "\n".join(lines)


def analyze_single_match_message(state: dict, game_id: str) -> Tuple[str, dict, Optional[str]]:
    headers = dict(DEFAULT_HEADERS)
    cookie = load_cookie()
    if cookie:
        headers["Cookie"] = cookie

    cache = state.get("matches_cache") or {}
    m_info = cache.get(str(game_id))
    if not m_info:
        return (
            "تعذر العثور على المباراة، حدّث البطولات أولاً.",
            categories_keyboard(state.get("categories") or {}),
            None,
        )

    ev_id = str(m_info.get("events_id") or game_id)
    ev_json, ev_err = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=ev_id)}", headers=headers)
    markets = extract_all_live_markets(m_info, ev_json)
    ranked = rank_match_options(markets)

    if not markets:
        err_note = f"\nسبب عدم الجلب: {ev_err}" if ev_err else ""
        return (
            f"⚽ {m_info['match_label']}\n🏆 {m_info['league']}\nلا توجد معاملات مفتوحة متاحة حالياً.{err_note}",
            {"inline_keyboard": [[{"text": "⬅️ رجوع للبطولات", "callback_data": "back_cats"}]]},
            None,
        )

    best = ranked[0]
    state.setdefault("last_picks", {})[str(game_id)] = {
        "name": best.name,
        "odd": best.odd,
    }

    copy_block = format_copyable_odds_block(m_info, markets)
    header = (
        f"⚽ {m_info['match_label']} ({len(markets)} سوق)\n"
        f"🏆 {m_info['league']} | ⏱️ {m_info['starts_in']}\n"
        f"📌 مرجع أعلى تقييم: {best.name} @ {best.odd:.2f} ({best.reason})\n\n"
        f"📋 انسخ كل الأودات والأسواق بنقرة:\n"
        f"```text\n{copy_block[:3400]}\n```"
    )

    kb = {
        "inline_keyboard": [
            [
                {"text": f"✅ فوز (+{best.odd - 1:.2f}u)", "callback_data": f"br:win:{game_id}"},
                {"text": "❌ خسارة (-1u)", "callback_data": f"br:loss:{game_id}"},
            ],
            [{"text": "⬅️ رجوع للبطولات", "callback_data": "back_cats"}],
        ]
    }
    return header, kb, "Markdown"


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

            try:
                if data_str in ("back_cats", "refresh_cats"):
                    cats, err = refresh_categories_catalog(state)
                    tg_answer_callback(cb_id, "تم تحديث البطولات")
                    msg_txt = f"🏆 اختر البطولة ({len(cats)} متاحة):"
                    if err:
                        msg_txt += f"\n⚠️ تنبيه الاتصال: {err}"
                    tg_send(msg_txt, chat_id=chat_id, reply_markup=categories_keyboard(cats))

                elif data_str.startswith("cat:"):
                    cat_idx = int(data_str.split(":", 1)[1])
                    cats = state.get("categories") or {}
                    cat_names = list(cats.keys())
                    if 0 <= cat_idx < len(cat_names):
                        cname = cat_names[cat_idx]
                        tg_answer_callback(cb_id, cname)
                        tg_send(
                            f"🏆 {cname}\nاختر المباراة لنسخ أوداتها وأسواقها:",
                            chat_id=chat_id,
                            reply_markup=matches_in_category_keyboard(cat_idx, cats[cname]),
                        )

                elif data_str.startswith("pick:"):
                    _, cat_idx_s, m_idx_s = data_str.split(":", 2)
                    cat_idx, m_idx = int(cat_idx_s), int(m_idx_s)
                    cats = state.get("categories") or {}
                    cat_names = list(cats.keys())
                    if 0 <= cat_idx < len(cat_names):
                        mlist = cats[cat_names[cat_idx]]
                        if 0 <= m_idx < len(mlist):
                            gid = str(mlist[m_idx]["game_id"])
                            tg_answer_callback(cb_id, "جاري التقاط الأودات...")
                            txt_out, kb_out, pm = analyze_single_match_message(state, gid)
                            tg_send(txt_out, chat_id=chat_id, reply_markup=kb_out, parse_mode=pm)

                elif data_str.startswith("br:"):
                    _, outcome, gid = data_str.split(":", 2)
                    pick = (state.get("last_picks") or {}).get(gid) or {}
                    odd = float(pick.get("odd") or 1.9)
                    br = BankrollState.from_dict(state.get("bankroll"))
                    delta = br.settle(outcome == "win", odd=odd)
                    state["bankroll"] = br.to_dict()
                    tg_answer_callback(cb_id, "تم تحديث الرصيد")
                    tg_send(
                        f"💰 تم تسجيل {'فوز ✅' if outcome == 'win' else 'خسارة ❌'} ({delta:+.2f}u)\n"
                        f"الرصيد الحالي: {br.units:+.2f}u (✅ {br.wins} | ❌ {br.losses})",
                        chat_id=chat_id,
                        reply_markup=MAIN_KEYBOARD,
                    )
            except Exception as exc:
                tg_answer_callback(cb_id, "تعذر تنفيذ الطلب")
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Callback error ({data_str}): {exc}")
            continue

        msg = upd.get("message") or upd.get("channel_post") or {}
        txt = str(msg.get("text") or "").strip()
        chat_id = str((msg.get("chat") or {}).get("id") or DEFAULT_CHAT_ID)
        if not txt:
            continue

        if txt in ("/start", "/menu", BTN_CATEGORIES, BTN_REFRESH):
            cats, err = refresh_categories_catalog(state)
            body = f"🏆 بطولات فيفا ({len(cats)} بطولة جاهزة)\nاختر بطولة لعرض مبارياتها:"
            if err:
                body += f"\n⚠️ تنبيه الاتصال: {err}"
            tg_send(body, chat_id=chat_id, reply_markup=categories_keyboard(cats))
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
        "last_picks": {},
    })
    tg_api_call("deleteWebhook", {"drop_pending_updates": False})
    refresh_categories_catalog(state)
    save_json(STATE_FILE, state)

    while True:
        try:
            process_updates(state)
            save_json(STATE_FILE, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Loop error: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
