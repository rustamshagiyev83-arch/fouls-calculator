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
    """Плatt-скейлинг: p_cal = sigmoid(a*logit(p) + b). Простой градиентный спуск."""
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
    # Пул дисперсий по степеням свободы вместо max: max систематически завышал дисперсию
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
    """Резервный поиск команды на FBref по таблице лиги с устранением бага №3:
    точное совпадение -> difflib по полному названию -> подстрока по первому слову
    только если кандидат ровно один (иначе — ошибка со списком кандидатов)."""
    table, err = fetch_league_table_fbref(league_slug, sport)
    if err: return None, err
    if table is None or table.empty: return None, "пустая таблица"
    names = table["Squad"].astype(str).tolist()
    lower_map = {n.lower().strip(): n for n in names}
    target = str(team_name).lower().strip()
    # 1) точное совпадение
    if target in lower_map: return lower_map[target], None
    # 2) difflib по полному названию (cutoff 0.6: «Chelsea» больше не матчится с «Arsenal»)
    close = difflib.get_close_matches(str(team_name), names, n=3, cutoff=0.6)
    if len(close) == 1: return close[0], None
    # 3) подстрока по первому слову — только если кандидат ровно один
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
    """Закрывает ставку: рассчитывает result/profit по фактическому тоталу.
    Используется и онлайн-проверкой, и ручным «Зафиксировать»."""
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
    # Исправление NameError: сбрасываем и teams_source с csv_df — иначе после смены спорта
    # оставшийся teams_source="espn" при пустом teams ломал основную колонку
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

    # Среднее лиги: при смене лиги подставляется константа из league_avg_map,
    # онлайн-загрузка и ручной ввод перезаписывают поле и league_avg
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
main_c1, main_c2 = st.columns([1.5, 1.0])

AS_KEY = f"a_season_input_{sport_choice}"
AO_KEY = f"a_opp_input_{sport_choice}"
BS_KEY = f"b_season_input_{sport_choice}"
BO_KEY = f"b_opp_input_{sport_choice}"

team_a = st.session_state.get("team_a")
team_b = st.session_state.get("team_b")

with main_c1:
    st.subheader(f"{team_a or 'Команда A'} 🆚 {team_b or 'Команда B'}")
    s_a = st.session_state.get("a_stats")
    s_b = st.session_state.get("b_stats")

    # Автозагрузка из CSV (без кнопки — данные уже локальные)
    if source == "CSV-файл" and st.session_state.get("csv_df") is not None:
        if team_a:
            s_a = csv_team_data(st.session_state["csv_df"], team_a, league_slug, True, sport_choice)
        if team_b:
            s_b = csv_team_data(st.session_state["csv_df"], team_b, league_slug, False, sport_choice)
        if s_a: st.session_state["a_stats"] = s_a
        if s_b: st.session_state["b_stats"] = s_b

    if source in ("ESPN (онлайн)", "FBref (онлайн)"):
        do_load = st.button("📥 Загрузить статистику команд", type="primary",
                            disabled=not (team_a or team_b))
        if not (team_a or team_b):
            st.caption("Выберите команды в боковой панели, чтобы загрузить статистику.")
        if do_load:
            stat_keys = cfg["stat_keys"]
            def _load_team(team, is_home):
                if not team: return None
                if source == "ESPN (онлайн)":
                    tid = st.session_state["teams"].get(team)
                    if tid is None:
                        return {"error": "сначала загрузите список команд", "found_games": 0}
                    return fetch_team_stats_espn(league_slug, tid, is_home, stat_keys)
                return fetch_team_stats_fbref(league_slug, team, is_home, sport_choice)
            with st.spinner("Скачиваю статистику…"):
                with ThreadPoolExecutor(max_workers=2) as ex:
                    f_a = ex.submit(_load_team, team_a, True)
                    f_b = ex.submit(_load_team, team_b, False)
                    r_a, r_b = f_a.result(), f_b.result()
            if r_a is not None: st.session_state["a_stats"] = r_a
            if r_b is not None: st.session_state["b_stats"] = r_b
            errs = [f"{n}: {r['error']}" for n, r in ((team_a, r_a), (team_b, r_b)) if r and r.get("error")]
            oks = [n for n, r in ((team_a, r_a), (team_b, r_b)) if r and not r.get("error")]
            for e in errs: set_flash("warning", "ESPN/FBref: " + e)
            if oks: set_flash("success", "Загружено: " + ", ".join(oks))
            # Автозаполнение 4 полей значениями из загрузки (поля видны при любом источнике)
            for r, k_s, k_o in ((r_a, AS_KEY, AO_KEY), (r_b, BS_KEY, BO_KEY)):
                if r and not r.get("error"):
                    st.session_state[k_s] = float(r.get("season_avg") or 0.0)
                    st.session_state[k_o] = float(r.get("opp_avg") or 0.0)

    # Информация о загруженной статистике
    for name, r in ((team_a or "A", s_a), (team_b or "B", s_b)):
        if r:
            src = r.get("source", "espn")
            if r.get("error"):
                st.caption(f"⚠️ {name}: {r['error']} — используйте ручной ввод.")
            else:
                parts = [f"**{name}** ({src})"]
                if r.get("season_avg") is not None: parts.append(f"сезон: {r['season_avg']}")
                if r.get("opp_avg"): parts.append(f"соперники: {r['opp_avg']}")
                parts.append(f"матчей: {r.get('found_games', 0)}")
                st.caption(" · ".join(parts))

    st.markdown("### 🧮 Параметры и линии")

    # --- 4 поля ввода: видны ВСЕГДА, при любом источнике ---
    st.session_state.setdefault(AS_KEY, float(cfg["default_team_avg"]))
    st.session_state.setdefault(AO_KEY, 0.0)
    st.session_state.setdefault(BS_KEY, float(cfg["default_team_avg"]))
    st.session_state.setdefault(BO_KEY, 0.0)
    m1, m2, m3, m4 = st.columns(4)
    with m1: a_season = st.number_input(cfg["label_team_a"], min_value=0.0, max_value=60.0, step=0.1, key=AS_KEY)
    with m2: a_opp = st.number_input(cfg["label_opp_a"].format(team_a=team_a or "A"), min_value=0.0, max_value=60.0, step=0.1, key=AO_KEY)
    with m3: b_season = st.number_input(cfg["label_team_b"], min_value=0.0, max_value=60.0, step=0.1, key=BS_KEY)
    with m4: b_opp = st.number_input(cfg["label_opp_b"].format(team_b=team_b or "B"), min_value=0.0, max_value=60.0, step=0.1, key=BO_KEY)
    if a_opp == 0.0 and b_opp == 0.0: st.caption(cfg["label_opp_note_none"])
    elif a_opp == 0.0 or b_opp == 0.0: st.caption(cfg["label_opp_note_one"])

    # --- последние матчи ---
    l1, l2 = st.columns(2)
    with l1: a_last_str = st.text_input(cfg["label_last_a"], key=f"a_last_input_{sport_choice}")
    with l2: b_last_str = st.text_input(cfg["label_last_b"], key=f"b_last_input_{sport_choice}")
    a_last_parsed, a_last_var, a_last_n = None, None, 0
    b_last_parsed, b_last_var, b_last_n = None, None, 0
    try:
        if str(a_last_str).strip():
            a_last_parsed, a_last_var, a_last_n = parse_series(a_last_str)
    except ValueError as e:
        st.caption(f"Поле «последние матчи» (A): {e}")
    try:
        if str(b_last_str).strip():
            b_last_parsed, b_last_var, b_last_n = parse_series(b_last_str)
    except ValueError as e:
        st.caption(f"Поле «последние матчи» (B): {e}")

    # --- контекст матча и судья ---
    context_factor, ref_mult, referee_name = 1.0, 1.0, ""
    if cfg["match_context"]:
        context_label = st.selectbox("Контекст матча", list(cfg["context_factors"].keys()))
        context_factor = float(cfg["context_factors"][context_label])
    if cfg["referee"]:
        r_c1, r_c2 = st.columns([1, 1])
        with r_c1: referee_name = st.text_input("Судья (необязательно)", key=f"referee_input_{sport_choice}")
        with r_c2:
            ref_adj = st.selectbox("Стиль судьи", ["Обычный", "Строгий (больше фолов)", "Лояльный (меньше фолов)"],
                                   key=f"ref_adj_input_{sport_choice}")
        ref_mult = {"Обычный": 1.0, "Строгий (больше фолов)": 1.06, "Лояльный (меньше фолов)": 0.94}[ref_adj]

with main_c2:
    pc1, pc2, pc3, pc4 = st.columns(4)
    with pc1: line = st.number_input("Линия тотала", min_value=0.5, max_value=200.0, step=0.5,
                                     value=float(cfg["default_line"]), key=f"line_input_{sport_choice}")
    with pc2: odds_over = st.number_input("Кэф ТБ", min_value=1.01, max_value=50.0, step=0.01,
                                          value=1.90, key=f"odds_over_input_{sport_choice}")
    with pc3: odds_under = st.number_input("Кэф ТМ", min_value=1.01, max_value=50.0, step=0.01,
                                           value=1.90, key=f"odds_under_input_{sport_choice}")
    with pc4: bank = st.number_input("Банк (ед.)", min_value=1.0, max_value=10_000_000.0, step=10.0,
                                     value=100.0, key=f"bank_input_{sport_choice}")
    weight_last = st.slider("Вес последних матчей (0 = только сезон)", 0.0, 1.0, 0.3, 0.05,
                            key=f"weight_last_input_{sport_choice}")

# ---------- Расчёт ----------

def _mean(xs): return sum(xs) / len(xs) if xs else None

def _mix(season, last_mean, w):
    if season is None and last_mean is None: return None
    if season is None: return last_mean
    if last_mean is None or w <= 0: return season
    return (1.0 - w) * season + w * last_mean

def _component(own, opp_against, other_own):
    """Вклад стороны в тотал: своя средняя, масштабированная склонностью соперника.
    Если «соперники/фолят НА» не заданы (0) — используется своя средняя без обороны."""
    if own is None or own <= 0: return None
    if not opp_against or opp_against <= 0 or not other_own or other_own <= 0: return own
    return own * (opp_against / other_own)

calc_ok = False
lam = var = None
p_over = p_push = p_under = ev_over = ev_under = kelly_pct = 0.0
rec_text = "—"
dist_model = "Poisson"
comp_a = comp_b = None
a_mixed = b_mixed = None

a_season_eff = float(a_season) if a_season and a_season > 0 else None
b_season_eff = float(b_season) if b_season and b_season > 0 else None
a_opp_eff = float(a_opp) if a_opp and a_opp > 0 else None
b_opp_eff = float(b_opp) if b_opp and b_opp > 0 else None

a_mixed = _mix(a_season_eff, _mean(a_last_parsed), weight_last)
b_mixed = _mix(b_season_eff, _mean(b_last_parsed), weight_last)

if a_mixed is None or b_mixed is None:
    st.warning("⚠️ Нет сезонных средних или последних матчей хотя бы для одной команды — расчёт невозможен. Введите цифры вручную или нажмите «Загрузить статистику команд».")
else:
    comp_a = _component(a_mixed, b_opp_eff, b_mixed)
    comp_b = _component(b_mixed, a_opp_eff, a_mixed)
    if comp_a is None or comp_b is None:
        st.warning("⚠️ Не удалось собрать ожидаемый тотал: проверьте введённые значения.")
    else:
        calc_ok = True
        league_avg = float(st.session_state.get("league_avg") or cfg["default_league_avg"])
        lam_raw = (comp_a + comp_b) * context_factor * ref_mult
        lam = 0.75 * lam_raw + 0.25 * league_avg if league_avg > 0 else lam_raw
        lam = max(round(lam, 2), 0.5)

        # Дисперсия: из загруженных данных, иначе модельная λ×variance_mult
        var_cands = []
        for r in (st.session_state.get("a_stats"), st.session_state.get("b_stats")):
            if r and r.get("season_var"):
                var_cands.append((float(r["season_var"]), r.get("season_var_n") or 1))
        for arr, v in ((a_last_parsed, a_last_var), (b_last_parsed, b_last_var)):
            if arr and len(arr) >= 5 and v is not None:
                var_cands.append((float(v), len(arr)))
        if var_cands:
            tot_n = sum(n for _, n in var_cands)
            var = sum(v * n for v, n in var_cands) / tot_n
            var_src = "из данных"
        else:
            var = lam * cfg["variance_mult"]
            var_src = f"модельная (λ×{cfg['variance_mult']})"

        p_over, p_push, p_under = calculate_probabilities(lam, line, cfg["nb_threshold"], var)
        dist_model = "NegBin" if (var is not None and var > lam * cfg["nb_threshold"]) else "Poisson"

        # Калибровка Platt (если обучена и включена)
        cal = st.session_state.get(f"cal_params_{sport_choice}")
        if st.session_state.get(f"apply_cal_{sport_choice}", False) and cal:
            p_over = platt_apply(p_over, cal["a"], cal["b"], cal["n"])
            p_under = max(0.0, 1.0 - p_over - p_push)

        ev_over = ev_with_push(p_over, p_under, odds_over)
        ev_under = ev_with_push(p_under, p_over, odds_under)
        k_over = kelly_with_push(p_over, p_under, odds_over, p_push) * KELLY_FRACTION * 100.0
        k_under = kelly_with_push(p_under, p_over, odds_under, p_push) * KELLY_FRACTION * 100.0
        if ev_over >= ev_under and ev_over > 0:
            rec_text, kelly_pct = "OVER", min(k_over, MAX_STAKE_PCT)
        elif ev_under > ev_over and ev_under > 0:
            rec_text, kelly_pct = "UNDER", min(k_under, MAX_STAKE_PCT)
        else:
            rec_text, kelly_pct = "Пропустить (нет value)", 0.0

        # ---------- Вывод результатов ----------
        st.markdown("### 📊 Результат расчёта")
        res_c1, res_c2, res_c3, res_c4 = st.columns(4)
        res_c1.metric("Ожидаемый тотал λ", f"{lam:.2f}")
        res_c2.metric("P(ТБ {:.1f})".format(line), f"{p_over * 100:.1f}%")
        res_c3.metric("P(ТМ {:.1f})".format(line), f"{p_under * 100:.1f}%")
        res_c4.metric("Модель", dist_model)
        st.caption(f"Дисперсия: {var:.2f} ({var_src}) · Вклад A: {comp_a:.2f} · Вклад B: {comp_b:.2f}"
                   + (f" · Контекст: ×{context_factor}" if context_factor != 1.0 else "")
                   + (f" · Судья: ×{ref_mult}" if ref_mult != 1.0 else ""))
        if p_push > 0: st.caption(f"P(пуш по линии {line}): {p_push * 100:.1f}%")

        ev1, ev2, ev3, ev4 = st.columns(4)
        ev1.metric("EV ТБ", f"{ev_over * 100:+.1f}%")
        ev2.metric("EV ТМ", f"{ev_under * 100:+.1f}%")
        ev3.metric("Kelly (доля банка)", f"{kelly_pct:.2f}%")
        ev4.metric("Ставка", f"{bank * kelly_pct / 100:.2f} ед.")
        if rec_text.startswith("Пропустить"):
            st.info("🚫 Положительного EV нет — рекомендуем пропустить этот матч.")
        else:
            st.success(f"✅ Рекомендация: **{rec_text}** по линии {line} "
                       f"(кэф {odds_over if rec_text == 'OVER' else odds_under}) · "
                       f"ставка {bank * kelly_pct / 100:.2f} ед. ({kelly_pct:.2f}% банка)")

        # Распределение тотала
        max_k = int(max(lam * 2.5, line + 6)) + 2
        ks = list(range(max(0, int(line - 8) - 2), max_k))
        probs = [get_pmf(k, lam, var, cfg["nb_threshold"]) for k in ks]
        chart_df = pd.DataFrame({"k": [str(k) for k in ks], "p": probs})
        bar = alt.Chart(chart_df).mark_bar().encode(
            x=alt.X("k:N", title="Тотал", sort=None),
            y=alt.Y("p:Q", title="Вероятность", axis=alt.Axis(format="%")),
            tooltip=["k", alt.Tooltip("p:Q", format=".3%")],
        ).properties(height=220, title="Распределение тотала")
        vline = alt.Chart(pd.DataFrame({"x": [str(int(line))]})).mark_rule(color="red").encode(x="x:N")
        st.altair_chart(bar + vline, use_container_width=True)

# ---------- Запись ставки, закрытие, история, калибровка ----------

tab_calc, tab_calib, tab_hist = st.tabs(["📝 Запись ставки", "🎯 Калибровка", "📚 История"])

hist_path = history_path(sport_choice)
hist = load_history(hist_path, sport_choice)

with tab_calc:
    if calc_ok and not rec_text.startswith("Пропустить"):
        c_r1, c_r2 = st.columns([2, 1])
        with c_r1:
            stake_input = st.number_input("Сумма ставки (ед.)", min_value=0.0, step=0.5,
                                          value=round(bank * kelly_pct / 100, 2),
                                          key=f"stake_input_{sport_choice}")
        with c_r2:
            if st.button("💾 Записать ставку в историю", type="primary"):
                rec = {"sport": sport_choice,
                       "datetime": datetime.now().isoformat(timespec="seconds"),
                       "league_slug": league_slug,
                       "home_id": st.session_state["teams"].get(team_a, team_a) if st.session_state.get("teams") else team_a,
                       "away_id": st.session_state["teams"].get(team_b, team_b) if st.session_state.get("teams") else team_b,
                       "match": f"{team_a} vs {team_b}", "referee": referee_name,
                       "match_context": context_label if cfg["match_context"] else "",
                       "line": line, "odds_over": odds_over, "odds_under": odds_under,
                       "a_home_season": a_season, "b_away_season": b_season,
                       "a_last": a_last_str.strip(), "b_last": b_last_str.strip(),
                       "weight_last": weight_last,
                       "a_mixed": round(a_mixed, 2), "b_mixed": round(b_mixed, 2),
                       "lam": lam, "variance": round(var, 2) if var else None,
                       "dist_model": dist_model, "p_over": round(p_over, 4),
                       "p_push": round(p_push, 4), "p_under": round(p_under, 4),
                       "ev_over": round(ev_over, 4), "ev_under": round(ev_under, 4),
                       "recommendation": rec_text, "kelly_pct": round(kelly_pct, 2),
                       "stake": stake_input,
                       cfg["actual_col"]: None, "result": "", "profit": None}
                append_history(hist_path, rec)
                set_flash("success", "Ставка записана в историю.")
                st.rerun()
    else:
        st.caption("Расчёт с положительным EV недоступен — запись ставки скрыта.")

with tab_calib:
    st.caption("Калибровка Platt по вашей истории: сравнивает прогноз P(ТБ) с фактическими исходами.")
    h_cal = hist[(hist["p_over"].notna()) & (hist["result"].isin(("WIN", "LOSS")))].copy()
    if len(h_cal) < 20:
        st.info(f"Для калибровки нужно ≥ 20 закрытых ставок. Сейчас: {len(h_cal)}.")
    else:
        y = (h_cal["result"] == "WIN").astype(int).tolist()
        p = h_cal["p_over"].tolist()
        if st.button("🎓 Обучить калибровку на истории"):
            a_c, b_c = fit_platt(p, y)
            st.session_state[f"cal_params_{sport_choice}"] = {"a": a_c, "b": b_c, "n": len(y)}
            set_flash("success", f"Калибровка обучена на {len(y)} ставках (a={a_c:.3f}, b={b_c:.3f}).")
        cal_now = st.session_state.get(f"cal_params_{sport_choice}")
        if cal_now:
            st.caption(f"Параметры: a={cal_now['a']:.3f}, b={cal_now['b']:.3f}, n={cal_now['n']}")
            st.toggle("Применять калибровку к текущему расчёту", key=f"apply_cal_{sport_choice}")
            # качество: Brier до/после
            p_cal = [platt_apply(x, cal_now["a"], cal_now["b"], cal_now["n"]) for x in p]
            brier_raw = sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(y)
            brier_cal = sum((pi - yi) ** 2 for pi, yi in zip(p_cal, y)) / len(y)
            st.caption(f"Brier до: {brier_raw:.4f} · после: {brier_cal:.4f}"
                       + (" · улучшение ✅" if brier_cal < brier_raw else " · ухудшение — калибровку лучше выключить"))

with tab_hist:
    if hist.empty:
        st.caption("История пуста. Записывайте ставки — со временем появится статистика и калибровка.")
    else:
        show_cols = [c for c in ("datetime", "match", "line", "recommendation", "odds_over", "odds_under",
                                 "lam", "p_over", "stake", cfg["actual_col"], "result", "profit") if c in hist.columns]
        st.dataframe(hist[show_cols].tail(30), use_container_width=True)
        closed = hist[hist["result"].isin(("WIN", "LOSS", "PUSH"))]
        if not closed.empty:
            wins = (closed["result"] == "WIN").sum()
            losses = (closed["result"] == "LOSS").sum()
            profit = closed["profit"].fillna(0).sum()
            turnover = closed["stake"].fillna(0).sum()
            roi = profit / turnover * 100 if turnover > 0 else 0.0
            m_h1, m_h2, m_h3, m_h4 = st.columns(4)
            m_h1.metric("Закрыто ставок", len(closed))
            m_h2.metric("Win rate", f"{wins / max(wins + losses, 1) * 100:.1f}%")
            m_h3.metric("Профит", f"{profit:+.2f} ед.")
            m_h4.metric("ROI", f"{roi:+.1f}%")

    # Онлайн-проверка и ручное закрытие
    st.markdown("#### Закрытие ставок")
    pending = hist[hist["result"].isna() | (hist["result"] == "")]
    if pending.empty:
        st.caption("Открытых ставок нет.")
    else:
        idx_list = pending.index.tolist()
        labels = [f"#{i} {pending.loc[i, 'match']} · линия {pending.loc[i, 'line']} · {pending.loc[i, 'recommendation']}" for i in idx_list]
        sel = st.selectbox("Открытая ставка", labels, key=f"pending_sel_{sport_choice}")
        sel_idx = idx_list[labels.index(sel)] if sel in labels else idx_list[0]
        cc1, cc2 = st.columns([1, 1])
        with cc1:
            actual_val = st.number_input(cfg["actual_col_label"], min_value=0.0, max_value=200.0, step=1.0,
                                         key=f"actual_input_{sport_choice}")
        with cc2:
            if st.button("✅ Зафиксировать результат"):
                _settle_row(hist, sel_idx, actual_val)
                # перезапись CSV с обновлённой строкой
                try:
                    hist.to_csv(hist_path, index=False, encoding="utf-8")
                    set_flash("success", f"Ставка #{sel_idx} закрыта.")
                    st.rerun()
                except Exception as e:
                    set_flash("error", f"Не удалось сохранить историю: {e}")
