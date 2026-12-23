import streamlit as st
import requests
import pandas as pd
import math
import os
import re
import time
import calendar
import difflib
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

st.set_page_config(page_title="Калькулятор угловых 2026/2027", layout="wide")

_ST_VER = tuple(int(x) for x in st.__version__.split(".")[:2] if x.isdigit())
if _ST_VER < (1, 30):
    st.error("Требуется Streamlit >= 1.30. Обновите библиотеку: pip install -U streamlit")
    st.stop()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(BASE_DIR, "corners_bets_history_v1.csv")
MAX_STAKE_PCT = 4.0
KELLY_FRACTION = 0.25
NB_THRESHOLD = 1.05  # для угловых; в фолах 1.03 — осознанный рассинхрон
MAX_WORKERS_TEAM = 8
MAX_WORKERS_LEAGUE = 8
MAX_WORKERS_MONTHS = 6

FIELDNAMES = (
    "datetime", "league_slug", "home_id", "away_id", "match", "match_context",
    "line", "odds_over", "odds_under",
    "a_home_season", "b_away_season", "a_last", "b_last", "weight_last",
    "a_mixed", "b_mixed", "lam", "variance", "dist_model",
    "p_over", "p_push", "p_under",
    "ev_over", "ev_under", "recommendation", "kelly_pct",
    "stake", "actual_corners", "result", "profit"
)

# actual_corners НЕ входит в NUMERIC_COLS: допускает NaN (матч не сыгран)
NUMERIC_COLS = {
    "line", "odds_over", "odds_under", "a_home_season", "b_away_season",
    "a_last", "b_last", "weight_last", "a_mixed", "b_mixed", "lam",
    "variance", "p_over", "p_push", "p_under", "ev_over", "ev_under",
    "kelly_pct", "stake", "profit"
}

LEAGUES_MAP = {
    "🇬🇧 Англия — Премьер-лига (EPL)": "eng.1",
    "🇬🇧 Англия — Чемпионшип": "eng.2",
    "🇬🇧 Англия — Лига 1": "eng.3",
    "🇬🇧 Англия — Лига 2": "eng.4",
    "🇪🇸 Испания — Ла Лига": "esp.1",
    "🇪🇸 Испания — Сегунда": "esp.2",
    "🇮🇹 Италия — Серия А": "ita.1",
    "🇮🇹 Италия — Серия Б": "ita.2",
    "🇩🇪 Германия — Бундеслига": "ger.1",
    "🇩🇪 Германия — 2. Бундеслига": "ger.2",
    "🇩🇪 Германия — 3. Лига": "ger.3",
    "🇫🇷 Франция — Лига 1": "fra.1",
    "🇫🇷 Франция — Лига 2": "fra.2",
    "🇷🇺 Россия — Премьер-лига (РПЛ)": "rus.1",
    "🇳🇱 Нидерланды — Эредивизи": "ned.1",
    "🇳🇱 Нидерланды — Первый дивизион": "ned.2",
    "🇵🇹 Португалия — Примейра": "por.1",
    "🇹🇷 Турция — Суперлига": "tur.1",
    "🇧🇪 Бельгия — Про-лига": "bel.1",
    "🇬🇧 Шотландия — Премьершип": "sco.1",
    "🇬🇧 Шотландия — Чемпионшип": "sco.2",
    "🇦🇹 Австрия — Бундеслига": "aut.1",
    "🇨🇭 Швейцария — Суперлига": "sui.1",
    "🇬🇷 Греция — Суперлига": "gre.1",
    "🇩🇰 Дания — Суперлига": "den.1",
    "🇸🇪 Швеция — Аллсвенскан": "swe.1",
    "🇳🇴 Норвегия — Элитсерия": "nor.1",
    "🇸🇦 Саудовская Аравия — Про-лига": "ksa.1",
    "🇯🇵 Япония — Джей-лига 1": "jpn.1",
    "🇦🇺 Австралия — А-Лига": "aus.1",
    "🇪🇺 Лига чемпионов УЕФА": "uefa.champions",
    "🇪🇺 Лига Европы УЕФА": "uefa.europa",
    "🇪🇺 Лига конференций УЕФА": "uefa.europa.conf",
    "🇺🇸 США — МЛС": "usa.1",
    "🇲🇽 Мексика — Лига МХ": "mex.1",
    "🇧🇷 Бразилия — Серия А": "bra.1",
    "🇦🇷 Аргентина — Примера": "arg.1"
}

_FB_BASE = "https://fbref.com"
_FB_PATHS = {
    "eng.1": "9/Premier-League-Stats",
    "eng.2": "10/Championship-Stats",
    "eng.3": "15/League-One-Stats",
    "eng.4": "16/League-Two-Stats",
    "esp.1": "12/La-Liga-Stats",
    "esp.2": "17/Segunda-Division-Stats",
    "ita.1": "11/Serie-A-Stats",
    "ita.2": "18/Serie-B-Stats",
    "ger.1": "20/Bundesliga-Stats",
    "ger.2": "33/2-Bundesliga-Stats",
    "ger.3": "59/3-Liga-Stats",
    "fra.1": "13/Ligue-1-Stats",
    "fra.2": "60/Ligue-2-Stats",
    "ned.1": "23/Eredivisie-Stats",
    "por.1": "32/Primeira-Liga-Stats",
    "bra.1": "24/Serie-A-Stats",
    "usa.1": "22/Major-League-Soccer-Stats",
    "uefa.champions": "8/Champions-League-Stats",
    "uefa.europa": "19/Europa-League-Stats",
}
FBREF_LEAGUES_MAP = {k: f"{_FB_BASE}/{v}" for k, v in _FB_PATHS.items()}

CALENDAR_LEAGUES = {"usa.1", "bra.1", "arg.1", "jpn.1", "nor.1", "swe.1"}

LEAGUE_AVG_CORNERS = {
    "eng.1": 10.6, "eng.2": 10.4, "eng.3": 10.3, "eng.4": 10.2,
    "esp.1": 9.4,  "esp.2": 9.2,
    "ita.1": 9.8,  "ita.2": 9.7,
    "ger.1": 10.1, "ger.2": 10.2, "ger.3": 10.0,
    "fra.1": 9.5,  "fra.2": 9.3,
    "rus.1": 9.8,
    "ned.1": 10.5, "ned.2": 10.3,
    "por.1": 10.1,
    "tur.1": 9.9,
    "bel.1": 10.2,
    "sco.1": 10.5, "sco.2": 10.1,
    "aut.1": 10.0,
    "sui.1": 10.1,
    "gre.1": 9.3,
    "den.1": 10.0,
    "swe.1": 10.4,
    "nor.1": 10.6,
    "ksa.1": 9.7,
    "jpn.1": 9.8,
    "aus.1": 10.7,
    "uefa.champions": 9.9,
    "uefa.europa": 9.8,
    "uefa.europa.conf": 9.7,
    "usa.1": 10.2,
    "mex.1": 9.8,
    "bra.1": 10.5,
    "arg.1": 9.9
}

CONTEXT_FACTORS = {
    "⚖️ Равный матч (без поправки)": 1.00,
    "🔥 Явный фаворит дома (давление на ворота гостей)": 1.10,
    "🚀 Явный фаворит в гостях (ожидается открытая игра)": 1.06,
    "🛡️ Закрытый / низовой матч (оба играют от обороны)": 0.92,
}

CORNER_STAT_KEYS = ("wonCorners", "cornerKicks", "corners")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
ESPN_BASE_URL = "".join(("https:", "//", "site.api.", "espn", ".com/apis/site/v2/sports/soccer"))


# ----------------------------- МАТЕМАТИКА -----------------------------

def poisson_pmf(k, lam):
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    log_prob = k * math.log(lam) - lam - math.lgamma(k + 1)
    return math.exp(log_prob)


def neg_binom_pmf(k, lam, var):
    if var is None or var <= lam * NB_THRESHOLD:
        return poisson_pmf(k, lam)
    p = lam / var
    r = min(10000.0, (lam ** 2) / (var - lam))
    log_coeff = math.lgamma(k + r) - math.lgamma(k + 1) - math.lgamma(r)
    log_prob = log_coeff + r * math.log(p) + k * math.log(1.0 - p)
    return math.exp(log_prob)


def get_pmf(k, lam, var):
    if var is not None and var > lam * NB_THRESHOLD:
        return neg_binom_pmf(k, lam, var)
    return poisson_pmf(k, lam)


def get_cdf(k, lam, var):
    return sum(get_pmf(i, lam, var) for i in range(k + 1))


def calculate_probabilities(lam, line, var=None):
    is_integer_line = float(line).is_integer()
    threshold = int(math.floor(line))
    if is_integer_line:
        p_push = get_pmf(threshold, lam, var)
        p_under = get_cdf(threshold - 1, lam, var) if threshold > 0 else 0.0
        p_over = max(0.0, 1.0 - p_under - p_push)
    else:
        p_push = 0.0
        p_under = get_cdf(threshold, lam, var)
        p_over = max(0.0, 1.0 - p_under)
    return p_over, p_push, p_under


def ev_with_push(p_win, p_lose, odds):
    return p_win * (odds - 1.0) - p_lose


def kelly_with_push(p_win, p_lose, odds):
    b = odds - 1.0
    return max(0.0, (p_win * b - p_lose) / b) if b > 0 else 0.0


# ----------------------------- ВСПОМОГАТЕЛЬНОЕ -----------------------------

def set_flash(level, msg):
    if "flash_queue" not in st.session_state:
        st.session_state["flash_queue"] = []
    queue = st.session_state["flash_queue"]
    if (level, msg) not in queue:
        queue.append((level, msg))


def parse_series(raw_str):
    s = str(raw_str).lower()
    if "," in s and "." in s:
        s = s.replace(",", " ")
    else:
        s = s.replace(",", ".")
    cleaned = re.sub(r"[^0-9.\-\s]", " ", s).strip()
    if not cleaned:
        raise ValueError("Пустая строка")
    nums = [float(x) for x in cleaned.split()]
    if not nums:
        raise ValueError("Нет числовых значений")
    mean_val = sum(nums) / len(nums)
    var_val = sum((x - mean_val) ** 2 for x in nums) / (len(nums) - 1) if len(nums) > 1 else None
    return mean_val, var_val


def _build_month_ranges(league_slug):
    now = datetime.now()
    if league_slug in CALENDAR_LEAGUES:
        y, m = now.year, 1
    else:
        y, m = (now.year, 7) if now.month >= 7 else (now.year - 1, 7)

    ranges = []
    while (y, m) <= (now.year, now.month):
        last = calendar.monthrange(y, m)[1]
        end = now.day if (y == now.year and m == now.month) else last
        ranges.append(f"{y}{m:02d}01-{y}{m:02d}{end:02d}")
        m += 1
        if m > 12:
            m, y = 1, y + 1
    return ranges


# ----------------------------- ESPN -----------------------------

@st.cache_data(ttl=86400)
def _fetch_teams_espn_cached(league_slug):
    url = f"{ESPN_BASE_URL}/{league_slug}/teams"
    resp = requests.get(url, headers=HEADERS, timeout=12)
    if resp.status_code != 200:
        raise RuntimeError(f"ESPN вернул статус HTTP {resp.status_code}")
    data = resp.json()
    teams = {}
    sports = data.get("sports", ())
    if sports:
        leagues = sports[0].get("leagues", ())
        if leagues:
            for item in leagues[0].get("teams", ()):
                t = item.get("team", {})
                if t.get("displayName") and t.get("id"):
                    teams[t["displayName"]] = str(t["id"])
    if not teams and "teams" in data:
        for item in data.get("teams", ()):
            t = item.get("team", item)
            if t.get("displayName") and t.get("id"):
                teams[t["displayName"]] = str(t["id"])
    if not teams:
        raise ValueError("ESPN вернул пустой список команд")
    return dict(sorted(teams.items()))


def fetch_teams_espn(league_slug):
    try:
        return _fetch_teams_espn_cached(league_slug), None
    except Exception as e:
        return {}, f"ошибка загрузки списка команд: {e}"


@st.cache_data(ttl=3600)
def _fetch_team_corners_espn_cached(league_slug, team_id, is_home_target):
    sched_url = f"{ESPN_BASE_URL}/{league_slug}/teams/{team_id}/schedule"
    resp = requests.get(sched_url, headers=HEADERS, timeout=15)
    if resp.status_code != 200:
        raise RuntimeError(f"расписание команды недоступно (HTTP {resp.status_code})")
    events = sorted(resp.json().get("events", ()), key=lambda x: x.get("date", ""))

    # Для UEFA: root = "uefa." — подтягиваются все еврокубки (осознанный компромисс)
    is_uefa = league_slug.startswith("uefa.")
    root = league_slug.split(".")[0] + "."
    completed_ids = []
    for ev in events:
        comps = ev.get("competitions", ())
        if not comps or not comps[0].get("status", {}).get("type", {}).get("completed"):
            continue
        ev_league = ev.get("league", {}).get("slug", league_slug)
        if is_uefa:
            if not str(ev_league).startswith(root):
                continue
        elif ev_league != league_slug:
            continue
        if ev.get("id"):
            completed_ids.append(ev["id"])

    def get_game_stats(ev_id):
        try:
            s_resp = requests.get(
                f"{ESPN_BASE_URL}/{league_slug}/summary",
                params={"event": ev_id},
                headers=HEADERS,
                timeout=12
            )
            if s_resp.status_code != 200:
                return None
            s_data = s_resp.json()
            team_corners, opp_corners, is_home = None, None, None
            for t_box in s_data.get("boxscore", {}).get("teams", ()):
                tid = str(t_box.get("team", {}).get("id"))
                home_away = t_box.get("homeAway", "")
                corners_val = None
                for stat in t_box.get("statistics", ()):
                    if stat.get("name") in CORNER_STAT_KEYS:
                        try:
                            corners_val = float(stat.get("displayValue", 0))
                            break
                        except ValueError:
                            pass
                if corners_val is not None:
                    if tid == str(team_id):
                        team_corners = corners_val
                        is_home = (home_away == "home")
                    else:
                        opp_corners = corners_val
            return (team_corners, opp_corners, is_home) if team_corners is not None else None
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=MAX_WORKERS_TEAM) as executor:
        results = list(executor.map(get_game_stats, completed_ids))

    venue_for, venue_against, all_for, all_totals = [], [], [], []
    for item in results:
        if item is not None:
            team_corners, opp_corners, is_home = item
            all_for.append(team_corners)
            if opp_corners is not None:
                all_totals.append(team_corners + opp_corners)
            if is_home == is_home_target:
                venue_for.append(team_corners)
                if opp_corners is not None:
                    venue_against.append(opp_corners)

    season_avg = (
        sum(venue_for) / len(venue_for)
        if venue_for
        else (sum(all_for) / len(all_for) if all_for else 5.0)
    )
    conceded_avg = sum(venue_against) / len(venue_against) if venue_against else 0.0
    return {
        "season_avg": round(season_avg, 2),
        "conceded_avg": round(conceded_avg, 2),
        "last_10": all_for[-10:],
        "last_10_totals": all_totals[-10:],
        "found_games": len(all_for),
        "venue_games": len(venue_for)
    }


def fetch_team_corners_espn(league_slug, team_id, is_home_target):
    try:
        return _fetch_team_corners_espn_cached(league_slug, team_id, is_home_target), None
    except Exception as e:
        fallback_prof = {
            "season_avg": 5.0, "conceded_avg": 0.0,
            "last_10": [], "last_10_totals": [],
            "found_games": 0, "venue_games": 0
        }
        return fallback_prof, str(e)


@st.cache_data(ttl=604800)
def fetch_season_league_avg(league_slug, fallback_avg):
    try:
        sb_url = f"{ESPN_BASE_URL}/{league_slug}/scoreboard"
        month_ranges = _build_month_ranges(league_slug)

        def fetch_month_ids(date_range):
            try:
                r = requests.get(sb_url, params={"dates": date_range, "limit": 1000},
                                 headers=HEADERS, timeout=12)
                if r.status_code != 200:
                    return []
                ids = []
                for ev in r.json().get("events", ()):
                    comps = ev.get("competitions", ({},))
                    if comps and comps[0].get("status", {}).get("type", {}).get("completed") and ev.get("id"):
                        ids.append(ev["id"])
                return ids
            except Exception:
                return []

        with ThreadPoolExecutor(max_workers=MAX_WORKERS_MONTHS) as ex:
            month_results = list(ex.map(fetch_month_ids, month_ranges))

        completed_ids = list(dict.fromkeys(i for sub in month_results for i in sub if i))
        if len(completed_ids) < 10:
            return fallback_avg, 0

        def get_match_corners(ev_id):
            try:
                r = requests.get(f"{ESPN_BASE_URL}/{league_slug}/summary",
                                 params={"event": ev_id}, headers=HEADERS, timeout=12)
                if r.status_code != 200:
                    return None
                total, cnt = 0.0, 0
                for tb in r.json().get("boxscore", {}).get("teams", ()):
                    for st_ in tb.get("statistics", ()):
                        if st_.get("name") in CORNER_STAT_KEYS:
                            try:
                                total += float(st_.get("displayValue", 0))
                                cnt += 1
                                break
                            except ValueError:
                                pass
                return total if (cnt == 2 and total > 0) else None
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=MAX_WORKERS_LEAGUE) as ex:
            results = list(ex.map(get_match_corners, completed_ids))

        totals = [x for x in results if x is not None]
        return (round(sum(totals) / len(totals), 2), len(totals)) if len(totals) >= 10 else (fallback_avg, 0)
    except Exception:
        return fallback_avg, 0


# ----------------------------- FBREF -----------------------------

@st.cache_data(ttl=43200)
def fetch_league_table_fbref(league_slug):
    url = FBREF_LEAGUES_MAP.get(league_slug)
    if not url:
        return pd.DataFrame(), "лига отсутствует в карте FBref"
    try:
        time.sleep(2.0)
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code == 403:
            return pd.DataFrame(), "FBref заблокировал запрос (HTTP 403 / Cloudflare)"
        if resp.status_code != 200:
            return pd.DataFrame(), f"FBref вернул статус HTTP {resp.status_code}"

        clean_html = resp.text.replace("<!--", "").replace("-->", "")
        tables = pd.read_html(clean_html)
        for df in tables:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.droplevel(0)
            if {"Squad", "90s", "CK", "MP", "Min"}.issubset(df.columns):
                res = df.loc[:, ("Squad", "90s", "CK")].copy()
                res = res[res.get("Squad") != "Squad"]
                for col in ("90s", "CK"):
                    res[col] = pd.to_numeric(res.get(col), errors="coerce")
                res = res.dropna(subset=("90s", "CK"))
                res = res[res.get("90s") > 0]
                if not res.empty:
                    res["corners_avg"] = (res.get("CK") / res.get("90s")).round(2)
                    return res.drop_duplicates(subset=("Squad",), keep="first"), None
        return pd.DataFrame(), "на странице FBref не найдена таблица с колонками CK / MP / Min"
    except Exception as e:
        return pd.DataFrame(), f"ошибка парсинга FBref: {e}"


def get_team_fbref_fallback(league_slug, team_name):
    df, err_reason = fetch_league_table_fbref(league_slug)
    if df.empty:
        return None, err_reason
    squads = df.get("Squad").astype(str).tolist()
    matches = difflib.get_close_matches(team_name, squads, n=1, cutoff=0.45)
    if not matches:
        return None, f"команда «{team_name}» не найдена в таблице FBref"
    row = df[df.get("Squad") == matches[0]].iloc[0]
    return {
        "matched_name": matches[0],
        "season_avg": float(row.get("corners_avg")),
        "conceded_avg": 0.0,
        "games": int(round(row.get("90s")))
    }, None


# ----------------------------- РЕЗУЛЬТАТЫ МАТЧЕЙ -----------------------------

def fetch_match_result_espn(league_slug, home_id, away_id, saved_dt_str):
    if pd.isna(league_slug) or pd.isna(home_id) or pd.isna(away_id) or pd.isna(saved_dt_str):
        return None
    l_slug = str(league_slug).strip()
    h_id_clean = str(home_id).strip().split(".")[0]
    a_id_clean = str(away_id).strip().split(".")[0]
    dt_clean = str(saved_dt_str).strip()

    if (not l_slug or l_slug.lower() == "nan"
            or not h_id_clean or h_id_clean.lower() == "nan"
            or not a_id_clean or a_id_clean.lower() == "nan"
            or not dt_clean or dt_clean.lower() == "nan"):
        return None

    try:
        saved_date = None
        for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%Y/%m/%d"):
            try:
                saved_date = datetime.strptime(dt_clean[:10], fmt).date()
                break
            except ValueError:
                continue
        if saved_date is None:
            return None

        sched_url = f"{ESPN_BASE_URL}/{l_slug}/teams/{h_id_clean}/schedule"
        resp = requests.get(sched_url, headers=HEADERS, timeout=12)
        if resp.status_code != 200:
            return None

        target_ev_id = None
        for ev in resp.json().get("events", ()):
            comps = ev.get("competitions", ())
            if not comps or not comps[0].get("status", {}).get("type", {}).get("completed"):
                continue
            ev_date_str = ev.get("date", "")[:10]
            if ev_date_str:
                try:
                    ev_date = datetime.strptime(ev_date_str, "%Y-%m-%d").date()
                except ValueError:
                    continue
                if abs((ev_date - saved_date).days) > 10:
                    continue
            competitors = comps[0].get("competitors", ())
            h_match = any(str(c.get("team", {}).get("id")) == h_id_clean and c.get("homeAway") == "home" for c in competitors)
            a_match = any(str(c.get("team", {}).get("id")) == a_id_clean and c.get("homeAway") == "away" for c in competitors)
            if h_match and a_match:
                target_ev_id = ev.get("id")
                break

        if not target_ev_id:
            return None

        s_resp = requests.get(f"{ESPN_BASE_URL}/{l_slug}/summary",
                              params={"event": target_ev_id}, headers=HEADERS, timeout=12)
        if s_resp.status_code != 200:
            return None

        total_corners, teams_found = 0.0, 0
        for t_box in s_resp.json().get("boxscore", {}).get("teams", ()):
            for stat in t_box.get("statistics", ()):
                if stat.get("name") in CORNER_STAT_KEYS:
                    try:
                        total_corners += float(stat.get("displayValue", 0))
                        teams_found += 1
                        break
                    except ValueError:
                        pass

        return round(total_corners, 1) if teams_found == 2 else None
    except Exception:
        return None


# ----------------------------- ИСТОРИЯ -----------------------------

def normalize_history_df(df):
    df = df.loc[:, ~df.columns.duplicated()].copy()
    for col in FIELDNAMES:
        if col not in df.columns:
            if col == "actual_corners":
                df[col] = float("nan")
            elif col in NUMERIC_COLS:
                df[col] = 0.0
            elif col == "result":
                df[col] = "PENDING"
            else:
                df[col] = ""
    for col in NUMERIC_COLS:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    # actual_corners допускает NaN (не сыграно) — не заполняем нулём
    df["actual_corners"] = pd.to_numeric(df["actual_corners"], errors="coerce")
    s = df["result"].astype(object).where(df["result"].notna(), "PENDING").astype(str)
    df["result"] = s.replace({"nan": "PENDING", "<NA>": "PENDING", "None": "PENDING", "": "PENDING"})
    for col in FIELDNAMES:
        if col in NUMERIC_COLS or col in ("actual_corners", "result"):
            continue
        s = df[col].astype(object).where(df[col].notna(), "").astype(str)
        df[col] = s.replace({"nan": "", "<NA>": "", "None": ""})
    return df.loc[:, FIELDNAMES].copy()


def load_history():
    if "history_df" in st.session_state:
        return st.session_state["history_df"]

    if os.path.isfile(HISTORY_FILE):
        try:
            df = pd.read_csv(HISTORY_FILE, encoding="utf-8-sig")
            df = normalize_history_df(df)
            st.session_state["history_df"] = df
            return df
        except Exception as e:
            set_flash("warning", f"Не удалось прочитать локальный файл истории: {e}")

    empty_df = normalize_history_df(pd.DataFrame(columns=FIELDNAMES))
    st.session_state["history_df"] = empty_df
    return empty_df


def save_history_df(df):
    df = normalize_history_df(df)
    for col in ("stake", "profit", "kelly_pct"):
        df[col] = df[col].round(2)
    st.session_state["history_df"] = df
    try:
        df.to_csv(HISTORY_FILE, index=False, encoding="utf-8-sig")
    except Exception as e:
        set_flash("warning", f"Данные обновлены в сессии, но не удалось записать файл на диск: {e}")


# ----------------------------- UI -----------------------------

st.title("🚩 Калькулятор тотала угловых (Сезон 2026/2027)")

if "flash_queue" in st.session_state:
    while st.session_state["flash_queue"]:
        level, msg = st.session_state["flash_queue"].pop(0)
        {"success": st.success, "info": st.info, "warning": st.warning, "error": st.error}.get(level, st.info)(msg)

with st.sidebar:
    st.header("📁 Своя база (CSV)")
    st.caption("Для редких лиг загрузите CSV со столбцами: team, home_corners, away_corners, home_conceded, away_conceded, last_5")
    uploaded_csv = st.file_uploader("Загрузить таблицу угловых", type=("csv",))
    sample_csv = (
        "team,home_corners,away_corners,home_conceded,away_conceded,last_5\n"
        "Team A,6.2,4.8,4.1,5.3,7 5 6 8 4\n"
        "Team B,5.4,4.2,4.7,5.9,4 6 5 3 5"
    )
    st.download_button("📄 Скачать шаблон CSV", sample_csv.encode("utf-8"), "corners_template.csv", "text/csv")
    st.divider()
    if st.button("🔄 Сбросить кэш данных (ESPN/FBref)", use_container_width=True):
        st.cache_data.clear()
        set_flash("info", "Кэш данных очищен — при следующем запросе статистика загрузится заново.")
        st.rerun()
    st.caption("ℹ️ На Streamlit Cloud файловая система эфемерна — скачивайте CSV истории перед закрытием.")

tab_calc, tab_hist = st.tabs(("📊 Новый расчет", "📜 История и статистика"))

with tab_calc:
    defaults = {
        "team_a": "Home Team", "team_b": "Away Team",
        "league_slug": "", "home_id": "", "away_id": "",
        "a_season": 5.5, "b_season": 4.5,
        "a_last_str": "5.5", "b_last_str": "4.5",
        "a_conceded": 0.0, "b_conceded": 0.0,
        "a_totals": [], "b_totals": [],
        "league_avg": 10.0,
        "match_context": "⚖️ Равный матч (без поправки)"
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    st.subheader("1. Источник статистики (Сезон 2026/2027)")
    source_mode = st.radio(
        "Выберите способ ввода:",
        (
            "🌐 Автозагрузка онлайн (ESPN + резерв FBref)",
            "📁 Из загруженного CSV-файла",
            "✍️ Ручной ввод данных"
        ),
        horizontal=True
    )

    if source_mode == "🌐 Автозагрузка онлайн (ESPN + резерв FBref)":
        try:
            selected_league_name = st.selectbox("Выберите лигу", list(LEAGUES_MAP.keys()))
            st.caption("ℹ️ Основной источник — ESPN API. Резервный парсинг FBref может быть недоступен из-за защиты Cloudflare.")
            league_slug = LEAGUES_MAP.get(selected_league_name, "eng.1")
            teams, teams_err = fetch_teams_espn(league_slug)

            if teams_err:
                st.warning(f"Не удалось получить команды лиги: {teams_err}. Используйте загрузку CSV или ручной ввод.")
            elif not teams:
                st.warning("Список команд для этой лиги временно недоступен.")
            else:
                col_t1, col_t2, col_btn = st.columns((2, 2, 1))
                sel_home = col_t1.selectbox("Хозяева (Команда A)", list(teams.keys()), index=0)
                sel_away = col_t2.selectbox("Гости (Команда B)", list(teams.keys()), index=min(1, len(teams) - 1))
                col_btn.write("")
                col_btn.write("")
                if col_btn.button("📥 Загрузить данные", use_container_width=True):
                    if sel_home == sel_away:
                        st.warning("Выберите разные команды.")
                    else:
                        with st.spinner("Собираем статистику угловых команд и лиги..."):
                            prof_a, err_prof_a = fetch_team_corners_espn(league_slug, teams.get(sel_home), True)
                            prof_b, err_prof_b = fetch_team_corners_espn(league_slug, teams.get(sel_away), False)
                            fallback_val = LEAGUE_AVG_CORNERS.get(league_slug, 10.0)
                            live_l_avg, total_l_games = fetch_season_league_avg(league_slug, fallback_val)

                            st.session_state["league_slug"] = league_slug
                            st.session_state["home_id"] = teams.get(sel_home, "")
                            st.session_state["away_id"] = teams.get(sel_away, "")
                            st.session_state["team_a"] = sel_home
                            st.session_state["team_b"] = sel_away
                            st.session_state["league_avg"] = live_l_avg

                            if prof_a.get("found_games", 0) > 0 and prof_b.get("found_games", 0) > 0:
                                st.session_state["a_season"] = prof_a.get("season_avg", 5.0)
                                st.session_state["b_season"] = prof_b.get("season_avg", 5.0)
                                st.session_state["a_conceded"] = prof_a.get("conceded_avg", 0.0)
                                st.session_state["b_conceded"] = prof_b.get("conceded_avg", 0.0)
                                st.session_state["a_totals"] = prof_a.get("last_10_totals", [])
                                st.session_state["b_totals"] = prof_b.get("last_10_totals", [])
                                st.session_state["a_last_str"] = (
                                    " ".join(str(int(x)) for x in prof_a.get("last_10", ()))
                                    if prof_a.get("last_10") else str(prof_a.get("season_avg", 5.0))
                                )
                                st.session_state["b_last_str"] = (
                                    " ".join(str(int(x)) for x in prof_b.get("last_10", ()))
                                    if prof_b.get("last_10") else str(prof_b.get("season_avg", 5.0))
                                )
                                league_info = f"по {total_l_games} играм лиги" if total_l_games > 0 else "база"
                                set_flash(
                                    "success",
                                    f"Готово (ESPN)! {sel_home} ({prof_a.get('found_games')} игр, дома: {prof_a.get('venue_games')}), "
                                    f"{sel_away} ({prof_b.get('found_games')} игр, в гостях: {prof_b.get('venue_games')}) | "
                                    f"Среднее лиги: {live_l_avg} ({league_info})"
                                )
                            else:
                                st.session_state["a_totals"] = []
                                st.session_state["b_totals"] = []
                                fb_a, err_fb_a = get_team_fbref_fallback(league_slug, sel_home)
                                fb_b, err_fb_b = get_team_fbref_fallback(league_slug, sel_away)
                                if fb_a and fb_b:
                                    st.session_state["a_season"] = fb_a.get("season_avg", 5.0)
                                    st.session_state["b_season"] = fb_b.get("season_avg", 5.0)
                                    st.session_state["a_conceded"] = 0.0
                                    st.session_state["b_conceded"] = 0.0
                                    st.session_state["a_last_str"] = str(fb_a.get("season_avg", 5.0))
                                    st.session_state["b_last_str"] = str(fb_b.get("season_avg", 5.0))
                                    set_flash(
                                        "info",
                                        f"Данные загружены из резервного источника FBref (общие средние за сезон без допущенных): "
                                        f"{fb_a.get('matched_name')} ({fb_a.get('games')} игр) и "
                                        f"{fb_b.get('matched_name')} ({fb_b.get('games')} игр)."
                                    )
                                else:
                                    espn_note = err_prof_a or err_prof_b or "ESPN не отдал детальную статистику угловых"
                                    reason = err_fb_a or err_fb_b or "нет данных"
                                    st.session_state["a_season"] = prof_a.get("season_avg", 5.0)
                                    st.session_state["b_season"] = prof_b.get("season_avg", 5.0)
                                    st.session_state["a_conceded"] = 0.0
                                    st.session_state["b_conceded"] = 0.0
                                    st.session_state["a_last_str"] = str(prof_a.get("season_avg", 5.0))
                                    st.session_state["b_last_str"] = str(prof_b.get("season_avg", 5.0))
                                    set_flash(
                                        "warning",
                                        f"Не удалось получить данные из ESPN ({espn_note}), "
                                        f"а резерв FBref недоступен ({reason}) — подставлены базовые значения."
                                    )
                        st.rerun()
        except Exception as e:
            st.error(f"Ошибка загрузки: {e}")

    elif source_mode == "📁 Из загруженного CSV-файла":
        if uploaded_csv is not None:
            try:
                uploaded_csv.seek(0)
                custom_df = pd.read_csv(uploaded_csv)
                required_cols = {"team", "home_corners", "away_corners"}
                if not required_cols.issubset(custom_df.columns):
                    st.error(f"В CSV отсутствуют обязательные колонки: {', '.join(required_cols - set(custom_df.columns))}")
                else:
                    c_teams = custom_df.get("team").astype(str).tolist()
                    col_c1, col_c2, col_cbtn = st.columns((2, 2, 1))
                    c_home = col_c1.selectbox("Хозяева из CSV", c_teams, index=0)
                    c_away = col_c2.selectbox("Гости из CSV", c_teams, index=min(1, len(c_teams) - 1))
                    col_cbtn.write("")
                    col_cbtn.write("")
                    if col_cbtn.button("📥 Подставить из CSV", use_container_width=True):
                        row_a = custom_df[custom_df.get("team") == c_home].iloc[0]
                        row_b = custom_df[custom_df.get("team") == c_away].iloc[0]
                        l_avg_csv = round(float(row_a.get("home_corners")) + float(row_b.get("away_corners")), 1)
                        st.session_state["league_slug"] = ""
                        st.session_state["home_id"] = ""
                        st.session_state["away_id"] = ""
                        st.session_state["a_totals"] = []
                        st.session_state["b_totals"] = []
                        st.session_state["team_a"] = c_home
                        st.session_state["team_b"] = c_away
                        st.session_state["a_season"] = float(row_a.get("home_corners"))
                        st.session_state["b_season"] = float(row_b.get("away_corners"))
                        st.session_state["a_conceded"] = float(row_a.get("home_conceded", 0.0) or 0.0)
                        st.session_state["b_conceded"] = float(row_b.get("away_conceded", 0.0) or 0.0)
                        st.session_state["a_last_str"] = str(row_a.get("last_5", row_a.get("home_corners")))
                        st.session_state["b_last_str"] = str(row_b.get("last_5", row_b.get("away_corners")))
                        st.session_state["league_avg"] = l_avg_csv
                        st.session_state["match_context"] = "⚖️ Равный матч (без поправки)"
                        set_flash("success", f"Данные для матча {c_home} — {c_away} подставлены из CSV!")
                        st.rerun()
            except Exception as e:
                st.error(f"Ошибка чтения CSV: {e}")
        else:
            st.info("Загрузите ваш CSV-файл в боковом меню слева (кнопка >> в левом верхнем углу).")

    else:
        st.session_state["league_slug"] = ""
        st.session_state["home_id"] = ""
        st.session_state["away_id"] = ""
        st.session_state["a_totals"] = []
        st.session_state["b_totals"] = []
        st.info("Заполните названия команд и статистику вручную в блоке ниже.")

    st.subheader("2. Параметры матча")
    c1, c2, c3 = st.columns(3)
    with c1:
        team_a = st.text_input("Команда A (Хозяева)", key="team_a")
        a_season = st.number_input(f"{team_a}: угловые ДОМА за сезон", min_value=0.0, step=0.1, key="a_season")
        a_last_raw = st.text_input(f"{team_a}: последние матчи в турнире (через пробел)", key="a_last_str")
        a_conceded = st.number_input(f"Допускает {team_a} угловых дома", min_value=0.0, step=0.1, key="a_conceded")
    with c2:
        team_b = st.text_input("Команда B (Гости)", key="team_b")
        b_season = st.number_input(f"{team_b}: угловые В ГОСТЯХ за сезон", min_value=0.0, step=0.1, key="b_season")
        b_last_raw = st.text_input(f"{team_b}: последние матчи в турнире (через пробел)", key="b_last_str")
        b_conceded = st.number_input(f"Допускает {team_b} угловых в гостях", min_value=0.0, step=0.1, key="b_conceded")
    with c3:
        w_last = st.slider("Вес последних матчей", 0.0, 1.0, 0.4, 0.05)
        league_avg = st.number_input("Среднее угловых по лиге", min_value=1.0, step=0.5, key="league_avg")
        match_context = st.selectbox("Сценарий / перекос сил", list(CONTEXT_FACTORS.keys()), key="match_context")
        context_mult = CONTEXT_FACTORS.get(match_context, 1.0)
        st.caption(f"Коэффициент сценария: **×{context_mult:.2f}**")

    st.subheader("3. Линия букмекера и банк")
    b1, b2, b3, b4 = st.columns(4)
    line = b1.number_input("Линия тотала", min_value=0.5, value=9.5, step=0.5)
    odds_o = b2.number_input("Коэф. БОЛЬШЕ", min_value=1.01, value=1.90, step=0.01)
    odds_u = b3.number_input("Коэф. МЕНЬШЕ", min_value=1.01, value=1.90, step=0.01)
    bank = b4.number_input("Ваш банк", min_value=0.0, value=10000.0, step=500.0)

    if odds_o < 1.50 or odds_u < 1.50:
        st.warning("⚠️ Коэффициенты выглядят сильно перекошенными (< 1.50) — убедитесь, что выбрана основная равновесная линия тотала.")

    try:
        a_last, a_var = parse_series(a_last_raw)
        b_last, b_var = parse_series(b_last_raw)
        safe_l_avg = max(league_avg, 1.0)
        a_mixed = a_season * (1 - w_last) + a_last * w_last
        b_mixed = b_season * (1 - w_last) + b_last * w_last

        if a_conceded > 0 and b_conceded > 0:
            exp_a = (a_mixed + b_conceded) / 2.0
            exp_b = (b_mixed + a_conceded) / 2.0
            conceded_note = None
        elif a_conceded > 0 or b_conceded > 0:
            exp_a = (a_mixed + b_conceded) / 2.0 if b_conceded > 0 else a_mixed
            exp_b = (b_mixed + a_conceded) / 2.0 if a_conceded > 0 else b_mixed
            conceded_note = "ℹ️ Допущенные угловые указаны только для одной стороны — расчёт для второй выполнен по собственной подаче."
        else:
            exp_a = a_mixed
            exp_b = b_mixed
            conceded_note = "ℹ️ Допущенные угловые не заданы (= 0) — модель использует только собственные угловые команд."

        base_lam = exp_a + exp_b
        lam = base_lam * (1 - 0.1 * (base_lam / safe_l_avg - 1)) * context_mult

        auto_var = (a_var if a_var is not None else a_mixed * 1.5) + (b_var if b_var is not None else b_mixed * 1.5)
        use_nb = auto_var > lam * NB_THRESHOLD
        dist_name = "NegBin" if use_nb else "Poisson"
        p_o, p_p, p_u = calculate_probabilities(lam, line, auto_var if use_nb else None)
        ev_o, ev_u = ev_with_push(p_o, p_u, odds_o), ev_with_push(p_u, p_o, odds_u)
        k_o, k_u = kelly_with_push(p_o, p_u, odds_o), kelly_with_push(p_u, p_o, odds_u)

        if ev_o > 0 and ev_o > ev_u:
            rec = f"OVER {line}"
            k_pct = min(MAX_STAKE_PCT, k_o * KELLY_FRACTION * 100)
        elif ev_u > 0 and ev_u > ev_o:
            rec = f"UNDER {line}"
            k_pct = min(MAX_STAKE_PCT, k_u * KELLY_FRACTION * 100)
        else:
            rec, k_pct = "SKIP", 0.0
        stake = bank * k_pct / 100 if bank > 0 else 0.0

        st.divider()
        if conceded_note:
            st.caption(conceded_note)

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Расчетный тотал (λ)", f"{lam:.2f}")
        m1.caption(f"Модель: {dist_name} (σ²={auto_var:.1f})")
        m2.metric(f"Вероятность OVER {line}", f"{p_o * 100:.1f}%", f"EV: {ev_o:+.3f}")
        m3.metric(f"Вероятность UNDER {line}", f"{p_u * 100:.1f}%", f"EV: {ev_u:+.3f}")
        m4.metric("РЕКОМЕНДАЦИЯ", rec, f"Ставка: {k_pct:.1f}% ({stake:.2f})")

        a_tots = st.session_state.get("a_totals", [])
        b_tots = st.session_state.get("b_totals", [])
        if a_tots and b_tots:
            a_over_cnt = sum(1 for x in a_tots if x > line)
            b_over_cnt = sum(1 for x in b_tots if x > line)
            a_under_cnt = sum(1 for x in a_tots if x < line)
            b_under_cnt = sum(1 for x in b_tots if x < line)
            total_games = len(a_tots) + len(b_tots)
            over_pct = (a_over_cnt + b_over_cnt) / total_games * 100
            under_pct = (a_under_cnt + b_under_cnt) / total_games * 100
            st.info(
                f"📊 **Тренд по последним матчам (линия {line}):** "
                f"**OVER** пробивался у хозяев в **{a_over_cnt}/{len(a_tots)}** игр, "
                f"у гостей в **{b_over_cnt}/{len(b_tots)}** игр (общий тренд OVER: **{over_pct:.0f}%**, "
                f"UNDER: **{under_pct:.0f}%**)."
            )

        if rec != "SKIP" and st.button("💾 Сохранить ставку в историю", type="primary"):
            df = load_history()
            new_row = pd.DataFrame([{
                "datetime": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "league_slug": st.session_state.get("league_slug", ""),
                "home_id": st.session_state.get("home_id", ""),
                "away_id": st.session_state.get("away_id", ""),
                "match": f"{team_a} vs {team_b}",
                "match_context": match_context,
                "line": line,
                "odds_over": odds_o,
                "odds_under": odds_u,
                "a_home_season": a_season,
                "b_away_season": b_season,
                "a_last": round(a_last, 2),
                "b_last": round(b_last, 2),
                "weight_last": w_last,
                "a_mixed": round(a_mixed, 2),
                "b_mixed": round(b_mixed, 2),
                "lam": round(lam, 2),
                "variance": round(auto_var, 2),
                "dist_model": dist_name,
                "p_over": round(p_o, 4),
                "p_push": round(p_p, 4),
                "p_under": round(p_u, 4),
                "ev_over": round(ev_o, 4),
                "ev_under": round(ev_u, 4),
                "recommendation": rec,
                "kelly_pct": round(k_pct, 2),
                "stake": round(stake, 2),
                "actual_corners": float("nan"),
                "result": "PENDING",
                "profit": 0.0
            }])
            df = pd.concat([df, new_row], ignore_index=True)
            save_history_df(df)
            st.success("Ставка сохранена в историю! Чтобы сохранить файл на компьютер, скачайте его во вкладке «История и статистика».")
    except ValueError:
        st.error("Проверьте формат ввода последних матчей — укажите числа через пробел (например: 6 5 7 4 5).")


with tab_hist:
    st.subheader("📜 История ставок и аналитика")

    with st.expander("📂 Загрузить старую таблицу / Скачать обновлённый CSV", expanded=True):
        col_up, col_dl = st.columns((2, 1))

        uploaded_hist = col_up.file_uploader(
            "Выберите ваш сохранённый файл истории (.csv)",
            type=("csv",),
            key="hist_csv_uploader"
        )
        if uploaded_hist is not None:
            if col_up.button("📥 Загрузить и объединить с текущей историей", use_container_width=True):
                try:
                    uploaded_hist.seek(0)
                    try:
                        old_df = pd.read_csv(uploaded_hist, encoding="utf-8-sig")
                    except UnicodeDecodeError:
                        uploaded_hist.seek(0)
                        old_df = pd.read_csv(uploaded_hist, encoding="cp1251")

                    old_df = normalize_history_df(old_df)
                    curr_df = load_history()

                    if curr_df.empty:
                        merged_df = old_df
                    else:
                        merged_df = pd.concat([old_df, curr_df], ignore_index=True)
                        merged_df = merged_df.drop_duplicates(
                            subset=("datetime", "match", "line", "recommendation", "odds_over"),
                            keep="last"
                        )

                    save_history_df(merged_df)
                    set_flash("success", f"История объединена! Всего записей: {len(merged_df)}.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Не удалось прочитать файл: {e}")

        df_for_dl = load_history()
        col_dl.write("")
        col_dl.write("")
        if not df_for_dl.empty:
            csv_bytes = df_for_dl.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            col_dl.download_button(
                label="💾 Скачать таблицу (.csv)",
                data=csv_bytes,
                file_name=f"corners_bets_history_{datetime.now().strftime('%Y-%m-%d')}.csv",
                mime="text/csv",
                type="primary",
                use_container_width=True
            )
        else:
            col_dl.button("💾 Таблица пуста", disabled=True, use_container_width=True)

    df_hist = load_history()

    if df_hist.empty:
        st.info("История пока пуста. Загрузите свой старый CSV-файл выше или сохраните новую ставку во вкладке «Новый расчет».")
    else:
        res_col = df_hist.get("result")
        pending_mask = (res_col == "PENDING") if res_col is not None else pd.Series(False, index=df_hist.index)

        if pending_mask.any():
            if st.button("🌐 Проверить результаты онлайн (ESPN)", type="primary"):
                updated_cnt = 0
                with st.spinner("Проверяем завершённые матчи и собираем угловые..."):
                    for idx, row in df_hist[pending_mask].iterrows():
                        corners = fetch_match_result_espn(
                            row.get("league_slug"),
                            row.get("home_id"),
                            row.get("away_id"),
                            row.get("datetime")
                        )
                        if corners is not None:
                            line_val = float(row.get("line")) if pd.notna(row.get("line")) else 0.0
                            rec_str = str(row.get("recommendation")) if pd.notna(row.get("recommendation")) else ""
                            st_val = float(row.get("stake")) if pd.notna(row.get("stake")) else 0.0
                            is_over = "OVER" in rec_str
                            odds_raw = row.get("odds_over") if is_over else row.get("odds_under")
                            odds = float(odds_raw) if pd.notna(odds_raw) else 1.0

                            if corners == line_val:
                                res, prof = "PUSH", 0.0
                            elif (is_over and corners > line_val) or (not is_over and corners < line_val):
                                res, prof = "WIN", round(st_val * (odds - 1.0), 2)
                            else:
                                res, prof = "LOSS", round(-st_val, 2)

                            df_hist.at[idx, "actual_corners"] = corners
                            df_hist.at[idx, "result"] = res
                            df_hist.at[idx, "profit"] = prof
                            updated_cnt += 1

                if updated_cnt > 0:
                    save_history_df(df_hist)
                    set_flash("success", f"Обновлено ставок: {updated_cnt}! Не забудьте скачать обновлённый CSV сверху.")
                    st.rerun()
                else:
                    st.info("Новых завершённых матчей с доступной статистикой угловых пока нет.")
            st.caption("ℹ️ Онлайн-проверка ищет завершённый матч в окне ±10 дней от даты сохранения ставки.")

        settled = df_hist[df_hist.get("result").isin(("WIN", "LOSS", "PUSH"))].copy()
        total_staked = pd.to_numeric(settled.get("stake"), errors="coerce").fillna(0).sum() if not settled.empty else 0.0
        total_profit = pd.to_numeric(settled.get("profit"), errors="coerce").fillna(0).sum() if not settled.empty else 0.0
        roi = (total_profit / total_staked * 100) if total_staked > 0 else 0.0
        wins = len(settled[settled.get("result") == "WIN"])
        losses = len(settled[settled.get("result") == "LOSS"])
        winrate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0.0

        hm1, hm2, hm3, hm4 = st.columns(4)
        hm1.metric("Всего ставок", len(df_hist), f"Рассчитано: {len(settled)}")
        hm2.metric("Чистая прибыль", f"{total_profit:+.2f}", f"Оборот: {total_staked:.2f}")
        hm3.metric("ROI", f"{roi:+.1f}%")
        hm4.metric("Проходимость", f"{winrate:.1f}%", f"{wins}W / {losses}L")

        if not settled.empty:
            with st.expander("🎯 Калибровка сценариев (ROI по типам матчей)"):
                if "match_context" not in settled.columns:
                    settled["match_context"] = "Без сценария"
                settled["match_context"] = (
                    settled["match_context"]
                    .astype(object)
                    .where(settled["match_context"].notna(), "Без сценария")
                    .astype(str)
                    .replace({"nan": "Без сценария", "<NA>": "Без сценария", "None": "Без сценария", "": "Без сценария"})
                )
                settled["stake_num"] = pd.to_numeric(settled.get("stake"), errors="coerce").fillna(0.0)
                settled["profit_num"] = pd.to_numeric(settled.get("profit"), errors="coerce").fillna(0.0)
                ctx_stats = (
                    settled.groupby("match_context", as_index=False)
                    .agg(
                        Ставок=("result", "count"),
                        Оборот=("stake_num", "sum"),
                        Профит=("profit_num", "sum")
                    )
                )
                ctx_stats["ROI (%)"] = ctx_stats.apply(
                    lambda r: round(r["Профит"] / r["Оборот"] * 100, 1) if r["Оборот"] > 0 else 0.0,
                    axis=1
                )
                ctx_stats["Оборот"] = ctx_stats["Оборот"].round(2)
                ctx_stats["Профит"] = ctx_stats["Профит"].round(2)
                st.dataframe(ctx_stats, use_container_width=True, hide_index=True)

        st.divider()
        st.caption(
            "💡 **Ручное редактирование:** впишите количество угловых в колонку «Угловые в матче» (при статусе `PENDING`) "
            "или выберите `WIN / LOSS / PUSH` вручную, затем нажмите «💾 Сохранить ручные правки». "
            "Удалённые строки удаляются из истории при сохранении; пустые новые строки игнорируются."
        )

        df_edit_view = df_hist.copy()
        df_edit_view["actual_corners"] = pd.to_numeric(df_edit_view.get("actual_corners"), errors="coerce")
        df_edit_view["profit"] = pd.to_numeric(df_edit_view.get("profit"), errors="coerce").fillna(0.0)

        edited_df = st.data_editor(
            df_edit_view,
            column_config={
                "league_slug": None,
                "home_id": None,
                "away_id": None,
                "actual_corners": st.column_config.NumberColumn("Угловые в матче"),
                "result": st.column_config.SelectboxColumn(
                    "Результат",
                    options=("PENDING", "WIN", "LOSS", "PUSH"),
                    required=True
                ),
                "profit": st.column_config.NumberColumn("Профит", disabled=True)
            },
            use_container_width=True,
            num_rows="dynamic"
        )

        if st.button("💾 Сохранить ручные правки"):
            edited_df = edited_df.reset_index(drop=True)
            valid_rows = []
            skipped_empty = 0

            for _, row in edited_df.iterrows():
                match_str = str(row.get("match", "")).strip() if pd.notna(row.get("match")) else ""
                rec_str = str(row.get("recommendation", "")).strip() if pd.notna(row.get("recommendation")) else ""
                line_raw = pd.to_numeric(row.get("line"), errors="coerce")

                if (not match_str or match_str.lower() in ("nan", "<na>", "none")
                        or not rec_str or rec_str.lower() in ("nan", "<na>", "none")
                        or pd.isna(line_raw) or line_raw <= 0):
                    skipped_empty += 1
                    continue

                row_dict = row.to_dict()
                res = str(row_dict.get("result", "")).strip() if pd.notna(row_dict.get("result")) else "PENDING"
                if not res or res.lower() in ("nan", "<na>", "none"):
                    res = "PENDING"
                row_dict["result"] = res

                st_raw = pd.to_numeric(row_dict.get("stake"), errors="coerce")
                st_val = 0.0 if pd.isna(st_raw) else float(st_raw)
                line_val = float(line_raw)
                is_over = "OVER" in rec_str
                odds_raw = row_dict.get("odds_over") if is_over else row_dict.get("odds_under")
                odds_val = pd.to_numeric(odds_raw, errors="coerce")
                odds = 1.0 if pd.isna(odds_val) else float(odds_val)
                corners_raw = row_dict.get("actual_corners")

                if res == "PENDING" and pd.notna(corners_raw) and str(corners_raw).strip() != "":
                    try:
                        c_val = float(corners_raw)
                        if c_val == line_val:
                            res = "PUSH"
                        elif (is_over and c_val > line_val) or (not is_over and c_val < line_val):
                            res = "WIN"
                        else:
                            res = "LOSS"
                        row_dict["result"] = res
                    except ValueError:
                        pass

                if res == "WIN":
                    row_dict["profit"] = round(st_val * (odds - 1.0), 2)
                elif res == "LOSS":
                    row_dict["profit"] = round(-st_val, 2)
                else:
                    row_dict["profit"] = 0.0

                valid_rows.append(row_dict)

            cleaned_df = pd.DataFrame(valid_rows, columns=FIELDNAMES) if valid_rows else pd.DataFrame(columns=FIELDNAMES)
            save_history_df(cleaned_df)
            msg = "Изменения сохранены! Не забудьте скачать актуальный CSV сверху перед закрытием вкладки."
            if skipped_empty > 0:
                msg += f" (Пропущено пустых строк: {skipped_empty})."
            set_flash("success", msg)
            st.rerun()
