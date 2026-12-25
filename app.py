import os
import re
import math
import time
import calendar
import difflib
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import altair as alt
import requests
import streamlit as st

st.set_page_config(page_title="Калькулятор тоталов 2026/2027", layout="wide")
_ST_VER = tuple(int(x) for x in st.__version__.split(".")[:2] if x.isdigit())
if _ST_VER < (1, 30):
    st.error("Требуется Streamlit >= 1.30. Обновите: pip install -U streamlit")
    st.stop()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAX_STAKE_PCT = 4.0
KELLY_FRACTION = 0.25
HISTORY_WARN_ROWS = 5000
MAX_WORKERS_TEAM = 8
MAX_WORKERS_LEAGUE = 8
MAX_WORKERS_MONTHS = 6

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
ESPN_BASE_URL = "".join(("https:", "//", "site.api.", "espn", ".com/apis/site/v2/sports/soccer"))

LEAGUES_MAP = {
    "🇬🇧 Англия — Премьер-лига (EPL)": "eng.1", "🇬🇧 Англия — Чемпионшип": "eng.2",
    "🇬🇧 Англия — Лига 1": "eng.3", "🇬🇧 Англия — Лига 2": "eng.4",
    "🇪🇸 Испания — Ла Лига": "esp.1", "🇪🇸 Испания — Сегунда": "esp.2",
    "🇮🇹 Италия — Серия А": "ita.1", "🇮🇹 Италия — Серия Б": "ita.2",
    "🇩🇪 Германия — Бундеслига": "ger.1", "🇩🇪 Германия — 2. Бундеслига": "ger.2", "🇩🇪 Германия — 3. Лига": "ger.3",
    "🇫🇷 Франция — Лига 1": "fra.1", "🇫🇷 Франция — Лига 2": "fra.2",
    "🇷🇺 Россия — Премьер-лига (РПЛ)": "rus.1", "🇳🇱 Нидерланды — Эредивизи": "ned.1",
    "🇳🇱 Нидерланды — Первый дивизион": "ned.2", "🇵🇹 Португалия — Примейра": "por.1",
    "🇹🇷 Турция — Суперлига": "tur.1", "🇧🇪 Бельгия — Про-лига": "bel.1",
    "🇬🇧 Шотландия — Премьершип": "sco.1", "🇬🇧 Шотландия — Чемпионшип": "sco.2",
    "🇦🇹 Австрия — Бундеслига": "aut.1", "🇨🇭 Швейцария — Суперлига": "sui.1",
    "🇬🇷 Греция — Суперлига": "gre.1", "🇩🇰 Дания — Суперлига": "den.1",
    "🇸🇪 Швеция — Аллсвенскан": "swe.1", "🇳🇴 Норвегия — Элитсерия": "nor.1",
    "🇸🇦 Саудовская Аравия — Про-лига": "ksa.1", "🇯🇵 Япония — Джей-лига 1": "jpn.1",
    "🇦🇺 Австралия — А-Лига": "aus.1", "🇪🇺 Лига чемпионов УЕФА": "uefa.champions",
    "🇪🇺 Лига Европы УЕФА": "uefa.europa", "🇪🇺 Лига конференций УЕФА": "uefa.europa.conf",
    "🇺🇸 США — МЛС": "usa.1", "🇲🇽 Мексика — Лига МХ": "mex.1",
    "🇧🇷 Бразилия — Серия А": "bra.1", "🇦🇷 Аргентина — Примера": "arg.1"
}
CALENDAR_LEAGUES = {"usa.1", "bra.1", "arg.1", "jpn.1", "nor.1", "swe.1"}
_FB_BASE = "https://fbref.com"
_FB_PATHS = {
    "eng.1": "9/Premier-League-Stats", "eng.2": "10/Championship-Stats", "eng.3": "15/League-One-Stats", "eng.4": "16/League-Two-Stats",
    "esp.1": "12/La-Liga-Stats", "esp.2": "17/Segunda-Division-Stats", "ita.1": "11/Serie-A-Stats", "ita.2": "18/Serie-B-Stats",
    "ger.1": "20/Bundesliga-Stats", "ger.2": "33/2-Bundesliga-Stats", "ger.3": "59/3-Liga-Stats", "fra.1": "13/Ligue-1-Stats", "fra.2": "60/Ligue-2-Stats",
    "ned.1": "23/Eredivisie-Stats", "por.1": "32/Primeira-Liga-Stats", "bra.1": "24/Serie-A-Stats", "usa.1": "22/Major-League-Soccer-Stats",
    "uefa.champions": "8/Champions-League-Stats", "uefa.europa": "19/Europa-League-Stats",
}
FBREF_LEAGUES_MAP = {k: f"{_FB_BASE}/{v}" for k, v in _FB_PATHS.items()}
SPORT_CONFIG = {
    "corners": {
        "title": "🚩 Калькулятор тотала угловых (Сезон 2026/2027)",
        "history_file": "corners_bets_history_v2.csv",
        "stat_keys": ("wonCorners", "cornerKicks", "corners"),
        "nb_threshold": 1.05, "default_line": 9.5, "default_league_avg": 10.0, "default_team_avg": 5.0, "variance_mult": 1.5,
        "home_share": 0.56,
        "csv_required": {"team", "home_corners", "away_corners"}, "csv_league_col": "league",
        "csv_sample": "team,league,home_corners,away_corners,home_conceded,away_conceded,last_5\nTeam A,eng.1,6.2,4.8,4.1,5.3,7 5 6 8 4\nTeam B,eng.1,5.4,4.2,4.7,5.9,4 6 5 3 5",
        "csv_template_name": "corners_template.csv", "csv_home_col": "home_corners", "csv_away_col": "away_corners",
        "csv_home_opp_col": "home_conceded", "csv_away_opp_col": "away_conceded", "csv_last_col": "last_5",
        "label_team_a": "угловые ДОМА за сезон", "label_team_b": "угловые В ГОСТЯХ за сезон",
        "label_opp_a": "Допускает {team_a} угловых дома", "label_opp_b": "Допускает {team_b} угловых в гостях",
        "label_opp_note_none": "ℹ️ Допущенные угловые не заданы (= 0) — модель использует нормированную атаку без обороны.",
        "label_opp_note_one": "ℹ️ Допущенные угловые указаны только для одной стороны — для второй используется собственная атака.",
        "label_last_a": "последние матчи (до 10, через пробел)", "label_last_b": "последние матчи (до 10, через пробел)",
        "label_league_avg": "Среднее угловых по лиге", "actual_col": "actual_corners", "actual_col_label": "Угловые в матче",
        "match_context": True, "referee": False,
        "league_avg_map": {"eng.1": 10.6, "eng.2": 10.4, "eng.3": 10.3, "eng.4": 10.2, "esp.1": 9.4, "esp.2": 9.2, "ita.1": 9.8, "ita.2": 9.7, "ger.1": 10.1, "ger.2": 10.2, "ger.3": 10.0, "fra.1": 9.5, "fra.2": 9.3, "rus.1": 9.8, "ned.1": 10.5, "ned.2": 10.3, "por.1": 10.1, "tur.1": 9.9, "bel.1": 10.2, "sco.1": 10.5, "sco.2": 10.1, "aut.1": 10.0, "sui.1": 10.1, "gre.1": 9.3, "den.1": 10.0, "swe.1": 10.4, "nor.1": 10.6, "ksa.1": 9.7, "jpn.1": 9.8, "aus.1": 10.7, "uefa.champions": 9.9, "uefa.europa": 9.8, "uefa.europa.conf": 9.7, "usa.1": 10.2, "mex.1": 9.8, "bra.1": 10.5, "arg.1": 9.9},
        "context_factors": {"⚖️ Равный матч (без поправки)": 1.00, "🔥 Явный фаворит дома (давление на ворота гостей)": 1.10, "🚀 Явный фаворит в гостях (ожидается открытая игра)": 1.06, "🛡️ Закрытый / низовой матч (оба играют от обороны)": 0.92},
    },
    "fouls": {
        "title": "⚽ Калькулятор тотала фолов (Сезон 2026/2027)",
        "history_file": "fouls_bets_history_v5.csv",
        "stat_keys": ("foulsCommitted", "fouls"),
        "nb_threshold": 1.03, "default_line": 24.5, "default_league_avg": 24.0, "default_team_avg": 12.0, "variance_mult": 1.3,
        "home_share": 0.50,
        "csv_required": {"team", "home_fouls", "away_fouls"}, "csv_league_col": "league",
        "csv_sample": "team,league,home_fouls,away_fouls,home_drawn,away_drawn,last_5\nTeam A,eng.1,13.5,14.2,11.8,12.0,14 12 15 13 14\nTeam B,eng.1,11.0,12.4,13.1,12.5,11 13 12 10 14",
        "csv_template_name": "fouls_template.csv", "csv_home_col": "home_fouls", "csv_away_col": "away_fouls",
        "csv_home_opp_col": "home_drawn", "csv_away_opp_col": "away_drawn", "csv_last_col": "last_5",
        "label_team_a": "фолы ДОМА за сезон", "label_team_b": "фолы В ГОСТЯХ за сезон",
        "label_opp_a": "Фолят НА {team_a} дома", "label_opp_b": "Фолят НА {team_b} в гостях",
        "label_opp_note_none": "ℹ️ «Фолят НА» не задано (= 0) — модель использует нормированную атаку без обороны.",
        "label_opp_note_one": "ℹ️ «Фолят НА» указано только для одной стороны — для второй используется собственная атака.",
        "label_last_a": "последние матчи (до 10, через пробел)", "label_last_b": "последние матчи (до 10, через пробел)",
        "label_league_avg": "Среднее фолов по лиге", "actual_col": "actual_fouls", "actual_col_label": "Фолы в матче",
        "match_context": False, "referee": True,
        "league_avg_map": {"eng.1": 23.5, "eng.2": 22.8, "eng.3": 23.2, "eng.4": 23.6, "esp.1": 24.8, "esp.2": 25.5, "ita.1": 24.6, "ita.2": 26.0, "ger.1": 22.6, "ger.2": 23.8, "ger.3": 24.4, "fra.1": 23.9, "fra.2": 24.5, "rus.1": 24.4, "ned.1": 21.8, "ned.2": 22.4, "por.1": 26.2, "tur.1": 26.0, "bel.1": 23.4, "sco.1": 23.2, "sco.2": 23.8, "aut.1": 24.8, "sui.1": 24.5, "gre.1": 26.4, "den.1": 22.5, "swe.1": 22.9, "nor.1": 22.2, "ksa.1": 22.8, "jpn.1": 21.5, "aus.1": 23.6, "uefa.champions": 22.4, "uefa.europa": 23.8, "uefa.europa.conf": 24.2, "usa.1": 23.6, "mex.1": 24.9, "bra.1": 26.8, "arg.1": 26.5},
        "context_factors": None,
    },
}

HISTORY_FIELDNAMES = (
    "sport", "datetime", "league_slug", "home_id", "away_id", "match", "referee", "match_context",
    "line", "odds_over", "odds_under", "a_home_season", "b_away_season", "a_last", "b_last", "weight_last",
    "a_mixed", "b_mixed", "lam", "variance", "dist_model", "p_over", "p_push", "p_under",
    "ev_over", "ev_under", "recommendation", "kelly_pct", "stake", "actual_corners", "actual_fouls", "result", "profit"
)
NUMERIC_COLS = {"line", "odds_over", "odds_under", "a_home_season", "b_away_season", "a_last", "b_last", "weight_last", "a_mixed", "b_mixed", "lam", "variance", "p_over", "p_push", "p_under", "ev_over", "ev_under", "kelly_pct", "stake", "profit"}
ACTUAL_COLS = {"actual_corners", "actual_fouls"}
def set_flash(level, msg):
    if "flash_queue" not in st.session_state: st.session_state["flash_queue"] = []
    q = st.session_state["flash_queue"]
    if (level, msg) not in q: q.append((level, msg))

def render_flash():
    if "flash_queue" in st.session_state:
        while st.session_state["flash_queue"]:
            level, msg = st.session_state["flash_queue"].pop(0)
            {"success": st.success, "info": st.info, "warning": st.warning, "error": st.error}.get(level, st.info)(msg)

def poisson_pmf(k, lam):
    if lam <= 0: return 1.0 if k == 0 else 0.0
    return math.exp(k * math.log(lam) - lam - math.lgamma(k + 1))

def neg_binom_pmf(k, lam, var, nb_threshold):
    if var is None or var <= lam * nb_threshold: return poisson_pmf(k, lam)
    p = lam / var
    r = min(5000.0, (lam ** 2) / max(var - lam, 1e-6))
    log_coeff = math.lgamma(k + r) - math.lgamma(k + 1) - math.lgamma(r)
    log_prob = log_coeff + r * math.log(p) + k * math.log(1.0 - p)
    return math.exp(min(log_prob, 700.0))

def get_pmf(k, lam, var, nb_threshold):
    return neg_binom_pmf(k, lam, var, nb_threshold) if (var is not None and var > lam * nb_threshold) else poisson_pmf(k, lam)

def get_cdf(k, lam, var, nb_threshold):
    return sum(get_pmf(i, lam, var, nb_threshold) for i in range(k + 1))

def calculate_probabilities(lam, line, nb_threshold, var=None):
    if float(line).is_integer():
        t = int(math.floor(line))
        p_push = get_pmf(t, lam, var, nb_threshold)
        p_under = get_cdf(t - 1, lam, var, nb_threshold) if t > 0 else 0.0
        p_over = max(0.0, 1.0 - p_under - p_push)
    else:
        p_push = 0.0
        p_under = get_cdf(int(math.floor(line)), lam, var, nb_threshold)
        p_over = max(0.0, 1.0 - p_under)
    return p_over, p_push, p_under

def ev_with_push(p_win, p_lose, odds): return p_win * (odds - 1.0) - p_lose
def kelly_with_push(p_win, p_lose, odds, p_push=0.0):
    if odds <= 1.0: return 0.0
    f0 = max(0.0, (p_win * (odds - 1.0) - p_lose) / (odds - 1.0))
    return min(1.0, f0 / (1.0 - p_push)) if f0 > 0.0 and 0.0 <= p_push < 1.0 else f0

def parse_series(raw_str):
    s = str(raw_str).strip().lower()
    if not s: raise ValueError("Пустая строка")
    if "," in s and "." in s: s = s.replace(",", " ")
    else:
        s = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)
        s = s.replace(",", ".")
    cleaned = re.sub(r"[^0-9.\-\s]", " ", s).strip()
    if not cleaned: raise ValueError("Пустая строка")
    nums = [float(x) for x in cleaned.split()]
    if not nums: raise ValueError("Нет чисел")
    mean_val = sum(nums) / len(nums)
    var_val = (sum((x - mean_val) ** 2 for x in nums) / (len(nums) - 1)) if len(nums) > 1 else None
    return mean_val, var_val

def _var(arr):
    if not arr or len(arr) < 2: return None
    m = sum(arr) / len(arr)
    return sum((x - m) ** 2 for x in arr) / (len(arr) - 1)
def _build_month_ranges(league_slug):
    now = datetime.now()
    y, m = (now.year, 1) if league_slug in CALENDAR_LEAGUES else ((now.year, 7) if now.month >= 7 else (now.year - 1, 7))
    ranges = []
    while (y, m) <= (now.year, now.month):
        last = calendar.monthrange(y, m)[1]
        end = now.day if (y == now.year and m == now.month) else last
        ranges.append(f"{y}{m:02d}01-{y}{m:02d}{end:02d}")
        m += 1
        if m > 12: m, y = 1, y + 1
    return ranges

def fetch_teams_espn(league_slug):
    try:
        resp = requests.get(f"{ESPN_BASE_URL}/{league_slug}/teams", headers=HEADERS, timeout=12)
        if resp.status_code != 200: return {}, f"HTTP {resp.status_code}"
        data = resp.json(); teams = {}
        sports = data.get("sports", ())
        if sports and sports[0].get("leagues"):
            for item in sports[0]["leagues"][0].get("teams", ()):
                t = item.get("team", {})
                if t.get("displayName") and t.get("id"): teams[t["displayName"]] = str(t["id"])
        if not teams and "teams" in data:
            for item in data.get("teams", ()):
                t = item.get("team", item)
                if t.get("displayName") and t.get("id"): teams[t["displayName"]] = str(t["id"])
        return (dict(sorted(teams.items())), None) if teams else ({}, "Пустой список команд")
    except Exception as e: return {}, str(e)

def _sched_completed_ids(sched_json, league_slug):
    events = sorted(sched_json.get("events", ()), key=lambda x: x.get("date", ""))
    is_uefa = league_slug.startswith("uefa."); root = league_slug.split(".")[0] + "."; ids = []
    for ev in events:
        comps = ev.get("competitions", ())
        if not comps or not comps[0].get("status", {}).get("type", {}).get("completed"): continue
        ev_league = ev.get("league", {}).get("slug", league_slug)
        if is_uefa and not str(ev_league).startswith(root): continue
        if not is_uefa and ev_league != league_slug: continue
        if ev.get("id"): ids.append(ev["id"])
    return ids

def _extract_stat_from_boxscore(s_data, stat_keys):
    out = {}
    for t_box in s_data.get("boxscore", {}).get("teams", ()):
        tid = str(t_box.get("team", {}).get("id")); ha = t_box.get("homeAway", "")
        for stat in t_box.get("statistics", ()):
            if stat.get("name") in stat_keys:
                try: out[tid] = {"value": float(stat.get("displayValue", 0)), "home_away": ha}
                except Exception: pass
                break
    return out

@st.cache_data(ttl=1800)
def fetch_team_stats_espn(league_slug, team_id, is_home_target, stat_keys):
    try:
        resp = requests.get(f"{ESPN_BASE_URL}/{league_slug}/teams/{team_id}/schedule", headers=HEADERS, timeout=15)
        sched = resp.json()
    except Exception as e:
        return {"error": str(e), "found_games": 0}
    if resp.status_code != 200:
        return {"error": f"HTTP {resp.status_code}", "found_games": 0}
    completed_ids = _sched_completed_ids(sched, league_slug)
    def get_game(ev_id):
        try:
            s_resp = requests.get(f"{ESPN_BASE_URL}/{league_slug}/summary", params={"event": ev_id}, headers=HEADERS, timeout=12)
            if s_resp.status_code != 200: return None
            data = _extract_stat_from_boxscore(s_resp.json(), stat_keys)
            if str(team_id) not in data: return None
            own = data[str(team_id)]["value"]; opp = next((v["value"] for tid, v in data.items() if tid != str(team_id)), None)
            return (own, opp, data[str(team_id)]["home_away"] == "home")
        except Exception: return None
    with ThreadPoolExecutor(max_workers=MAX_WORKERS_TEAM) as ex: results = list(ex.map(get_game, completed_ids))
    venue_own, venue_opp, all_own, all_totals = [], [], [], []
    for item in results:
        if item:
            own, opp, is_home = item
            all_own.append(own)
            if opp is not None: all_totals.append(own + opp)
            if is_home == is_home_target:
                venue_own.append(own)
                if opp is not None: venue_opp.append(opp)
    season_avg = (sum(venue_own) / len(venue_own) if venue_own else (sum(all_own) / len(all_own) if all_own else None))
    season_avg_all = (sum(all_own) / len(all_own)) if all_own else None
    opp_avg = sum(venue_opp) / len(venue_opp) if venue_opp else 0.0
    season_var = _var(all_own)
    last10_var = _var(all_own[-10:]) if len(all_own) >= 10 else None
    var_use = max([v for v in (season_var, last10_var) if v is not None], default=None)
    return {"season_avg": round(season_avg, 2) if season_avg is not None else None,
            "season_avg_all": round(season_avg_all, 2) if season_avg_all is not None else None,
            "opp_avg": round(opp_avg, 2), "last_10": all_own[-10:], "last_10_totals": all_totals[-10:],
            "found_games": len(all_own), "venue_games": len(venue_own),
            "season_var": round(var_use, 3) if var_use is not None else None}

@st.cache_data(ttl=1800)
def fetch_season_league_avg(league_slug, fallback_avg, stat_keys):
    try:
        sb_url = f"{ESPN_BASE_URL}/{league_slug}/scoreboard"; month_ranges = _build_month_ranges(league_slug)
        def fetch_ids(dr):
            try:
                r = requests.get(sb_url, params={"dates": dr, "limit": 1000}, headers=HEADERS, timeout=12)
                if r.status_code != 200: return []
                return [ev["id"] for ev in r.json().get("events", ()) if ev.get("competitions") and ev["competitions"][0].get("status", {}).get("type", {}).get("completed") and ev.get("id")]
            except Exception: return []
        with ThreadPoolExecutor(max_workers=MAX_WORKERS_MONTHS) as ex: month_results = list(ex.map(fetch_ids, month_ranges))
        completed_ids = list(dict.fromkeys(i for sub in month_results for i in sub if i))
        if len(completed_ids) < 10: return fallback_avg, 0
        def get_total(ev_id):
            try:
                r = requests.get(f"{ESPN_BASE_URL}/{league_slug}/summary", params={"event": ev_id}, headers=HEADERS, timeout=12)
                if r.status_code != 200: return None
                data = _extract_stat_from_boxscore(r.json(), stat_keys)
                if len(data) != 2: return None
                t = sum(v["value"] for v in data.values()); return t if t > 0 else None
            except Exception: return None
        with ThreadPoolExecutor(max_workers=MAX_WORKERS_LEAGUE) as ex: results = list(ex.map(get_total, completed_ids))
        totals = [x for x in results if x is not None]
        return (round(sum(totals) / len(totals), 2), len(totals)) if len(totals) >= 10 else (fallback_avg, 0)
    except Exception: return fallback_avg, 0

def _fbref_get_html(url):
    """Скачивает страницу FBref: сначала curl_cffi с имитацией Chrome (обход TLS-отпечатка Cloudflare),
    затем обычный requests как резерв. Возвращает (html, error)."""
    time.sleep(1.5)
    cf_err = ""
    try:
        from curl_cffi import requests as curl_requests
        try:
            r = curl_requests.get(url, headers=HEADERS, timeout=20, impersonate="chrome")
            if r.status_code == 200:
                return r.text, None
            cf_err = "403 Cloudflare (curl_cffi)" if r.status_code == 403 else f"HTTP {r.status_code} (curl_cffi)"
        except Exception as e:
            cf_err = f"curl_cffi: {e}"
    except ImportError:
        cf_err = "curl_cffi не установлен (pip install curl_cffi)"
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code == 200:
            return r.text, None
        return "", f"{cf_err}; HTTP {r.status_code} (requests)"
    except Exception as e:
        return "", f"{cf_err}; {e}"

@st.cache_data(ttl=3600)
def fetch_league_table_fbref(league_slug, sport):
    url = FBREF_LEAGUES_MAP.get(league_slug)
    if not url: return pd.DataFrame(), "нет в карте"
    try:
        html, err = _fbref_get_html(url)
        if err: return pd.DataFrame(), err
        tables = pd.read_html(html.replace("<!--", "").replace("-->", ""))
        need, cols = ({"Squad", "90s", "CK"}, ("Squad", "90s", "CK")) if sport == "corners" else ({"Squad", "90s", "Fls", "Fld"}, ("Squad", "90s", "Fls", "Fld"))
        for df in tables:
            if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.droplevel(0)
            if need.issubset(df.columns):
                res = df.loc[:, cols].copy(); res = res[res.get("Squad") != "Squad"]
                for c in cols[1:]: res[c] = pd.to_numeric(res.get(c), errors="coerce")
                res = res.dropna(subset=cols[1:]); res = res[res["90s"] > 0]
                if not res.empty:
                    if sport == "corners": res["avg"] = (res["CK"] / res["90s"]).round(2); res["opp_avg"] = 0.0
                    else: res["avg"] = (res["Fls"] / res["90s"]).round(2); res["opp_avg"] = (res["Fld"] / res["90s"]).round(2)
                    return res.drop_duplicates(subset=("Squad",), keep="first"), None
        return pd.DataFrame(), "таблица не найдена"
    except Exception as e: return pd.DataFrame(), str(e)

def get_team_fbref_fallback(league_slug, team_name, sport):
    df, err = fetch_league_table_fbref(league_slug, sport)
    if df.empty: return None, err
    matches = difflib.get_close_matches(team_name, df["Squad"].astype(str).tolist(), n=1, cutoff=0.45)
    if not matches: return None, "команда не найдена"
    row = df[df["Squad"] == matches[0]].iloc[0]
    return {"matched_name": matches[0], "season_avg": float(row["avg"]), "opp_avg": float(row["opp_avg"]), "games": int(round(row["90s"]))}, None

@st.cache_data(ttl=1800)
def fetch_match_result_espn(league_slug, home_id, away_id, saved_dt_str, stat_keys, home_name="", away_name=""):
    if not str(league_slug).strip() or str(league_slug).lower() == "nan":
        return None
    l_slug = str(league_slug).strip()
    h_clean = str(home_id).strip().split(".")[0] if home_id is not None else ""
    a_clean = str(away_id).strip().split(".")[0] if away_id is not None else ""
    dt_clean = str(saved_dt_str).strip() if saved_dt_str is not None else ""
    if dt_clean.lower() in ("", "nan") or not l_slug:
        return None
    if (not h_clean or h_clean.lower() == "nan") and home_name:
        teams, _ = fetch_teams_espn(l_slug)
        if teams:
            m = difflib.get_close_matches(home_name, list(teams.keys()), n=1, cutoff=0.55)
            if m: h_clean = teams[m[0]]
    if (not a_clean or a_clean.lower() == "nan") and away_name:
        teams, _ = fetch_teams_espn(l_slug)
        if teams:
            m = difflib.get_close_matches(away_name, list(teams.keys()), n=1, cutoff=0.55)
            if m: a_clean = teams[m[0]]
    if not h_clean or h_clean.lower() == "nan" or not a_clean or a_clean.lower() == "nan":
        return None
    try:
        saved_date = next((datetime.strptime(dt_clean[:10], f).date() for f in ("%Y-%m-%d", "%d.%m.%Y", "%Y/%m/%d") if _can_parse(dt_clean[:10], f)), None)
        if not saved_date: return None
        resp = requests.get(f"{ESPN_BASE_URL}/{l_slug}/teams/{h_clean}/schedule", headers=HEADERS, timeout=12)
        if resp.status_code != 200: return None
        target_ev_id = None
        for ev in resp.json().get("events", ()):
            comps = ev.get("competitions", ())
            if not comps or not comps[0].get("status", {}).get("type", {}).get("completed"): continue
            ev_date_str = ev.get("date", "")[:10]
            if ev_date_str:
                try:
                    if abs((datetime.strptime(ev_date_str, "%Y-%m-%d").date() - saved_date).days) > 10: continue
                except Exception: continue
            competitors = comps[0].get("competitors", ())
            if any(str(c.get("team", {}).get("id")) == h_clean and c.get("homeAway") == "home" for c in competitors) and any(str(c.get("team", {}).get("id")) == a_clean and c.get("homeAway") == "away" for c in competitors):
                target_ev_id = ev.get("id"); break
        if not target_ev_id: return None
        s_resp = requests.get(f"{ESPN_BASE_URL}/{l_slug}/summary", params={"event": target_ev_id}, headers=HEADERS, timeout=12)
        if s_resp.status_code != 200: return None
        data = _extract_stat_from_boxscore(s_resp.json(), stat_keys)
        return round(sum(v["value"] for v in data.values()), 1) if len(data) == 2 else None
    except Exception: return None

def _can_parse(s, fmt):
    try: datetime.strptime(s, fmt); return True
    except Exception: return False

@st.cache_data(ttl=86400)
def _team_league_index():
    idx = {}
    def _one(slug):
        teams, _ = fetch_teams_espn(slug)
        return slug, list(teams.keys())
    with ThreadPoolExecutor(max_workers=MAX_WORKERS_LEAGUE) as ex:
        for slug, names in ex.map(_one, list(LEAGUES_MAP.values())):
            for n in names:
                idx.setdefault(n, slug)
    return idx

def find_league_by_team_name(team_name):
    try:
        idx = _team_league_index()
        if idx:
            m = difflib.get_close_matches(str(team_name), list(idx.keys()), n=1, cutoff=0.5)
            if m: return idx[m[0]]
    except Exception:
        pass
    return None

def normalize_history_df(df):
    df = df.loc[:, ~df.columns.duplicated()].copy()
    for col in HISTORY_FIELDNAMES:
        if col not in df.columns:
            df[col] = float("nan") if col in ACTUAL_COLS else (0.0 if col in NUMERIC_COLS else ("PENDING" if col == "result" else ""))
    for col in NUMERIC_COLS: df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    for col in ACTUAL_COLS: df[col] = pd.to_numeric(df[col], errors="coerce")
    df["result"] = df["result"].astype(object).where(df["result"].notna(), "PENDING").astype(str).replace({"nan": "PENDING", "<NA>": "PENDING", "None": "PENDING", "": "PENDING"})
    for col in HISTORY_FIELDNAMES:
        if col not in NUMERIC_COLS and col not in ACTUAL_COLS and col != "result":
            df[col] = df[col].astype(object).where(df[col].notna(), "").astype(str).replace({"nan": "", "<NA>": "", "None": ""})
    return df.loc[:, HISTORY_FIELDNAMES].copy()

def load_history(path, sport):
    key = f"history_df_{sport}"
    if key in st.session_state: return st.session_state[key]
    if os.path.isfile(path):
        try:
            df = normalize_history_df(pd.read_csv(path, encoding="utf-8-sig"))
            st.session_state[key] = df; return df
        except Exception as e: set_flash("warning", f"Ошибка чтения истории: {e}")
    empty = normalize_history_df(pd.DataFrame(columns=HISTORY_FIELDNAMES))
    st.session_state[key] = empty; return empty

def save_history_df(df, path, sport):
    df = normalize_history_df(df)
    for col in ("stake", "profit", "kelly_pct"): df[col] = df[col].round(2)
    st.session_state[f"history_df_{sport}"] = df
    try: df.to_csv(path, index=False, encoding="utf-8-sig")
    except Exception as e: set_flash("warning", f"Не удалось записать файл: {e}")

def detect_sport_from_csv(df):
    cols = set(df.columns)
    if {"home_corners", "away_corners"} & cols: return "corners"
    if {"home_fouls", "away_fouls"} & cols: return "fouls"
    if "actual_corners" in df.columns and pd.to_numeric(df["actual_corners"], errors="coerce").notna().any(): return "corners"
    if "actual_fouls" in df.columns and pd.to_numeric(df["actual_fouls"], errors="coerce").notna().any(): return "fouls"
    return None

def history_path(sport): return os.path.join(BASE_DIR, SPORT_CONFIG[sport]["history_file"])
# --- SIDEBAR ---
with st.sidebar:
    st.header("⚙️ Вид спорта")
    sport_choice = st.radio("Выберите рынок:", ("corners", "fouls"), format_func=lambda s: "🚩 Угловые" if s == "corners" else "⚽ Фолы", key="sport_choice")
    cfg = SPORT_CONFIG[sport_choice]

st.title("📊 Калькулятор тоталов: угловые и фолы (2026/2027)")
render_flash()

with st.sidebar:
    st.divider(); st.header("📁 Своя база (CSV)")
    st.caption(f"Обязательные колонки: {', '.join(sorted(cfg['csv_required']))}. Опционально: {cfg['csv_league_col']} (slug, напр. eng.1), {cfg['csv_home_opp_col']}, {cfg['csv_away_opp_col']}, {cfg['csv_last_col']} (или last_10).")
    uploaded_csv = st.file_uploader("Загрузить таблицу", type=("csv",), key=f"csv_{sport_choice}")
    st.download_button("📄 Скачать шаблон CSV", cfg["csv_sample"].encode("utf-8"), cfg["csv_template_name"], "text/csv")
    st.divider()
    if st.button("🔄 Сбросить кэш данных (ESPN/FBref)", use_container_width=True):
        st.cache_data.clear(); set_flash("info", "Кэш очищен."); st.rerun()
    st.warning("⚠️ **Streamlit Cloud:** история не сохраняется между визитами. Скачивайте CSV после каждого расчёта.", icon="⚠️")

tab_calc, tab_hist = st.tabs(("📊 Новый расчет", "📜 История и статистика"))

# --- CALC TAB ---
with tab_calc:
    # Ключи session_state изолированы по виду спорта (суффикс _corners / _fouls)
    for k, v in {
        f"team_a_{sport_choice}": "Home Team", f"team_b_{sport_choice}": "Away Team",
        f"league_slug_{sport_choice}": "", f"home_id_{sport_choice}": "", f"away_id_{sport_choice}": "",
        f"a_totals_{sport_choice}": [], f"b_totals_{sport_choice}": [],
        f"league_avg_source_{sport_choice}": "база",
    }.items():
        if k not in st.session_state: st.session_state[k] = v
    for sp in ("corners", "fouls"):
        sc = SPORT_CONFIG[sp]
        for key, val in {
            f"a_season_{sp}": sc["default_team_avg"],
            f"b_season_{sp}": sc["default_team_avg"],
            f"a_last_str_{sp}": str(sc["default_team_avg"]),
            f"b_last_str_{sp}": str(sc["default_team_avg"]),
            f"a_opp_{sp}": 0.0, f"b_opp_{sp}": 0.0,
            f"league_avg_{sp}": sc["default_league_avg"],
        }.items():
            if key not in st.session_state: st.session_state[key] = val
        if f"a_season_var_{sp}" not in st.session_state: st.session_state[f"a_season_var_{sp}"] = None
        if f"b_season_var_{sp}" not in st.session_state: st.session_state[f"b_season_var_{sp}"] = None
        if f"match_context_{sp}" not in st.session_state:
            cf = sc["context_factors"]
            st.session_state[f"match_context_{sp}"] = (list(cf.keys())[0] if cf else "")
        if f"referee_{sp}" not in st.session_state: st.session_state[f"referee_{sp}"] = ""
        if f"ref_avg_{sp}" not in st.session_state: st.session_state[f"ref_avg_{sp}"] = sc["default_league_avg"]
        if f"use_context_{sp}" not in st.session_state: st.session_state[f"use_context_{sp}"] = True
        if f"use_ref_{sp}" not in st.session_state: st.session_state[f"use_ref_{sp}"] = True
        if f"shrink_{sp}" not in st.session_state: st.session_state[f"shrink_{sp}"] = 0.05
        if f"line_{sp}" not in st.session_state: st.session_state[f"line_{sp}"] = sc["default_line"]
        if f"odds_o_{sp}" not in st.session_state: st.session_state[f"odds_o_{sp}"] = 1.90
        if f"odds_u_{sp}" not in st.session_state: st.session_state[f"odds_u_{sp}"] = 1.90
        if f"bank_{sp}" not in st.session_state: st.session_state[f"bank_{sp}"] = 10000.0

    def sget(key): return st.session_state.get(f"{key}_{sport_choice}")
    def sset(key, val): st.session_state[f"{key}_{sport_choice}"] = val

    st.subheader("1. Источник статистики")
    source_mode = st.radio("Способ ввода:", ("🌐 Автозагрузка онлайн (ESPN + резерв FBref)", "📁 Из загруженного CSV-файла", "✍️ Ручной ввод данных"), horizontal=True, key=f"source_{sport_choice}")

    if source_mode == "🌐 Автозагрузка онлайн (ESPN + резерв FBref)":
        try:
            sel_league_name = st.selectbox("Выберите лигу", list(LEAGUES_MAP.keys()), key=f"league_{sport_choice}")
            league_slug = LEAGUES_MAP.get(sel_league_name, "eng.1")
            teams, teams_err = fetch_teams_espn(league_slug)
            if teams_err: st.warning(f"Ошибка: {teams_err}")
            elif not teams: st.warning("Список команд недоступен.")
            else:
                col_t1, col_t2, col_btn = st.columns((2, 2, 1))
                sel_home = col_t1.selectbox("Хозяева (Команда A)", list(teams.keys()), index=0, key=f"home_{sport_choice}")
                sel_away = col_t2.selectbox("Гости (Команда B)", list(teams.keys()), index=min(1, len(teams) - 1), key=f"away_{sport_choice}")
                col_btn.write(""); col_btn.write("")
                if col_btn.button("📥 Загрузить данные", use_container_width=True, key=f"load_{sport_choice}"):
                    if sel_home == sel_away: st.warning("Выберите разные команды.")
                    else:
                        with st.spinner("Собираем статистику..."):
                            stat_keys = cfg["stat_keys"]
                            prof_a = fetch_team_stats_espn(league_slug, teams[sel_home], True, stat_keys)
                            prof_b = fetch_team_stats_espn(league_slug, teams[sel_away], False, stat_keys)
                            esp_err = prof_a.get("error") or prof_b.get("error")
                            if esp_err: set_flash("warning", f"⚠️ ESPN недоступен ({esp_err}) — пробуем резерв FBref.")
                            fallback_val = cfg["league_avg_map"].get(league_slug, cfg["default_league_avg"])
                            live_l_avg, total_l_games = fetch_season_league_avg(league_slug, fallback_val, stat_keys)
                            st.session_state[f"league_slug_{sport_choice}"] = league_slug
                            st.session_state[f"home_id_{sport_choice}"] = teams[sel_home]
                            st.session_state[f"away_id_{sport_choice}"] = teams[sel_away]
                            st.session_state[f"team_a_{sport_choice}"] = sel_home
                            st.session_state[f"team_b_{sport_choice}"] = sel_away
                            sset("league_avg", live_l_avg)
                            st.session_state[f"league_avg_source_{sport_choice}"] = (f"ESPN, {total_l_games} игр" if total_l_games > 0 else "база")
                            if not str(sget("referee") or "").strip():
                                sset("ref_avg", live_l_avg)
                            ok_a, ok_b = (prof_a and prof_a.get("found_games", 0) > 0 and prof_a.get("season_avg") is not None), (prof_b and prof_b.get("found_games", 0) > 0 and prof_b.get("season_avg") is not None)
                            if ok_a and ok_b:
                                sset("a_season", prof_a["season_avg"]); sset("b_season", prof_b["season_avg"])
                                sset("a_opp", prof_a["opp_avg"]); sset("b_opp", prof_b["opp_avg"])
                                sset("a_last_str", " ".join(str(int(x)) for x in prof_a["last_10"]) if prof_a["last_10"] else str(prof_a["season_avg"]))
                                sset("b_last_str", " ".join(str(int(x)) for x in prof_b["last_10"]) if prof_b["last_10"] else str(prof_b["season_avg"]))
                                st.session_state[f"a_totals_{sport_choice}"] = prof_a["last_10_totals"]
                                st.session_state[f"b_totals_{sport_choice}"] = prof_b["last_10_totals"]
                                sset("a_season_var", prof_a.get("season_var"))
                                sset("b_season_var", prof_b.get("season_var"))
                                set_flash(
                                    "success",
                                    f"✅ ESPN: {sel_home} — {prof_a.get('found_games', 0)} игр "
                                    f"(дома: {prof_a.get('venue_games', 0)}), {sel_away} — {prof_b.get('found_games', 0)} игр "
                                    f"(в гостях: {prof_b.get('venue_games', 0)}) | "
                                    f"Среднее лиги: {live_l_avg} ({'ESPN, ' + str(total_l_games) + ' игр' if total_l_games > 0 else 'база'})"
                                )
                            else:
                                fb_a, err_fb_a = get_team_fbref_fallback(league_slug, sel_home, sport_choice)
                                fb_b, err_fb_b = get_team_fbref_fallback(league_slug, sel_away, sport_choice)
                                if fb_a and fb_b:
                                    sset("a_season", fb_a["season_avg"]); sset("b_season", fb_b["season_avg"])
                                    sset("a_opp", fb_a["opp_avg"]); sset("b_opp", fb_b["opp_avg"])
                                    sset("a_last_str", str(fb_a["season_avg"])); sset("b_last_str", str(fb_b["season_avg"]))
                                    sset("a_season_var", None); sset("b_season_var", None)
                                    set_flash("info", f"ℹ️ FBref (резерв): {fb_a['matched_name']} ({fb_a['games']} игр) и {fb_b['matched_name']} ({fb_b['games']} игр).")
                                else:
                                    espn_note = (f"ESPN: {sel_home} {prof_a.get('found_games', 0) if prof_a else 0} игр, {sel_away} {prof_b.get('found_games', 0) if prof_b else 0} игр")
                                    reason = err_fb_a or err_fb_b or "нет данных"
                                    set_flash("warning", f"⚠️ {espn_note}; FBref: {reason} — подставлены базовые значения.")
                        st.rerun()
        except Exception as e: st.error(f"Ошибка: {e}")
    elif source_mode == "📁 Из загруженного CSV-файла":
        if uploaded_csv is not None:
            try:
                uploaded_csv.seek(0); custom_df = pd.read_csv(uploaded_csv)
                if not cfg["csv_required"].issubset(custom_df.columns): st.error("Нет обязательных колонок.")
                else:
                    c_teams = custom_df["team"].astype(str).tolist()
                    col_c1, col_c2, col_cbtn = st.columns((2, 2, 1))
                    c_home = col_c1.selectbox("Хозяева из CSV", c_teams, index=0, key=f"csv_home_{sport_choice}")
                    c_away = col_c2.selectbox("Гости из CSV", c_teams, index=min(1, len(c_teams) - 1), key=f"csv_away_{sport_choice}")
                    col_cbtn.write(""); col_cbtn.write("")
                    if col_cbtn.button("📥 Подставить из CSV", use_container_width=True, key=f"csv_load_{sport_choice}"):
                        row_a, row_b = custom_df[custom_df["team"] == c_home].iloc[0], custom_df[custom_df["team"] == c_away].iloc[0]
                        csv_league = "" if cfg["csv_league_col"] not in custom_df.columns else ("" if pd.isna(row_a.get(cfg["csv_league_col"], "")) else str(row_a.get(cfg["csv_league_col"], "")).strip())
                        def _pool_mean(series):
                            num = pd.to_numeric(series, errors="coerce").dropna()
                            return float(num.mean()) if len(num) else None
                        if csv_league and csv_league in cfg["league_avg_map"]:
                            l_avg_csv, l_avg_src = round(cfg["league_avg_map"][csv_league], 1), "карта лиг"
                        else:
                            pool = custom_df
                            if csv_league:
                                pool = custom_df[custom_df[cfg["csv_league_col"]].astype(str).str.strip() == csv_league]
                            mh, ma = _pool_mean(pool[cfg["csv_home_col"]]), _pool_mean(pool[cfg["csv_away_col"]])
                            if mh is not None and ma is not None and len(pool) >= 4:
                                l_avg_csv, l_avg_src = round(mh + ma, 1), f"среднее по {len(pool)} командам CSV"
                            else:
                                l_avg_csv, l_avg_src = round(float(row_a[cfg["csv_home_col"]]) + float(row_b[cfg["csv_away_col"]]), 1), "две команды CSV"
                        def _last_of(row):
                            for col in (cfg["csv_last_col"], "last_10"):
                                if col in custom_df.columns and col in row.index and pd.notna(row.get(col)) and str(row.get(col)).strip():
                                    return str(row.get(col))
                            return str(row[cfg["csv_home_col"]])
                        st.session_state[f"league_slug_{sport_choice}"] = csv_league
                        st.session_state[f"home_id_{sport_choice}"] = ""
                        st.session_state[f"away_id_{sport_choice}"] = ""
                        st.session_state[f"team_a_{sport_choice}"] = c_home
                        st.session_state[f"team_b_{sport_choice}"] = c_away
                        st.session_state[f"a_totals_{sport_choice}"] = []; st.session_state[f"b_totals_{sport_choice}"] = []
                        sset("a_season", float(row_a[cfg["csv_home_col"]])); sset("b_season", float(row_b[cfg["csv_away_col"]]))
                        sset("a_opp", float(row_a.get(cfg["csv_home_opp_col"], 0.0) or 0.0)); sset("b_opp", float(row_b.get(cfg["csv_away_opp_col"], 0.0) or 0.0))
                        sset("a_last_str", _last_of(row_a))
                        sset("b_last_str", _last_of(row_b))
                        sset("league_avg", l_avg_csv)
                        st.session_state[f"league_avg_source_{sport_choice}"] = f"CSV ({l_avg_src})"
                        sset("a_season_var", None); sset("b_season_var", None)
                        if not str(sget("referee") or "").strip():
                            sset("ref_avg", l_avg_csv)
                        set_flash("success", f"✅ CSV: {c_home} и {c_away} подставлены. Среднее лиги: {l_avg_csv} ({l_avg_src})."); st.rerun()
            except Exception as e: st.error(f"Ошибка CSV: {e}")
        else: st.info("Загрузите CSV в боковом меню.")
    else:
        if st.session_state.get(f"_prev_source_{sport_choice}") != source_mode:
            sset("a_season_var", None); sset("b_season_var", None)
            st.session_state[f"_prev_source_{sport_choice}"] = source_mode
        st.info("Ручной ввод.")

    st.subheader("2. Параметры матча")
    c1, c2, c3 = st.columns(3)
    with c1:
        team_a = st.text_input("Команда A (Хозяева)", key=f"team_a_{sport_choice}")
        a_season = st.number_input(f"{team_a}: {cfg['label_team_a']}", min_value=0.0, step=0.1, key=f"a_season_{sport_choice}")
        a_last_raw = st.text_input(f"{team_a}: {cfg['label_last_a']}", key=f"a_last_str_{sport_choice}")
        a_opp = st.number_input(cfg["label_opp_a"].format(team_a=team_a), min_value=0.0, step=0.1, key=f"a_opp_{sport_choice}")
    with c2:
        team_b = st.text_input("Команда B (Гости)", key=f"team_b_{sport_choice}")
        b_season = st.number_input(f"{team_b}: {cfg['label_team_b']}", min_value=0.0, step=0.1, key=f"b_season_{sport_choice}")
        b_last_raw = st.text_input(f"{team_b}: {cfg['label_last_b']}", key=f"b_last_str_{sport_choice}")
        b_opp = st.number_input(cfg["label_opp_b"].format(team_b=team_b), min_value=0.0, step=0.1, key=f"b_opp_{sport_choice}")
    with c3:
        w_last = st.slider("Вес последних матчей", 0.0, 1.0, 0.4, 0.05, key=f"w_last_{sport_choice}")
        league_avg = st.number_input(cfg["label_league_avg"], min_value=1.0, step=0.5, key=f"league_avg_{sport_choice}")
        st.caption(f"Источник: **{st.session_state.get(f'league_avg_source_{sport_choice}', 'база')}**")
        if cfg["match_context"]:
            match_context = st.selectbox("Сценарий", list(cfg["context_factors"].keys()), key=f"match_context_{sport_choice}")
            use_context = st.checkbox("Применять поправку сценария", value=True, key=f"use_context_{sport_choice}")
            context_mult = cfg["context_factors"].get(match_context, 1.0) if use_context else 1.0
            st.caption(f"Коэффициент: **×{context_mult:.2f}**")
        else: match_context, context_mult = "", 1.0
        if cfg["referee"]:
            referee = st.text_input("Судья (необязательно)", key=f"referee_{sport_choice}")
            ref_avg = st.number_input("Средние фолы при судье", min_value=1.0, step=0.5, key=f"ref_avg_{sport_choice}")
            use_ref = st.checkbox("Учитывать судью (аддитивно)", value=True, key=f"use_ref_{sport_choice}")
        else: referee, ref_avg, use_ref = "", league_avg, False
        shrink_k = st.slider("Сглаживание к среднему лиги (0 = выкл)", 0.0, 0.2, 0.05, 0.01, key=f"shrink_{sport_choice}")
    st.subheader("3. Линия букмекера и банк")
    b1, b2, b3, b4 = st.columns(4)
    line = b1.number_input("Линия", min_value=0.5, value=cfg["default_line"], step=0.5, key=f"line_{sport_choice}")
    odds_o = b2.number_input("БОЛЬШЕ", min_value=1.01, value=1.90, step=0.01, key=f"odds_o_{sport_choice}")
    odds_u = b3.number_input("МЕНЬШЕ", min_value=1.01, value=1.90, step=0.01, key=f"odds_u_{sport_choice}")
    bank = b4.number_input("Банк", min_value=0.0, value=10000.0, step=500.0, key=f"bank_{sport_choice}")

    try:
        a_last, a_var = parse_series(a_last_raw); b_last, b_var = parse_series(b_last_raw)
        safe_l_avg = max(league_avg, 1.0)
        home_share = float(cfg.get("home_share", 0.50))
        away_share = 1.0 - home_share
        base_home = safe_l_avg * home_share
        base_away = safe_l_avg * away_share
        ref_delta = ((ref_avg - safe_l_avg) * 0.6) if (cfg["referee"] and use_ref and referee.strip()) else 0.0
        a_mixed = a_season * (1 - w_last) + a_last * w_last; b_mixed = b_season * (1 - w_last) + b_last * w_last
        att_a = a_mixed / base_home if base_home > 0 else 1.0
        att_b = b_mixed / base_away if base_away > 0 else 1.0
        if a_opp > 0 and b_opp > 0:
            def_b = min(3.0, max(0.25, b_opp / base_home))
            def_a = min(3.0, max(0.25, a_opp / base_away))
            exp_a = (att_a * def_b) * base_home
            exp_b = (att_b * def_a) * base_away
            opp_note = f"✅ Нормированная модель: атака × оборона (home_share={home_share:.2f})."
        elif a_opp > 0 or b_opp > 0:
            if b_opp > 0:
                exp_a = (att_a * min(3.0, max(0.25, b_opp / base_home))) * base_home
            else:
                exp_a = a_mixed
            if a_opp > 0:
                exp_b = (att_b * min(3.0, max(0.25, a_opp / base_away))) * base_away
            else:
                exp_b = b_mixed
            opp_note = cfg["label_opp_note_one"]
        else:
            exp_a = att_a * base_home
            exp_b = att_b * base_away
            opp_note = cfg["label_opp_note_none"]
        base_lam = exp_a + exp_b
        # Линейное сглаживание к среднему лиги (симметрично для верховых и низовых)
        lam = base_lam * (1.0 - shrink_k) + safe_l_avg * shrink_k
        lam = max(0.1, lam * context_mult + ref_delta)
        # Дисперсия тоталов: приоритет — реальные тоталы матчей, затем дисперсия сезона (ESPN),
        # затем дисперсия последних матчей из полей ввода, в крайнем случае — a_mixed * variance_mult
        a_tots = st.session_state.get(f"a_totals_{sport_choice}", []) or []
        b_tots = st.session_state.get(f"b_totals_{sport_choice}", []) or []
        if len(a_tots) >= 2 and len(b_tots) >= 2:
            var_totals = _var(a_tots + b_tots)
            auto_var = var_totals if var_totals is not None else ((a_mixed + b_mixed) * cfg["variance_mult"])
            var_source = f"тоталы (n={len(a_tots) + len(b_tots)})"
        else:
            var_a = st.session_state.get(f"a_season_var_{sport_choice}")
            if var_a is None:
                var_a = a_var
            var_b = st.session_state.get(f"b_season_var_{sport_choice}")
            if var_b is None:
                var_b = b_var
            vm = cfg["variance_mult"]
            auto_var = ((var_a if var_a is not None else a_mixed * vm) +
                        (var_b if var_b is not None else b_mixed * vm))
            var_source = "дисперсии сторон (сезон / последние матчи)"
        nb_thr = cfg["nb_threshold"]; use_nb = auto_var > lam * nb_thr; dist_name = "NegBin" if use_nb else "Poisson"
        p_o, p_p, p_u = calculate_probabilities(lam, line, nb_thr, auto_var if use_nb else None)
        ev_o, ev_u = ev_with_push(p_o, p_u, odds_o), ev_with_push(p_u, p_o, odds_u)
        k_o, k_u = kelly_with_push(p_o, p_u, odds_o, p_p), kelly_with_push(p_u, p_o, odds_u, p_p)
        if ev_o > 0 and ev_o > ev_u: rec, k_pct = f"OVER {line}", min(MAX_STAKE_PCT, k_o * KELLY_FRACTION * 100)
        elif ev_u > 0 and ev_u > ev_o: rec, k_pct = f"UNDER {line}", min(MAX_STAKE_PCT, k_u * KELLY_FRACTION * 100)
        else: rec, k_pct = "SKIP", 0.0
        stake = bank * k_pct / 100 if bank > 0 else 0.0
        st.divider()
        if opp_note: st.caption(opp_note)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Тотал (λ)", f"{lam:.2f}", f"{dist_name} (σ²={auto_var:.1f}, {var_source})")
        m2.metric(f"OVER {line}", f"{p_o * 100:.1f}%", f"EV: {ev_o:+.3f}")
        m3.metric(f"UNDER {line}", f"{p_u * 100:.1f}%", f"EV: {ev_u:+.3f}")
        m4.metric("РЕКОМЕНДАЦИЯ", rec, f"Ставка: {k_pct:.1f}% ({stake:.2f})")

        with st.expander("📊 Распределение вероятностей (PMF)", expanded=False):
            max_k = int(lam * 2.5) + 5
            ks = list(range(0, max_k))
            probs = [get_pmf(k, lam, auto_var if use_nb else None, nb_thr) * 100.0 for k in ks]
            line_int = int(math.floor(line))

            def _zone(k):
                if float(line).is_integer():
                    if k == line_int:
                        return "PUSH"
                    return "OVER" if k > line_int else "UNDER"
                return "OVER" if k > line else "UNDER"

            df_pmf = pd.DataFrame({
                "Исход": ks,
                "Вероятность (%)": [round(p, 2) for p in probs],
                "Тип": [_zone(k) for k in ks]
            })

            bars = alt.Chart(df_pmf).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
                x=alt.X("Исход:O", title="Тотал в матче", axis=alt.Axis(labelAngle=0)),
                y=alt.Y("Вероятность (%):Q", title="Вероятность, %"),
                color=alt.Color(
                    "Тип:N",
                    scale=alt.Scale(
                        domain=["UNDER", "PUSH", "OVER"],
                        range=["#e74c3c", "#95a5a6", "#2ecc71"]
                    ),
                    legend=alt.Legend(title="Зона линии", orient="top")
                ),
                tooltip=["Исход", "Вероятность (%)", "Тип"]
            )

            st.altair_chart(bars, use_container_width=True)
            st.caption(
                f"Модель: **{dist_name}** (λ = {lam:.2f}, σ² = {auto_var:.1f}). Линия: **{line}**. "
                f"p_over = **{p_o * 100:.1f}%**, p_push = **{p_p * 100:.1f}%**, p_under = **{p_u * 100:.1f}%**."
            )
        if rec != "SKIP" and st.button("💾 Сохранить ставку", type="primary"):
            df = load_history(history_path(sport_choice), sport_choice)
            new_row = pd.DataFrame([{"sport": sport_choice, "datetime": datetime.now().strftime("%Y-%m-%d %H:%M"), "league_slug": st.session_state.get(f"league_slug_{sport_choice}", ""), "home_id": st.session_state.get(f"home_id_{sport_choice}", ""), "away_id": st.session_state.get(f"away_id_{sport_choice}", ""), "match": f"{team_a} vs {team_b}", "referee": referee, "match_context": match_context, "line": line, "odds_over": odds_o, "odds_under": odds_u, "a_home_season": a_season, "b_away_season": b_season, "a_last": round(a_last, 2), "b_last": round(b_last, 2), "weight_last": w_last, "a_mixed": round(a_mixed, 2), "b_mixed": round(b_mixed, 2), "lam": round(lam, 2), "variance": round(auto_var, 2), "dist_model": dist_name, "p_over": round(p_o, 4), "p_push": round(p_p, 4), "p_under": round(p_u, 4), "ev_over": round(ev_o, 4), "ev_under": round(ev_u, 4), "recommendation": rec, "kelly_pct": round(k_pct, 2), "stake": round(stake, 2), "actual_corners": float("nan"), "actual_fouls": float("nan"), "result": "PENDING", "profit": 0.0}])
            df = pd.concat([df, new_row], ignore_index=True); save_history_df(df, history_path(sport_choice), sport_choice)
            st.success("✅ Ставка сохранена!")
            st.warning("⚠️ Скачайте CSV сейчас!")
            csv_bytes = df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            st.download_button("💾 Скачать CSV истории", data=csv_bytes, file_name=f"bets_history_{sport_choice}.csv", mime="text/csv", type="primary")
    except ValueError: st.error("Ошибка: числа через пробел.")

# --- HISTORY TAB ---
with tab_hist:
    st.subheader("📜 История")
    hpath = history_path(sport_choice)
    df_hist_all = load_history(hpath, sport_choice)
    df_hist = df_hist_all[df_hist_all["sport"] == sport_choice].copy()
    actual_col = cfg["actual_col"]

    with st.expander("📂 CSV", expanded=True):
        col_up, col_dl = st.columns((2, 1))
        uploaded_hist = col_up.file_uploader("Загрузить CSV", type=("csv",), key=f"hist_up_{sport_choice}")
        if uploaded_hist and col_up.button("📥 Объединить", use_container_width=True):
            try:
                uploaded_hist.seek(0)
                old_df = normalize_history_df(pd.read_csv(uploaded_hist, encoding="utf-8-sig"))
                if (old_df["sport"].astype(str).str.strip() == "").all():
                    old_df["sport"] = detect_sport_from_csv(old_df) or sport_choice
                # Изоляция рынков: в историю текущего спорта попадают только его записи
                s_mask = old_df["sport"].astype(str).str.strip() == sport_choice
                foreign_df = old_df[~s_mask]
                old_df = old_df[s_mask]
                if old_df.empty:
                    st.warning("В файле нет записей этого вида спорта — импорт отменён.")
                else:
                    merged = pd.concat([df_hist_all, old_df], ignore_index=True).drop_duplicates(
                        subset=("sport", "datetime", "match", "line", "recommendation", "odds_over", "odds_under", "stake"),
                        keep="last")
                    save_history_df(merged, hpath, sport_choice)
                    msg = f"✅ Импортировано записей: {len(old_df)}"
                    if not foreign_df.empty:
                        msg += f". Пропущено чужого рынка: {len(foreign_df)} (импортируйте их в соответствующей вкладке)"
                    set_flash("success", msg)
                    st.rerun()
            except Exception as e:
                st.error(f"Ошибка: {e}")
        if not df_hist_all.empty:
            csv_bytes = df_hist_all.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            col_dl.download_button("💾 Скачать", data=csv_bytes, file_name=f"bets_history_{sport_choice}.csv",
                                   mime="text/csv", type="primary", use_container_width=True)

    if not df_hist.empty:
        pending_mask = (df_hist["result"] == "PENDING")
        if pending_mask.any():
            if st.button("🌐 Проверить результаты онлайн (ESPN)", type="primary", key=f"check_{sport_choice}"):
                updated = 0
                skipped_no_league = 0
                with st.spinner("Проверяем завершённые матчи..."):
                    for idx, row in df_hist[pending_mask].iterrows():
                        league_slug = row.get("league_slug", "")
                        home_id = row.get("home_id", "")
                        away_id = row.get("away_id", "")
                        match_str = str(row.get("match", ""))
                        parts = match_str.split(" vs ")
                        home_name = parts[0].strip() if len(parts) > 0 else ""
                        away_name = parts[1].strip() if len(parts) > 1 else ""
                        if not str(league_slug).strip() and home_name:
                            found = find_league_by_team_name(home_name)
                            if found: league_slug = found
                        if not str(league_slug).strip():
                            skipped_no_league += 1
                            continue
                        result_val = fetch_match_result_espn(
                            league_slug, home_id, away_id, row.get("datetime"), cfg["stat_keys"],
                            home_name=home_name, away_name=away_name
                        )
                        if result_val is None:
                            continue
                        line_val = float(row.get("line")) if pd.notna(row.get("line")) else 0.0
                        rec_str = str(row.get("recommendation", ""))
                        st_val = float(row.get("stake")) if pd.notna(row.get("stake")) else 0.0
                        is_over = "OVER" in rec_str
                        odds_raw = row.get("odds_over") if is_over else row.get("odds_under")
                        odds = float(odds_raw) if pd.notna(odds_raw) else 1.0
                        if result_val == line_val:
                            res, prof = "PUSH", 0.0
                        elif (is_over and result_val > line_val) or (not is_over and result_val < line_val):
                            res, prof = "WIN", round(st_val * (odds - 1.0), 2)
                        else:
                            res, prof = "LOSS", round(-st_val, 2)
                        df_hist_all.at[idx, actual_col] = result_val
                        df_hist_all.at[idx, "result"] = res
                        df_hist_all.at[idx, "profit"] = prof
                        updated += 1
                if updated > 0:
                    save_history_df(df_hist_all, hpath, sport_choice)
                    msg = f"✅ Обновлено ставок: {updated}! Скачайте CSV сверху."
                    if skipped_no_league > 0:
                        msg += f" Пропущено без лиги: {skipped_no_league}."
                    set_flash("success", msg)
                    st.rerun()
                else:
                    msg = "Новых завершённых матчей с доступной статистикой пока нет."
                    if skipped_no_league > 0:
                        msg += f" (Пропущено без лиги: {skipped_no_league} — укажите колонку league в CSV.)"
                    st.info(msg)
            st.caption("ℹ️ Онлайн-проверка ищет завершённый матч в окне ±10 дней от даты сохранения. "
                       "Для CSV/ручных ставок нужна колонка `league` в CSV или эвристика по имени хозяина (поиск по всем лигам ESPN).")
        settled = df_hist[df_hist["result"].isin(("WIN", "LOSS", "PUSH"))].copy()
        ts = pd.to_numeric(settled.get("stake"), errors="coerce").fillna(0).sum() if not settled.empty else 0.0
        tp = pd.to_numeric(settled.get("profit"), errors="coerce").fillna(0).sum() if not settled.empty else 0.0
        roi = (tp / ts * 100) if ts > 0 else 0.0
        wins, losses = len(settled[settled["result"] == "WIN"]), len(settled[settled["result"] == "LOSS"])
        wr = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0.0
        hm1, hm2, hm3, hm4 = st.columns(4)
        hm1.metric("Ставок", len(df_hist), f"Рассчитано: {len(settled)}")
        hm2.metric("Профит", f"{tp:+.2f}", f"Оборот: {ts:.2f}")
        hm3.metric("ROI", f"{roi:+.1f}%")
        hm4.metric("Проходимость", f"{wr:.1f}%", f"{wins}W / {losses}L")

        if not settled.empty and "p_over" in settled.columns:
            with st.expander("🎯 Калибровка модели (Brier score)", expanded=False):
                ov = settled[settled["recommendation"].str.contains("OVER", na=False)].copy()
                un = settled[settled["recommendation"].str.contains("UNDER", na=False)].copy()
                cal_rows = []
                for name, sub, prob_col in (("OVER", ov, "p_over"), ("UNDER", un, "p_under")):
                    if sub.empty:
                        continue
                    probs = pd.to_numeric(sub[prob_col], errors="coerce").clip(0, 1).fillna(0.5)
                    outcomes = sub["result"].isin(("WIN",)).astype(float)
                    m = sub["result"].isin(("WIN", "LOSS"))
                    if not m.any():
                        continue
                    probs = probs[m]; outcomes = outcomes[m]
                    brier = ((probs - outcomes) ** 2).mean()
                    avg_pred = probs.mean() * 100
                    actual = outcomes.mean() * 100
                    cal_rows.append({"Рынок": name, "N": int(m.sum()), "Brier": round(brier, 4),
                                     "Средняя предсказанная %": round(avg_pred, 1),
                                     "Фактическая %": round(actual, 1),
                                     "Смещение (п.п.)": round(actual - avg_pred, 1)})
                if cal_rows:
                    st.dataframe(pd.DataFrame(cal_rows), use_container_width=True, hide_index=True)
                    st.caption("Brier: 0 = идеальная калибровка, 0.25 = случайное угадывание. "
                               "Смещение — на сколько фактический % побед отличается от предсказанного. "
                               "При N < 50 Brier недостоверен.")
                else:
                    st.info("Пока нет рассчитанных ставок WIN/LOSS для калибровки.")

        df_edit_view = df_hist.copy()
        df_edit_view[actual_col] = pd.to_numeric(df_edit_view[actual_col], errors="coerce")
        df_edit_view["profit"] = pd.to_numeric(df_edit_view["profit"], errors="coerce").fillna(0.0)
        edited_df = st.data_editor(
            df_edit_view,
            column_config={
                "league_slug": None, "home_id": None, "away_id": None, "sport": None,
                "actual_corners": st.column_config.NumberColumn("Угловые") if sport_choice == "corners" else None,
                "actual_fouls": st.column_config.NumberColumn("Фолы") if sport_choice == "fouls" else None,
                "result": st.column_config.SelectboxColumn("Результат", options=("PENDING", "WIN", "LOSS", "PUSH"), required=True),
                "profit": st.column_config.NumberColumn("Профит", disabled=True),
            },
            use_container_width=True, num_rows="dynamic", key=f"editor_{sport_choice}"
        )
        if st.button("💾 Сохранить правки"):
            valid_rows = []
            for _, row in edited_df.reset_index(drop=True).iterrows():
                if not str(row.get("match", "")).strip() or pd.isna(pd.to_numeric(row.get("line"), errors="coerce")):
                    continue
                row_dict = row.to_dict(); row_dict["sport"] = sport_choice
                res = str(row_dict.get("result", "PENDING")).strip()
                st_val = float(pd.to_numeric(row_dict.get("stake"), errors="coerce") or 0.0)
                line_val = float(row_dict["line"])
                is_over = "OVER" in str(row_dict.get("recommendation", ""))
                odds = float(pd.to_numeric(row_dict.get("odds_over" if is_over else "odds_under"), errors="coerce") or 1.0)
                val_raw = row_dict.get(actual_col)
                if pd.notna(val_raw):
                    try:
                        c_val = float(val_raw)
                        res = "PUSH" if c_val == line_val else ("WIN" if (is_over and c_val > line_val) or (not is_over and c_val < line_val) else "LOSS")
                        row_dict["result"] = res
                    except Exception:
                        pass
                row_dict["profit"] = round(st_val * (odds - 1.0), 2) if res == "WIN" else (round(-st_val, 2) if res == "LOSS" else 0.0)
                valid_rows.append(row_dict)
            combined = pd.concat(
                [df_hist_all[df_hist_all["sport"] != sport_choice],
                 pd.DataFrame(valid_rows, columns=HISTORY_FIELDNAMES) if valid_rows else pd.DataFrame(columns=HISTORY_FIELDNAMES)],
                ignore_index=True
            )
            save_history_df(combined, hpath, sport_choice)
            set_flash("success", "✅ Сохранено!")
            st.rerun()
