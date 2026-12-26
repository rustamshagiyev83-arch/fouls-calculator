import os
import re
import math
import time
import calendar
import difflib
import random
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
        "home_share": 0.475,  # фолы: гости фолят на 5% больше (калибруется по лиге автоматически)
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

def fit_platt(probs, outcomes, iters=200, lr=0.5):
    """Platt-скейлинг: p_cal = sigmoid(a*logit(p) + b). Простой градиентный спуск."""
    xs = []
    for p in probs:
        p = min(max(float(p), 1e-4), 1 - 1e-4)
        xs.append(math.log(p / (1 - p)))
    a, b, n = 0.0, 0.0, max(len(xs), 1)
    for _ in range(iters):
        ga = gb = 0.0
        for x, y in zip(xs, outcomes):
            s = 1.0 / (1.0 + math.exp(-min(max(a * x + b, -30), 30)))
            d = s - float(y)
            ga += d * x; gb += d
        a -= lr * ga / n; b -= lr * gb / n
    return a, b

def platt_apply(p, a, b, n):
    """Применение Platt с шринком к идентичному преобразованию при малом N."""
    w = n / (n + 50.0)
    a *= w; b *= w
    p = min(max(float(p), 1e-4), 1 - 1e-4)
    z = a * math.log(p / (1 - p)) + b
    z = min(max(z, -15), 15)
    return 1.0 / (1.0 + math.exp(-z))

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
    return mean_val, var_val, len(nums)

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
    venue_own, venue_opp, all_own, all_totals, venue_totals = [], [], [], [], []
    for item in results:
        if item:
            own, opp, is_home = item
            all_own.append(own)
            if opp is not None: all_totals.append(own + opp)
            if is_home == is_home_target:
                venue_own.append(own)
                if opp is not None:
                    venue_opp.append(opp)
                    venue_totals.append(own + opp)
    season_avg = (sum(venue_own) / len(venue_own) if venue_own else (sum(all_own) / len(all_own) if all_own else None))
    season_avg_all = (sum(all_own) / len(all_own)) if all_own else None
    opp_avg = sum(venue_opp) / len(venue_opp) if venue_opp else 0.0
    def _pooled_var(pairs):
        vals = [(v, n) for v, n in pairs if v is not None and n >= 2]
        if not vals: return None, 0
        if len(vals) == 1: return vals[0][0], vals[0][1]
        (va, na), (vb, nb) = vals
        return ((na - 1) * va + (nb - 1) * vb) / max(na + nb - 2, 2), na + nb - 2
    season_var = _var(all_own)
    last10_var = _var(all_own[-10:]) if len(all_own) >= 10 else None
    var_use, var_use_n = _pooled_var([(season_var, len(all_own)), (last10_var, min(len(all_own), 10))])
    venue_var, venue_var_n = _pooled_var([(_var(venue_own), len(venue_own))])
    venue_last10 = venue_own[-10:] if len(venue_own) >= 5 else all_own[-10:]
    return {"season_avg": round(season_avg, 2) if season_avg is not None else None,
            "season_avg_all": round(season_avg_all, 2) if season_avg_all is not None else None,
            "opp_avg": round(opp_avg, 2), "last_10": all_own[-10:], "last_10_totals": all_totals[-10:],
            "last10_use": venue_last10, "last10_is_venue": len(venue_own) >= 5,
            "venue_totals": venue_totals[-10:],
            "found_games": len(all_own), "venue_games": len(venue_own),
            "season_var": round(var_use, 3) if var_use is not None else None,
            "season_var_n": var_use_n if var_use is not None else None,
            "venue_var": round(venue_var, 3) if venue_var is not None else None,
            "venue_var_n": venue_var_n if venue_var is not None else None}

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
        if len(completed_ids) < 10: return fallback_avg, 0, None, None
        def get_total(ev_id):
            try:
                r = requests.get(f"{ESPN_BASE_URL}/{league_slug}/summary", params={"event": ev_id}, headers=HEADERS, timeout=12)
                if r.status_code != 200: return None
                data = _extract_stat_from_boxscore(r.json(), stat_keys)
                if len(data) != 2: return None
                hv = next((v["value"] for v in data.values() if v.get("home_away") == "home"), None)
                av = next((v["value"] for v in data.values() if v.get("home_away") == "away"), None)
                t = sum(v["value"] for v in data.values())
                return (t, hv, av) if t > 0 else None
            except Exception: return None
        with ThreadPoolExecutor(max_workers=MAX_WORKERS_LEAGUE) as ex: results = list(ex.map(get_total, completed_ids))
        rows = [x for x in results if x is not None]
        if len(rows) < 10: return fallback_avg, 0, None, None
        totals = [x[0] for x in rows]
        home_vals = [x[1] for x in rows if x[1] is not None]
        away_vals = [x[2] for x in rows if x[2] is not None]
        l_avg_out = round(sum(totals) / len(totals), 2)
        h_avg_out = round(sum(home_vals) / len(home_vals), 2) if len(home_vals) >= 10 else None
        a_avg_out = round(sum(away_vals) / len(away_vals), 2) if len(away_vals) >= 10 else None
        return l_avg_out, len(totals), h_avg_out, a_avg_out
    except Exception: return fallback_avg, 0, None, None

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
    """Резервный поиск команды на FBref: точное совпадение -> difflib по полному названию
    -> подстрока по первому слову только если кандидат ровно один (иначе — ошибка со списком)."""
    table, err = fetch_league_table_fbref(league_slug, sport)
    if err: return None, err
    if table is None or table.empty: return None, "пустая таблица"
    names = table["Squad"].astype(str).tolist()
    lower_map = {n.lower().strip(): n for n in names}
    target = str(team_name).lower().strip()
    if target in lower_map: return lower_map[target], None
    close = difflib.get_close_matches(str(team_name), names, n=3, cutoff=0.6)
    if len(close) == 1: return close[0], None
    first_word = str(team_name).split()[0].lower() if str(team_name).split() else ""
    if first_word:
        cands = [n for n in names if n.lower().split()[0] == first_word] if any(
            n.lower().split()[0] == first_word for n in names if n.split()) else [
            n for n in names if first_word in n.lower()]
        if len(cands) == 1: return cands[0], None
        if len(cands) > 1:
            return None, f"неоднозначно ({team_name}): кандидаты — {', '.join(cands)}. Уточните название."
    if close:
        return None, f"неоднозначно ({team_name}): кандидаты — {', '.join(close)}. Уточните название."
    return None, f"команда {team_name} не найдена"

def fetch_team_stats_fbref(league_slug, team_name, is_home_target, sport):
    """FBref: сезонные средние без разбивки дом/гости — раскладываем по home_share.
    Оборона недоступна -> opp_avg = 0 (модель падает на нормированную атаку)."""
    cfg = SPORT_CONFIG[sport]
    name, err = get_team_fbref_fallback(league_slug, team_name, sport)
    if err: return {"error": err, "found_games": 0}
    try:
        table, err2 = fetch_league_table_fbref(league_slug, sport)
        if err2: return {"error": err2, "found_games": 0}
        row = table[table["Squad"].astype(str) == name].iloc[0]
        n90 = float(row["90s"])
        total_per90 = float(row["avg"])
        if n90 <= 0 or total_per90 <= 0: return {"error": "нулевые значения", "found_games": 0}
        hs = float(cfg.get("home_share", 0.5))
        share = hs if is_home_target else (1.0 - hs)
        season_avg_all = total_per90
        venue_avg = season_avg_all * (share / 0.5)
        venue_games = int(round(n90 * (share / 0.5)))
        opp_avg = float(row.get("opp_avg", 0.0) or 0.0)
        return {"season_avg": round(venue_avg, 2), "season_avg_all": round(season_avg_all, 2),
                "opp_avg": round(opp_avg, 2), "last_10": None, "last10_use": None,
                "venue_totals": [], "found_games": int(round(n90)), "venue_games": venue_games,
                "season_var": None, "season_var_n": None, "venue_var": None, "venue_var_n": None,
                "source": "fbref"}
    except Exception as e:
        return {"error": str(e), "found_games": 0}

# ---------- История ставок ----------

def history_path(sport):
    return os.path.join(BASE_DIR, SPORT_CONFIG[sport]["history_file"])

def load_history(path, sport):
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return pd.DataFrame(columns=list(HISTORY_FIELDNAMES))
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
        df["sport"] = df["sport"].astype(str).str.strip()
        df = df[df["sport"] == sport]
        for c in NUMERIC_COLS:
            if c in df.columns: df[c] = pd.to_numeric(df[c], errors="coerce")
        for c in ACTUAL_COLS:
            if c in df.columns: df[c] = pd.to_numeric(df[c], errors="coerce")
        for c in ("home_id", "away_id"):
            if c in df.columns:
                s = df[c].fillna("").astype(str).str.strip()
                s = s.mask(s.isin(("nan", "None", "<NA>", "")), "")
                df[c] = s.where(~s.str.endswith(".0"), s.str[:-2])
        if "datetime" in df.columns:
            df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce", format="mixed")
        if len(df) > HISTORY_WARN_ROWS:
            set_flash("warning", f"История выросла до {len(df)} строк — рекомендуется архивировать старые сезоны.")
        return df.reset_index(drop=True)
    except Exception as e:
        set_flash("error", f"Не удалось прочитать историю: {e}")
        return pd.DataFrame(columns=list(HISTORY_FIELDNAMES))

def _settle_row(hist, idx, act_val):
    """Закрывает ставку: рассчитывает result/profit по фактическому тоталу."""
    hist.loc[idx, "result"], hist.loc[idx, "profit"] = pd.NA, pd.NA
    try:
        ln = float(hist.loc[idx, "line"])
    except (TypeError, ValueError):
        return
    val = float(act_val)
    rec = str(hist.loc[idx, "recommendation"])
    if "OVER" in rec:
        side, odds_col = "OVER", "odds_over"
    elif "UNDER" in rec:
        side, odds_col = "UNDER", "odds_under"
    else:
        return
    if ln == int(ln) and val == ln:
        hist.loc[idx, "result"], hist.loc[idx, "profit"] = "PUSH", 0.0
        return
    hit = (val > ln) if side == "OVER" else (val < ln)
    stk = float(hist.loc[idx, "stake"] or 0)
    odds = float(hist.loc[idx, odds_col] or 0)
    hist.loc[idx, "result"] = "WIN" if hit else "LOSS"
    hist.loc[idx, "profit"] = (stk * (odds - 1) if hit else -stk) if odds > 0 else 0.0

def append_history(path, record):
    import csv as _csv
    file_new = not (os.path.exists(path) and os.path.getsize(path) > 0)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = _csv.DictWriter(f, fieldnames=HISTORY_FIELDNAMES, extrasaction="ignore")
        if file_new: w.writeheader()
        w.writerow(record)

# ---------- CSV: шаблон и импорт ----------

def make_csv_template(sport):
    cfg = SPORT_CONFIG[sport]
    df = pd.read_csv(__import__("io").StringIO(cfg["csv_sample"]))
    path = os.path.join(BASE_DIR, cfg["csv_template_name"])
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path

def import_csv_teams(uploaded, sport):
    cfg = SPORT_CONFIG[sport]
    try:
        df = pd.read_csv(uploaded)
    except Exception as e:
        return None, f"Не удалось прочитать CSV: {e}"
    req = set(cfg["csv_required"])
    if not req.issubset(set(df.columns)):
        return None, f"Нет обязательных столбцов: {', '.join(sorted(req - set(df.columns)))}"
    lg_col = cfg["csv_league_col"]
    if lg_col in df.columns:
        df[lg_col] = df[lg_col].astype(str).str.strip()
    else:
        df[lg_col] = ""
    for c in [cfg["csv_home_col"], cfg["csv_away_col"]]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    opp_cols = [c for c in (cfg["csv_home_opp_col"], cfg["csv_away_opp_col"]) if c in df.columns]
    for c in opp_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    last_col = cfg["csv_last_col"]
    if last_col in df.columns:
        df[last_col] = df[last_col].astype(str)
    else:
        df[last_col] = ""
    return df, None

def csv_team_data(df, team, league_slug, is_home_target, sport):
    cfg = SPORT_CONFIG[sport]
    if team is None or not str(team).strip(): return None
    row = df[df["team"].astype(str).str.strip().str.lower() == str(team).strip().lower()]
    lg = cfg["csv_league_col"]
    if row.empty and league_slug and lg in df.columns:
        sub = df[df[lg].astype(str).str.lower() == str(league_slug).lower()]
        row = sub[sub["team"].astype(str).str.strip().str.lower() == str(team).strip().lower()]
    if row.empty: return None
    r = row.iloc[-1]
    home_col = cfg["csv_home_col"]; away_col = cfg["csv_away_col"]
    season_avg = float(r[home_col]) if is_home_target else float(r[away_col])
    opp_col = cfg["csv_home_opp_col"] if is_home_target else cfg["csv_away_opp_col"]
    opp_avg = float(r[opp_col]) if opp_col in r and pd.notna(r[opp_col]) else 0.0
    last_raw = str(r.get(cfg["csv_last_col"], "") or "")
    last_vals = []
    try:
        last_vals = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", last_raw)][:10]
    except Exception: pass
    return {"season_avg": round(season_avg, 2), "season_avg_all": round(season_avg, 2),
            "opp_avg": opp_avg, "last_10": last_vals, "last10_use": (last_vals if len(last_vals) >= 3 else None),
            "venue_totals": [], "found_games": 0, "venue_games": 0,
            "season_var": None, "season_var_n": None, "venue_var": None, "venue_var_n": None,
            "source": "csv"}

# ---------- Инициализация состояния и интерфейс ----------

def init_state():
    defaults = {
        "sport_choice": "corners", "league": "eng.1", "teams": {}, "teams_source": None,
        "team_a": None, "team_b": None,
        "data_source": "ESPN (онлайн)", "csv_df": None,
        "a_stats": None, "b_stats": None, "league_avg": None, "league_n": 0,
        "pending_rec": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state: st.session_state[k] = v
    for s in SPORT_CONFIG:
        for pref in ("home_share_live", "a_n_venue", "b_n_venue", "a_totals", "b_totals",
                     "a_season_var", "b_season_var", "a_var_n", "b_var_n"):
            key = f"{pref}_{s}"
            if key not in st.session_state: st.session_state[key] = None if pref not in ("a_totals", "b_totals") else []

init_state()

st.title(SPORT_CONFIG[st.session_state["sport_choice"]]["title"])
render_flash()

SPORT_LABELS = {"corners": "🚩 Угловые", "fouls": "⚽ Фолы"}
sport_choice = st.sidebar.radio("Ставка", list(SPORT_LABELS), format_func=lambda s: SPORT_LABELS[s])
if sport_choice != st.session_state["sport_choice"]:
    st.session_state["sport_choice"] = sport_choice
    for k in ("league", "teams", "teams_source", "csv_df", "team_a", "team_b",
              "a_stats", "b_stats", "league_avg", "pending_rec"):
        st.session_state[k] = None if k != "teams" else {}
    st.rerun()

cfg = SPORT_CONFIG[sport_choice]

with st.sidebar:
    st.header("⚙️ Источник данных")
    source = st.radio("Откуда брать статистику", ["ESPN (онлайн)", "FBref (онлайн)", "CSV-файл", "Ручной ввод"],
                      index=["ESPN (онлайн)", "FBref (онлайн)", "CSV-файл", "Ручной ввод"].index(st.session_state["data_source"])
                      if st.session_state["data_source"] in ["ESPN (онлайн)", "FBref (онлайн)", "CSV-файл", "Ручной ввод"] else 0)
    if source != st.session_state["data_source"]:
        st.session_state["data_source"] = source
    league_names = list(LEAGUES_MAP.keys())
    name_by_slug = {v: k for k, v in LEAGUES_MAP.items()}
    cur_name = name_by_slug.get(st.session_state["league"], league_names[0])
    league_name = st.selectbox("Лига", league_names, index=league_names.index(cur_name) if cur_name in league_names else 0)
    league_slug = LEAGUES_MAP[league_name]
    if league_slug != st.session_state["league"]:
        st.session_state["league"] = league_slug
        st.session_state["teams"] = {}
        st.session_state["team_a"] = None
        st.session_state["team_b"] = None
        st.session_state["a_stats"] = None
        st.session_state["b_stats"] = None
        st.session_state["league_avg"] = None
        st.session_state[f"home_share_live_{sport_choice}"] = None

    if source in ("ESPN (онлайн)", "FBref (онлайн)"):
        if st.button("Загрузить список команд", type="primary"):
            with st.spinner("Загружаю команды…"):
                teams, err = fetch_teams_espn(league_slug)
            if err or not teams:
                set_flash("error", f"ESPN: не удалось получить команды ({err or 'пусто'}). Попробуйте ещё раз или CSV/ручной ввод.")
            else:
                st.session_state["teams"] = teams
                st.session_state["teams_source"] = "espn"
                set_flash("success", f"Загружено команд: {len(teams)}.")
        if source == "FBref (онлайн)" and league_slug not in FBREF_LEAGUES_MAP:
            st.caption("⚠️ Для этой лиги нет парсера FBref — будет использован ESPN/CSV.")
        team_names = list(st.session_state["teams"].keys())
        if team_names:
            if len(team_names) > 20:
                flt = st.text_input("Фильтр команд", "")
                if flt:
                    team_names = difflib.get_close_matches(flt, team_names, n=20, cutoff=0.3) or team_names
            team_a = st.selectbox("Команда A (дома)", team_names, index=0 if st.session_state["team_a"] not in team_names else team_names.index(st.session_state["team_a"]))
            team_b = st.selectbox("Команда B (в гостях)", team_names, index=0 if st.session_state["team_b"] not in team_names else team_names.index(st.session_state["team_b"]))
            st.session_state["team_a"] = team_a
            st.session_state["team_b"] = team_b

    if source == "CSV-файл":
        up = st.file_uploader("CSV со статистикой команд", type="csv")
        if up is not None:
            df, err = import_csv_teams(up, sport_choice)
            if err: set_flash("error", err)
            else:
                st.session_state["csv_df"] = df
                st.session_state["teams"] = {t: t for t in df["team"].astype(str).str.strip().tolist()}
                st.session_state["teams_source"] = "csv"
                set_flash("success", f"CSV загружен: команд {len(df)}.")
                team_names = list(st.session_state["teams"].keys())
                team_a = st.selectbox("Команда A (дома)", team_names, index=0)
                team_b = st.selectbox("Команда B (в гостях)", team_names, index=1 if len(team_names) > 1 else 0)
                st.session_state["team_a"] = team_a
                st.session_state["team_b"] = team_b
        if st.button("Скачать шаблон CSV"):
            p = make_csv_template(sport_choice)
            set_flash("success", f"Шаблон создан: {p}")

    if source == "Ручной ввод":
        st.caption("Статистику вводите в основной колонке: сезон, «допускает/фолят НА», последние матчи.")
        team_a = st.text_input("Команда A (дома)", value=st.session_state["team_a"] or "")
        team_b = st.text_input("Команда B (в гостях)", value=st.session_state["team_b"] or "")
        st.session_state["team_a"] = team_a
        st.session_state["team_b"] = team_b

    avg_key = f"league_avg_input_{sport_choice}"
    default_for_league = float(cfg["league_avg_map"].get(league_slug, cfg["default_league_avg"]))
    if st.session_state["league_avg"] is None or avg_key not in st.session_state:
        st.session_state[avg_key] = default_for_league
    manual_avg = st.number_input(cfg["label_league_avg"], min_value=0.5, max_value=80.0, step=0.1,
                                 key=avg_key)
    st.session_state["league_avg"] = manual_avg
    use_league_btn = st.button("📈 Загрузить среднее лиги онлайн")
    if use_league_btn:
        if source == "ESPN (онлайн)":
            with st.spinner("Считаю среднее лиги по завершённым матчам…"):
                l_avg, l_n, h_avg, a_avg = fetch_season_league_avg(league_slug, manual_avg, cfg["stat_keys"])
            st.session_state["league_avg"] = l_avg
            st.session_state["league_n"] = l_n
            st.session_state[avg_key] = float(l_avg) if l_avg is not None else manual_avg
            st.rerun()
            if h_avg is not None and a_avg is not None and (h_avg + a_avg) > 0:
                hs = h_avg / (h_avg + a_avg)
                st.session_state[f"home_share_live_{sport_choice}"] = hs
                set_flash("success", f"Среднее лиги: {l_avg} (n={l_n}); домашняя доля: {hs:.3f} (автокалибровка home_share).")
            else:
                st.session_state[f"home_share_live_{sport_choice}"] = None
                set_flash("info", f"Среднее лиги: {l_avg} (n={l_n}); разбивка дом/гости не получена — используется константа.")
        else:
            st.session_state["league_avg"] = manual_avg
            st.session_state[f"home_share_live_{sport_choice}"] = None
            set_flash("info", "Для FBref/CSV среднее лиги берётся вручную.")

# ---------- Основная колонка ----------
