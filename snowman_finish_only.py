import json
import os
import re
import time
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = os.environ.get("COINPLAY_BASE_URL", "https://coinplay.com").rstrip("/")
CHAMP_ID = os.environ.get("COINPLAY_CHAMP_ID", "1939256").strip()
USE_CHAMP_FILTER = os.environ.get("COINPLAY_USE_CHAMP", "1").strip() == "1"

FEED_PATH_CHAMP = (
    f"/service-api/LiveFeed/Get1x2_VZip"
    f"?sports=85&champs={CHAMP_ID}&count=100&lng=en_GB&gr=518&mode=4&country=8&partner=288&getEmpty=true"
)
FEED_PATH_ALL = (
    "/service-api/LiveFeed/Get1x2_VZip"
    "?sports=85&count=250&lng=en_GB&gr=518&mode=4&country=8&partner=288&getEmpty=true"
)
EVENTS_PATH_TMPL = (
    "/service-api/main-live-feed/v3/gameEvents"
    "?cfView=3&countEvents=1500&country=8&fcountry=8&gameId={game_id}&gr=518&lng=en_GB&ref=288"
)

STATE_FILE = "penalty18fifabot_state.json"
COOKIE_FILE = "coinplay_cookie.txt"

POLL_INTERVAL_SECONDS = 5
NEXT_REFRESH_SECONDS = 12
MISSING_CYCLES_TO_FINISH = 4
ALLOW_ZERO_ZERO_UNCONFIRMED = False

TG_BOT_TOKEN = os.environ.get(
    "TG_BOT_TOKEN",
    "9266677577:AAG0ZJfaRVkW_vTUG8QgI8dcsh3j_TJW9eg",
).strip()
CHANNEL_ID = os.environ.get(
    "TG_CHANNEL_ID",
    "-1005923565055",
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
    "firstAuthRedirect=1; application_locale=en; fast_coupon=true; "
    "platform_type=desktop; v3fr=1; _ym_isad=2; mdd=0; "
    "visit=1-d6693b99b755813abe8654508717adce; "
    "SESSION=0e18b7d011f6921be0a2a4bb40b3d944; "
    "completed_user_settings=true; tzo=0; leftMenuClosedGroupsId=%5B%5D; "
    "new_view_score=false; PAY_SESSION=2352b13eeb2a304650f80e674aa59ee6; "
    "lng=en; flaglng=en; _glhf=1797146937"
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-GB,en;q=0.9,ar;q=0.7",
    "Referer": f"{BASE_URL}/live/fifa/{CHAMP_ID}-fifa18-penalty/",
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
        try:
            with open(COOKIE_FILE, "r", encoding="utf-8") as f:
                txt = f.read().strip()
                if txt:
                    return txt
        except Exception:
            pass
    return EMBEDDED_COOKIE


def http_get_json(url: str, headers: dict | None = None, tag: str = "") -> tuple[dict | None, str]:
    hdrs = dict(headers or {})
    sess = get_requests_session()
    if sess is not None:
        try:
            resp = sess.get(url, headers=hdrs, timeout=15)
            if resp.status_code != 200:
                snippet = resp.text[:180].replace("\n", " ")
                return None, f"HTTP {resp.status_code} ({tag}): {snippet}"
            return resp.json(), ""
        except Exception as exc:
            return None, f"REQ ({tag}): {exc}"

    req = Request(url, headers=hdrs, method="GET")
    try:
        with urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8", errors="replace")), ""
    except (HTTPError, URLError, json.JSONDecodeError, Exception) as exc:
        return None, f"URL ({tag}): {exc}"


def tg_post(method: str, payload: dict) -> dict | None:
    if not TG_BOT_TOKEN or not CHANNEL_ID:
        print("[TG] Missing token or CHANNEL_ID")
        return None

    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/{method}"
    body_payload = dict(payload)
    body_payload["chat_id"] = str(CHANNEL_ID)
    body_payload["disable_web_page_preview"] = True

    sess = get_requests_session()
    if sess is not None:
        try:
            resp = sess.post(url, json=body_payload, timeout=15)
            data = resp.json() if resp.content else {}
            if resp.status_code == 200 and data.get("ok"):
                return data
            desc = str(data.get("description") or "")
            if "message is not modified" in desc.lower():
                return {"ok": True, "not_modified": True}
            print(f"[TG ERR] {method} HTTP {resp.status_code}: {data}")
            return None
        except Exception as exc:
            print(f"[TG EXC] {method}: {exc}")
            return None

    body = json.dumps(body_payload).encode("utf-8")
    req = Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Connection": "close"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=15) as res:
            data = json.loads(res.read().decode("utf-8", errors="replace"))
            if data.get("ok"):
                return data
            print(f"[TG ERR] {method}: {data}")
            return None
    except HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        if "message is not modified" in err_body.lower():
            return {"ok": True, "not_modified": True}
        print(f"[TG HTTP {e.code}] {method}: {err_body[:300]}")
        return None
    except Exception as exc:
        print(f"[TG EXC] {method}: {exc}")
        return None


def tg_send_message(text: str) -> int | None:
    res = tg_post("sendMessage", {"text": text[:4096]})
    if not res:
        return None
    msg_id = (res.get("result") or {}).get("message_id")
    return int(msg_id) if msg_id is not None else -1


def tg_edit_message(message_id: int, text: str) -> bool:
    if message_id <= 0:
        return False
    res = tg_post("editMessageText", {"message_id": int(message_id), "text": text[:4096]})
    return bool(res and res.get("ok"))


def _to_int_safe(val) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    s = str(val).strip()
    return int(s) if s.isdigit() else None


def _slugify(txt: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", (txt or "").strip().lower()).strip("-")
    return s or "match"


def _hashtag_team(name: str) -> str:
    cleaned = re.sub(r"[^\w\u0400-\u04FF]+", "", (name or "").strip())
    return f"#{cleaned}" if cleaned else "#Team"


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
        return f"{BASE_URL}/live/fifa/{CHAMP_ID}-fifa18-penalty/{ev_id}-{slug}"
    return f"{BASE_URL}/live/fifa/{CHAMP_ID}-fifa18-penalty/"


def fetch_game_events(ev_id: str, base_headers: dict, referer: str | None = None) -> dict | None:
    hdrs = dict(base_headers)
    if referer:
        hdrs["Referer"] = referer
    data, _ = http_get_json(f"{BASE_URL}{EVENTS_PATH_TMPL.format(game_id=ev_id)}", headers=hdrs, tag="events")
    return data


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


def has_confirmed_finish_signal(g: dict | None, ev_json: dict | None) -> bool:
    if isinstance(ev_json, dict):
        if ev_json.get("isFinished") is True:
            return True
        sc = ev_json.get("scores") if isinstance(ev_json.get("scores"), dict) else {}
        if bool(sc.get("isFinished")) or _to_int_safe(sc.get("gameStatus")) == 1:
            return True
        info = f"{sc.get('info') or ''} {sc.get('currentPeriodName') or ''}".lower()
        if any(k in info for k in ("game finished", "full time", "full-time", "final", "finished", "ended", "انته", "نهاية")):
            return True

    if isinstance(g, dict):
        sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
        blob = f"{sc.get('CPS') or ''} {sc.get('SLS') or ''}".lower()
        if any(k in blob for k in ("final", "finish", "end", "انته", "نهاية", "завершен")):
            return True
    return False


def parse_exact_score_from_item(item: dict) -> tuple[int, int] | None:
    ev_params = item.get("eventParams")
    if isinstance(ev_params, dict) and isinstance(ev_params.get("params"), list):
        p_list = ev_params["params"]
        if len(p_list) == 2:
            s1_txt = str(p_list[0]).strip().strip("()")
            s2_txt = str(p_list[1]).strip().strip("()")
            if s1_txt.isdigit() and s2_txt.isdigit():
                return int(s1_txt), int(s2_txt)

    p_val = item.get("P")
    if p_val is not None:
        m = re.match(r"^\s*(\d+)\s*[-:]\s*(\d+)\s*$", str(p_val).strip())
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


def _extract_coef(raw: dict):
    for k in ("C", "cf", "coef", "odds", "value", "k"):
        v = raw.get(k)
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v.strip())
            except ValueError:
                pass
    return None


def normalize_market_item(raw: dict, group_id=None, period_tag: str = "") -> dict:
    t_code = raw.get("T") if "T" in raw else raw.get("type")
    g_code = raw.get("G") if "G" in raw else (raw.get("groupId") if "groupId" in raw else group_id)
    p_val = raw.get("P") if "P" in raw else (raw.get("parameter") if "parameter" in raw else raw.get("param"))
    coef = _extract_coef(raw)
    blocked = bool(raw.get("blocked") or raw.get("B") or raw.get("isBlocked"))
    return {
        "T": t_code,
        "G": g_code,
        "P": p_val,
        "C": coef,
        "blocked": blocked,
        "period": period_tag,
        "eventParams": raw.get("eventParams"),
        "name": raw.get("name") or raw.get("N") or raw.get("title"),
    }


def build_dynamic_market_label(item: dict, opp1: str, opp2: str) -> tuple[str, dict]:
    t_code = item.get("T")
    g_code = item.get("G")
    p_val = item.get("P")
    period = str(item.get("period") or "").strip()
    pfx = f"[{period}] " if period and period != "FT" else ""

    exact = parse_exact_score_from_item(item)
    if exact or t_code == 731 or g_code == 136:
        if exact:
            return f"{pfx}Correct Score {exact[0]}-{exact[1]}", {"kind": "exact_score", "s1": exact[0], "s2": exact[1]}

    if t_code == 1:
        return f"{pfx}П1", {"kind": "1x2", "side": 1}
    if t_code == 2:
        return f"{pfx}X", {"kind": "1x2", "side": 0}
    if t_code == 3:
        return f"{pfx}П2", {"kind": "1x2", "side": 2}

    if t_code in (7, 8) and p_val is not None:
        try:
            line_num = float(p_val)
            side = 1 if t_code == 7 else 2
            return f"{pfx}Фора {side} ({line_num:+g})", {"kind": "handicap", "side": side, "line": line_num}
        except (ValueError, TypeError):
            pass

    if t_code in (9, 10, 15, 16, 17, 18, 11273, 11274) and p_val is not None:
        try:
            line_num = float(p_val)
            if t_code in (9, 10):
                scope, is_over = "total", (t_code == 9)
            elif t_code in (15, 16, 11273):
                scope, is_over = "t1", (t_code in (15, 11273))
            else:
                scope, is_over = "t2", (t_code in (17, 11274))
            side_lbl = "Б" if is_over else "М"
            return f"{pfx}{scope}:{line_num:g}:{side_lbl}", {"kind": "total", "scope": scope, "over": is_over, "line": line_num}
        except (ValueError, TypeError):
            pass

    if t_code in (11, 12) and p_val is not None:
        try:
            min_goals = int(round(float(p_val)))
            ans = "Да" if t_code == 11 else "Нет"
            return f"{pfx}ОЗ {min_goals} {ans}", {"kind": "btts_min", "min_goals": min_goals, "yes": t_code == 11}
        except (ValueError, TypeError):
            pass

    if t_code in (13, 14, 182, 183):
        is_even = t_code in (14, 183)
        return (f"{pfx}ЧЁТ Да" if is_even else f"{pfx}ЧЁТ Нет"), {"kind": "even_odd", "even": is_even}

    raw_name = str(item.get("name") or "").strip()
    p_part = f" ({p_val})" if p_val not in (None, "") else ""
    if raw_name and not raw_name.isdigit():
        return f"{pfx}{raw_name}{p_part}", {"kind": "dynamic", "T": t_code, "G": g_code, "P": p_val}
    return f"{pfx}T={t_code} G={g_code}{p_part}", {"kind": "dynamic", "T": t_code, "G": g_code, "P": p_val}


def collect_raw_market_items(g: dict, ev_json: dict | None = None) -> list[dict]:
    items: list[dict] = []
    for it in (g.get("E") or []):
        if isinstance(it, dict):
            items.append(normalize_market_item(it, period_tag="FT"))
    for grp in (g.get("AE") or []):
        if isinstance(grp, dict):
            gid = grp.get("G")
            for key in ("ME", "E", "items", "events"):
                sub = grp.get(key)
                if isinstance(sub, list):
                    for it in sub:
                        if isinstance(it, dict):
                            items.append(normalize_market_item(it, group_id=gid, period_tag="FT"))

    def walk_node(node, period_tag: str, group_id=None):
        if isinstance(node, list):
            for entry in node:
                walk_node(entry, period_tag, group_id=group_id)
            return
        if not isinstance(node, dict):
            return
        gid = node.get("groupId") if node.get("groupId") is not None else (node.get("G") if node.get("G") is not None else group_id)
        if _extract_coef(node) is not None and ("T" in node or "type" in node or "eventParams" in node):
            items.append(normalize_market_item(node, group_id=gid, period_tag=period_tag))
        for k in ("events", "ME", "E", "markets", "odds", "items", "eventGroups", "subGames", "subGamesForMainGame", "childGames"):
            if k in node:
                walk_node(node[k], period_tag, group_id=gid)

    if isinstance(ev_json, dict):
        walk_node(ev_json.get("eventGroups"), "FT")
        walk_node(ev_json.get("markets"), "FT")
        for idx, sg in enumerate(ev_json.get("subGamesForMainGame") or [], start=1):
            walk_node(sg, f"H{idx}")
        for idx, sg in enumerate(ev_json.get("subGames") or [], start=1):
            walk_node(sg, f"S{idx}")
    return items


def extract_bets_from_game(g: dict, ev_json: dict | None = None) -> list[dict]:
    opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
    opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
    bets: list[dict] = []
    seen_keys: set[str] = set()
    for it in collect_raw_market_items(g, ev_json=ev_json):
        if it.get("blocked"):
            continue
        coef = it.get("C")
        if not isinstance(coef, (int, float)) or float(coef) <= 1.0:
            continue
        odd = round(float(coef), 3)
        t_code, g_code, p_val = it.get("T"), it.get("G"), it.get("P")
        period = it.get("period") or "FT"
        exact = parse_exact_score_from_item(it)
        p_tag = f"{exact[0]}-{exact[1]}" if exact else str(p_val)
        label, meta = build_dynamic_market_label(it, opp1, opp2)
        uniq = f"{period}|{t_code}|{g_code}|{p_tag}|{label}|{odd}"
        if uniq in seen_keys:
            continue
        seen_keys.add(uniq)
        bets.append({"key": uniq, "label": label, "meta": meta, "odd": odd})
    return bets


def _fmt_odd(val) -> str:
    if val is None:
        return "—"
    return f"{float(val):.3f}".rstrip("0").rstrip(".")


def _build_statistica_lines(rec: dict) -> list[str]:
    bets = rec.get("bets") if isinstance(rec.get("bets"), list) else []
    p1 = p2 = None
    totals: dict[str, dict[str, float | None]] = {}
    t1_map: dict[str, dict[str, float | None]] = {}
    t2_map: dict[str, dict[str, float | None]] = {}
    btts_map: dict[int, dict[str, float | None]] = {}
    even_yes = even_no = None
    extra_lines: list[str] = []

    for b in bets:
        meta = b.get("meta") if isinstance(b.get("meta"), dict) else {}
        odd = float(b.get("odd") or 0)
        kind = meta.get("kind")
        if kind == "1x2":
            if meta.get("side") == 1:
                p1 = odd
            elif meta.get("side") == 2:
                p2 = odd
        elif kind == "total":
            line_k = f"{float(meta.get('line', 0)):g}"
            scope = meta.get("scope")
            bucket = totals if scope == "total" else (t1_map if scope == "t1" else t2_map)
            bucket.setdefault(line_k, {"over": None, "under": None})
            bucket[line_k]["over" if meta.get("over") else "under"] = odd
        elif kind == "btts_min":
            g_min = int(meta.get("min_goals", 1))
            btts_map.setdefault(g_min, {"yes": None, "no": None})
            btts_map[g_min]["yes" if meta.get("yes") else "no"] = odd
        elif kind == "even_odd":
            if meta.get("even"):
                even_yes = odd
            else:
                even_no = odd
        else:
            extra_lines.append(f"{b.get('label')}: {_fmt_odd(odd)}")

    lines: list[str] = []
    if p1 is not None or p2 is not None:
        lines.append(f"П1/П2: П1 {_fmt_odd(p1)} / П2 {_fmt_odd(p2)}")

    if totals:
        lines.append("ТОТАЛ:")
        for k in sorted(totals.keys(), key=lambda x: float(x)):
            lines.append(f"{k}: Б {_fmt_odd(totals[k]['over'])} / М {_fmt_odd(totals[k]['under'])}")

    if t1_map:
        lines.append("Индивидуальный тотал 1-го:")
        for k in sorted(t1_map.keys(), key=lambda x: float(x)):
            lines.append(f"{k}: Б {_fmt_odd(t1_map[k]['over'])} / М {_fmt_odd(t1_map[k]['under'])}")

    if t2_map:
        lines.append("Индивидуальный тотал 2-го:")
        for k in sorted(t2_map.keys(), key=lambda x: float(x)):
            lines.append(f"{k}: Б {_fmt_odd(t2_map[k]['over'])} / М {_fmt_odd(t2_map[k]['under'])}")

    if btts_map:
        lines.append("Обе забьют:")
        for g_min in sorted(btts_map.keys()):
            lines.append(f"По {g_min} и более: Да {_fmt_odd(btts_map[g_min]['yes'])} / Нет {_fmt_odd(btts_map[g_min]['no'])}")

    if even_yes is not None or even_no is not None:
        lines.append(f"ТОТАЛ ЧЁТ: Да {_fmt_odd(even_yes)} / Нет {_fmt_odd(even_no)}")

    if extra_lines:
        lines.append("ДРУГИЕ РЫНКИ:")
        lines.extend(extra_lines)

    return lines


def _split_lines_into_chunks(header: str, lines: list[str], footer: str = "", max_len: int = 4000) -> list[str]:
    if not lines:
        return [f"{header}\n{footer}".strip()]
    chunks: list[str] = []
    cur = header
    for ln in lines:
        candidate = f"{cur}\n{ln}"
        if len(candidate) + (len(footer) + 2 if footer else 0) > max_len:
            chunks.append(cur)
            cur = f"{header} (продолжение)\n{ln}"
        else:
            cur = candidate
    if footer:
        cur = f"{cur}\n\n{footer}"
    chunks.append(cur)
    return chunks


def format_statistica_finished_chunks(rec: dict) -> list[str]:
    opp1 = rec.get("opp1") or "Team1"
    opp2 = rec.get("opp2") or "Team2"
    code_tag = rec.get("code_tag") or f"#{rec.get('id')}"
    dt_str = datetime.now().strftime("%H:%M %d-%m-%Y")
    header = (
        "FIFA18 ПЕНАЛЬТИ СТАТИСТИКА/ PENALTY STATISTICA:\n"
        f"{dt_str} {code_tag}\n"
        f"{_hashtag_team(opp1 + opp2)}\n"
        f"{_hashtag_team(opp1)} {_hashtag_team(opp2)}"
    )
    lines = _build_statistica_lines(rec)
    s1, s2 = rec.get("s1"), rec.get("s2")
    footer = f"LIVE ({s1} - {s2})" if s1 is not None and s2 is not None else "FT"
    return _split_lines_into_chunks(header, lines, footer=footer)


def format_statistica_next_chunks(next_rec: dict | None) -> list[str]:
    if not next_rec:
        return ["⏰ До начала матча"]

    opp1 = next_rec.get("opp1") or "Team1"
    opp2 = next_rec.get("opp2") or "Team2"
    code_tag = next_rec.get("code_tag") or f"#{next_rec.get('id')}"
    dt_str = datetime.now().strftime("%H:%M %d-%m-%Y")
    header = (
        f"{dt_str} {code_tag}\n"
        f"{_hashtag_team(opp1 + opp2)}\n"
        f"{_hashtag_team(opp1)} {_hashtag_team(opp2)}"
    )
    lines = _build_statistica_lines(next_rec)
    status = next_rec.get("status", "prematch")
    s1, s2 = next_rec.get("s1"), next_rec.get("s2")
    if status == "finished" and s1 is not None and s2 is not None:
        footer = f"FT ({s1} - {s2})"
    elif status == "live":
        footer = f"LIVE ({s1} - {s2})" if s1 is not None and s2 is not None else "LIVE"
    else:
        footer = "⏰ До начала матча"
    return _split_lines_into_chunks(header, lines, footer=footer)


def send_chunks_with_ids(chunks: list[str]) -> list[dict] | None:
    sent: list[dict] = []
    for txt in chunks:
        msg_id = tg_send_message(txt)
        if not msg_id:
            return None
        sent.append({"msg_id": msg_id, "last_text": txt})
        time.sleep(0.25)
    return sent


def parse_match_score_and_status(g: dict) -> tuple[int | None, int | None, bool]:
    sc = g.get("SC") if isinstance(g.get("SC"), dict) else {}
    fs = sc.get("FS") if isinstance(sc.get("FS"), dict) else {}
    s1, s2 = _to_int_safe(fs.get("S1")), _to_int_safe(fs.get("S2"))
    if s1 is None or s2 is None:
        s1, s2 = _to_int_safe(sc.get("S1")), _to_int_safe(sc.get("S2"))
    blob = f"{sc.get('CPS') or ''} {sc.get('SLS') or ''}".lower()
    is_finished = any(k in blob for k in ("final", "finish", "end", "انته", "نهاية", "завершен"))
    return s1, s2, is_finished


def extract_from_game_events(ev_json: dict | None) -> tuple[int | None, int | None, bool, bool]:
    if not isinstance(ev_json, dict):
        return None, None, False, False
    non_started = is_prematch_events(ev_json)
    sc = ev_json.get("scores") if isinstance(ev_json.get("scores"), dict) else {}
    s1, s2 = _to_int_safe(sc.get("scoreOpp1")), _to_int_safe(sc.get("scoreOpp2"))
    if s1 is None or s2 is None:
        for key in ("fullScore", "score", "currentScore"):
            m = re.match(r"^(\d+)\s*[-:]\s*(\d+)$", str(sc.get(key) or "").strip())
            if m:
                s1, s2 = int(m.group(1)), int(m.group(2))
                break
    info = f"{sc.get('info') or ''} {sc.get('currentPeriodName') or ''}".lower()
    is_finished = (not non_started) and (
        bool(ev_json.get("isFinished"))
        or bool(sc.get("isFinished"))
        or _to_int_safe(sc.get("gameStatus")) == 1
        or any(k in info for k in ("game finished", "full time", "full-time", "final", "finished", "ended", "انته", "نهاية"))
    )
    return s1, s2, is_finished, non_started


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


def pick_next_prematch(raw_list: list, registry: dict, exclude_gid: str, posted_ids: set) -> dict | None:
    candidates = []
    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None:
            continue
        gid = str(g["I"])
        if gid == exclude_gid or gid in posted_ids:
            continue
        if not is_prematch_feed(g):
            continue
        ts = g.get("S") or g.get("U") or 0
        try:
            ts_num = float(ts)
        except Exception:
            ts_num = 0.0
        reg = registry.get(gid) or {}
        bets = reg.get("bets") or extract_bets_from_game(g)
        candidates.append((
            ts_num,
            {
                "id": gid,
                "ev_id": get_events_game_id(g),
                "referer": build_game_referer(g, get_events_game_id(g)),
                "code_tag": reg.get("code_tag") or extract_match_code_tag(g),
                "opp1": str(g.get("O1E") or g.get("O1") or "Team1").strip(),
                "opp2": str(g.get("O2E") or g.get("O2") or "Team2").strip(),
                "bets": bets,
                "status": "prematch",
            },
        ))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    return candidates[0][1]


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
        pass


def refresh_linked_next_matches(raw_list: list, headers: dict, state: dict) -> None:
    linked_map: dict = dict(state.get("linked_next_map") or {})
    registry: dict = dict(state.get("prematch_registry") or {})
    by_gid = {str(g["I"]): g for g in raw_list if isinstance(g, dict) and g.get("I") is not None}
    now_ts = time.time()

    for fin_gid, entry in list(linked_map.items()):
        if not isinstance(entry, dict) or entry.get("done"):
            continue
        messages = entry.get("messages") or []
        next_rec = entry.get("next_rec")
        if not messages or not isinstance(next_rec, dict):
            continue
        if now_ts - float(entry.get("last_edit_ts") or 0) < NEXT_REFRESH_SECONDS:
            continue

        next_gid = str(next_rec.get("id") or "")
        g = by_gid.get(next_gid)
        ev_id = str(next_rec.get("ev_id") or next_gid)
        ev_json = fetch_game_events(ev_id, headers, referer=next_rec.get("referer"))
        ev_s1, ev_s2, ev_fin, ev_non_started = extract_from_game_events(ev_json)

        if g is not None:
            s1, s2, feed_fin = parse_match_score_and_status(g)
            fresh_bets = extract_bets_from_game(g, ev_json)
            if fresh_bets and is_prematch_feed(g):
                next_rec["bets"] = fresh_bets
            if ev_s1 is not None and ev_s2 is not None:
                s1, s2 = ev_s1, ev_s2
            if s1 is not None and s2 is not None:
                next_rec["s1"], next_rec["s2"] = s1, s2
            if feed_fin or ev_fin or has_confirmed_finish_signal(g, ev_json):
                next_rec["status"] = "finished"
                entry["done"] = True
            elif not ev_non_started and not is_prematch_feed(g):
                next_rec["status"] = "live"
            else:
                next_rec["status"] = "prematch"
        else:
            if ev_s1 is not None and ev_s2 is not None:
                next_rec["s1"], next_rec["s2"] = ev_s1, ev_s2
            if ev_fin or has_confirmed_finish_signal(None, ev_json):
                next_rec["status"] = "finished"
                entry["done"] = True
            elif not ev_non_started and ev_json:
                next_rec["status"] = "live"

        fin_rec = entry.get("finished_rec") or {}
        fin_chunks = format_statistica_finished_chunks(fin_rec)
        next_chunks = format_statistica_next_chunks(next_rec)

        fin_count = int(entry.get("fin_chunks_count") or len(fin_chunks))
        next_messages = messages[fin_count:]
        for idx, ntxt in enumerate(next_chunks):
            if idx < len(next_messages):
                m_entry = next_messages[idx]
                msg_id = int(m_entry.get("msg_id") or 0)
                if msg_id > 0 and ntxt != m_entry.get("last_text"):
                    if tg_edit_message(msg_id, ntxt):
                        m_entry["last_text"] = ntxt
            else:
                msg_id = tg_send_message(ntxt)
                if msg_id:
                    messages.append({"msg_id": msg_id, "last_text": ntxt})

        entry["messages"] = messages
        entry["next_rec"] = next_rec
        entry["last_edit_ts"] = now_ts

        if next_gid in registry:
            registry[next_gid]["bets"] = next_rec.get("bets") or registry[next_gid].get("bets") or []

    state["linked_next_map"] = linked_map
    state["prematch_registry"] = registry


def sync_once(cookie: str, state: dict) -> None:
    headers = dict(DEFAULT_HEADERS)
    if cookie:
        headers["Cookie"] = cookie

    feed_path = FEED_PATH_CHAMP if USE_CHAMP_FILTER else FEED_PATH_ALL
    data, err = http_get_json(f"{BASE_URL}{feed_path}", headers=headers, tag="feed")
    if not data:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Feed empty/blocked: {err}")
        return

    raw_list = data.get("Value") if isinstance(data.get("Value"), list) else []
    registry = dict(state.get("prematch_registry") or {})
    posted_ids = set(state.get("posted_ids") or [])
    last_seen = dict(state.get("last_seen") or {})
    missing = dict(state.get("missing") or {})
    linked_next_map = dict(state.get("linked_next_map") or {})
    active_ids: set[str] = set()

    for g in raw_list:
        if not isinstance(g, dict) or g.get("I") is None:
            continue
        gid = str(g["I"])
        active_ids.add(gid)
        missing[gid] = 0

        opp1 = str(g.get("O1E") or g.get("O1") or "Team1").strip()
        opp2 = str(g.get("O2E") or g.get("O2") or "Team2").strip()
        ev_id = get_events_game_id(g)
        ref = build_game_referer(g, ev_id)

        reg = registry.get(gid) or {}
        need_events = (not reg.get("locked")) or (gid not in posted_ids)
        ev_json = fetch_game_events(ev_id, headers, referer=ref) if need_events else None

        ev_s1, ev_s2, ev_finished, ev_non_started = extract_from_game_events(ev_json)
        s1, s2, feed_finished = parse_match_score_and_status(g)
        confirmed_finish = has_confirmed_finish_signal(g, ev_json)
        finished = feed_finished or ev_finished or confirmed_finish

        if ev_s1 is not None and ev_s2 is not None:
            s1, s2 = ev_s1, ev_s2

        bets = reg.get("bets") or []
        if not reg.get("locked"):
            if is_prematch_feed(g) or ev_non_started:
                fresh = extract_bets_from_game(g, ev_json)
                if fresh:
                    bets = fresh
            registry[gid] = {
                "game_id": gid,
                "ev_id": ev_id,
                "referer": ref,
                "code_tag": extract_match_code_tag(g),
                "time_tag": extract_time_tag(g),
                "opp1": opp1,
                "opp2": opp2,
                "bets": bets,
                "locked": not (is_prematch_feed(g) or ev_non_started),
            }

        if ev_non_started:
            continue

        prev = last_seen.get(gid, {})
        has_score = s1 is not None and s2 is not None
        rec = {
            "id": gid,
            "ev_id": ev_id,
            "referer": ref,
            "code_tag": registry[gid].get("code_tag") or prev.get("code_tag") or extract_match_code_tag(g),
            "time_tag": registry[gid].get("time_tag") or prev.get("time_tag") or extract_time_tag(g),
            "opp1": opp1,
            "opp2": opp2,
            "s1": s1 if has_score else prev.get("s1"),
            "s2": s2 if has_score else prev.get("s2"),
            "bets": registry[gid].get("bets") or prev.get("bets") or [],
            "finished": finished or bool(prev.get("finished")),
            "confirmed_finish": confirmed_finish or bool(prev.get("confirmed_finish")),
        }
        last_seen[gid] = rec

        if rec["finished"] and gid not in posted_ids and rec.get("s1") is not None and rec.get("s2") is not None:
            if not (rec["s1"] == 0 and rec["s2"] == 0 and not rec.get("confirmed_finish") and not ALLOW_ZERO_ZERO_UNCONFIRMED):
                next_rec = pick_next_prematch(raw_list, registry, gid, posted_ids)
                fin_chunks = format_statistica_finished_chunks(rec)
                next_chunks = format_statistica_next_chunks(next_rec)
                sent = send_chunks_with_ids(fin_chunks + next_chunks)
                if sent:
                    posted_ids.add(gid)
                    if next_rec:
                        linked_next_map[gid] = {
                            "messages": sent,
                            "fin_chunks_count": len(fin_chunks),
                            "finished_rec": rec,
                            "next_rec": next_rec,
                            "last_edit_ts": time.time(),
                            "done": False,
                        }
        time.sleep(0.12)

    for gid, prev in list(last_seen.items()):
        if gid in active_ids or gid in posted_ids:
            continue
        missing[gid] = int(missing.get(gid) or 0) + 1
        if missing[gid] >= MISSING_CYCLES_TO_FINISH:
            ev_json = fetch_game_events(str(prev.get("ev_id") or gid), headers, referer=prev.get("referer"))
            ev_s1, ev_s2, ev_fin, ev_non_started = extract_from_game_events(ev_json)
            if not ev_non_started and ev_s1 is not None and ev_s2 is not None:
                prev["s1"], prev["s2"] = ev_s1, ev_s2
            prev["confirmed_finish"] = bool(prev.get("confirmed_finish")) or ev_fin or has_confirmed_finish_signal(None, ev_json)
            if prev.get("s1") is not None and prev.get("s2") is not None:
                if not (prev["s1"] == 0 and prev["s2"] == 0 and not prev.get("confirmed_finish") and not ALLOW_ZERO_ZERO_UNCONFIRMED):
                    next_rec = pick_next_prematch(raw_list, registry, gid, posted_ids)
                    fin_chunks = format_statistica_finished_chunks(prev)
                    next_chunks = format_statistica_next_chunks(next_rec)
                    sent = send_chunks_with_ids(fin_chunks + next_chunks)
                    if sent:
                        posted_ids.add(gid)
                        if next_rec:
                            linked_next_map[gid] = {
                                "messages": sent,
                                "fin_chunks_count": len(fin_chunks),
                                "finished_rec": prev,
                                "next_rec": next_rec,
                                "last_edit_ts": time.time(),
                                "done": False,
                            }
            last_seen.pop(gid, None)

    state["prematch_registry"] = registry
    state["posted_ids"] = list(posted_ids)[-500:]
    state["last_seen"] = {k: v for k, v in last_seen.items() if k not in posted_ids}
    state["missing"] = {k: v for k, v in missing.items() if k not in posted_ids}
    state["linked_next_map"] = linked_next_map

    refresh_linked_next_matches(raw_list, headers, state)
    save_json(STATE_FILE, state)

    print(
        f"[{datetime.now().strftime('%H:%M:%S')}] Feed: {len(raw_list)} | "
        f"Tracked: {len(registry)} | Live: {len(active_ids)} | Posted: {len(posted_ids)}"
    )


def main() -> None:
    cookie = load_cookie()
    state = load_json(STATE_FILE, {})
    print(f"Ready -> chat_id={CHANNEL_ID} | state={STATE_FILE} | refresh={NEXT_REFRESH_SECONDS}s")
    while True:
        try:
            sync_once(cookie, state)
        except Exception as exc:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Loop error: {exc}")
        time.sleep(POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
