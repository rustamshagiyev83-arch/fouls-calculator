import streamlit as st
import requests
import pandas as pd
import math
import os
import time
import difflib
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

st.set_page_config(page_title="Калькулятор фолов 2026/2027", layout="wide")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(BASE_DIR, "fouls_bets_history_v4.csv")
MAX_STAKE_PCT = 4.0
KELLY_FRACTION = 0.25

FIELDNAMES = [
    "datetime", "league_slug", "home_id", "away_id", "match", "referee",
    "line", "odds_over", "odds_under",
    "a_home_season", "b_away_season", "a_last", "b_last", "weight_last",
    "a_mixed", "b_mixed", "lam", "variance", "dist_model",
    "p_over", "p_push", "p_under",
    "ev_over", "ev_under", "recommendation", "kelly_pct",
    "stake", "actual_fouls", "result", "profit"
]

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
FBREF_LEAGUES_MAP = {
    "eng.1": "https://fbref.com",
    "eng.2": "https://fbref.com",
    "esp.1": "https://fbref.com",
    "ita.1": "https://fbref.com",
    "ger.1": "https://fbref.com",
    "fra.1": "https://fbref.com",
    "ned.1": "https://fbref.com",
    "por.1": "https://fbref.com",
    "bra.1": "https://fbref.com",
    "usa.1": "https://fbref.com",
    "uefa.champions": "https://fbref.com",
    "uefa.europa": "https://fbref.com",
}

CALENDAR_LEAGUES = {"usa.1", "bra.1", "arg.1", "jpn.1", "nor.1", "swe.1"}

LEAGUE_AVG_FOULS = {
    "eng.1": 23.5, "eng.2": 22.8, "eng.3": 23.2, "eng.4": 23.6,
    "esp.1": 24.8, "esp.2": 25.5,
    "ita.1": 24.6, "ita.2": 26.0,
    "ger.1": 22.6, "ger.2": 23.8, "ger.3": 24.4,
    "fra.1": 23.9, "fra.2": 24.5,
    "rus.1": 24.4,
    "ned.1": 21.8, "ned.2": 22.4,
    "por.1": 26.2,
    "tur.1": 26.0,
    "bel.1": 23.4,
    "sco.1": 23.2, "sco.2": 23.8,
    "aut.1": 24.8,
    "sui.1": 24.5,
    "gre.1": 26.4,
    "den.1": 22.5,
    "swe.1": 22.9,
    "nor.1": 22.2,
    "ksa.1": 22.8,
    "jpn.1": 21.5,
    "aus.1": 23.6,
    "uefa.champions": 22.4,
    "uefa.europa": 23.8,
    "uefa.europa.conf": 24.2,
    "usa.1": 23.6,
    "mex.1": 24.9,
    "bra.1": 26.8,
    "arg.1": 26.5
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
ESPN_BASE_URL = "".join(["https:", "//", "site.api.", "espn", ".com/apis/site/v2/sports/soccer"])

def poisson_pmf(k, lam):
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    log_prob = k * math.log(lam) - lam - math.lgamma(k + 1)
    return math.exp(log_prob)

def neg_binom_pmf(k, lam, var):
    p = lam / var
    r = min(10000.0, (lam ** 2) / (var - lam))
    log_coeff = math.lgamma(k + r) - math.lgamma(k + 1) - math.lgamma(r)
    log_prob = log_coeff + r * math.log(p) + k * math.log(1.0 - p)
    return math.exp(log_prob)

def get_pmf(k, lam, var):
    if var is not None and var > lam * 1.01:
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

@st.cache_data(ttl=86400)
def fetch_teams_espn(league_slug):
    url = f"{ESPN_BASE_URL}/{league_slug}/teams"
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    teams = {}
    sports = data.get("sports", [])
    if sports:
        leagues = sports[0].get("leagues", [])
        if leagues:
            for item in leagues[0].get("teams", []):
                t = item.get("team", {})
                if t.get("displayName") and t.get("id"):
                    teams[t["displayName"]] = str(t["id"])
    return dict(sorted(teams.items()))

@st.cache_data(ttl=3600)
def fetch_team_fouls_espn(league_slug, team_id, is_home_target):
    sched_url = f"{ESPN_BASE_URL}/{league_slug}/teams/{team_id}/schedule"
    resp = requests.get(sched_url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    events = resp.json().get("events", [])
    events = sorted(events, key=lambda x: x.get("date", ""))

    is_uefa = league_slug.startswith("uefa.")
    completed_ids = []
    for ev in events:
        comps = ev.get("competitions", [])
        if not comps or not comps[0].get("status", {}).get("type", {}).get("completed"):
            continue
        ev_league = ev.get("league", {}).get("slug", league_slug)
        if not is_uefa and ev_league != league_slug:
            continue
        if ev.get("id"):
            completed_ids.append(ev.get("id"))

    def get_game_stats(ev_id):
        try:
            sum_url = f"{ESPN_BASE_URL}/{league_slug}/summary"
            s_resp = requests.get(sum_url, params={"event": ev_id}, headers=HEADERS, timeout=12)
            if s_resp.status_code != 200:
                return None
            s_data = s_resp.json()
            team_fouls, opp_fouls, is_home = None, None, None
            for t_box in s_data.get("boxscore", {}).get("teams", []):
                t_info = t_box.get("team", {})
                tid = str(t_info.get("id"))
                home_away = t_box.get("homeAway", "")

                fouls_val = None
                for stat in t_box.get("statistics", []):
                    if stat.get("name") in ("foulsCommitted", "fouls"):
                        try:
                            fouls_val = float(stat.get("displayValue", 0))
                        except ValueError:
                            pass
                if fouls_val is not None:
                    if tid == str(team_id):
                        team_fouls = fouls_val
                        is_home = (home_away == "home")
                    else:
                        opp_fouls = fouls_val
            if team_fouls is not None:
                return (team_fouls, opp_fouls, is_home)
            return None
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(executor.map(get_game_stats, completed_ids))

    venue_committed, venue_drawn, all_committed, all_totals = [], [], [], []
    for item in results:
        if item is not None:
            team_fouls, opp_fouls, is_home = item
            all_committed.append(team_fouls)
            if opp_fouls is not None:
                all_totals.append(team_fouls + opp_fouls)
            if is_home == is_home_target:
                venue_committed.append(team_fouls)
                if opp_fouls is not None:
                    venue_drawn.append(opp_fouls)

    season_avg = (
        sum(venue_committed) / len(venue_committed)
        if venue_committed
        else (sum(all_committed) / len(all_committed) if all_committed else 12.0)
    )
    drawn_avg = sum(venue_drawn) / len(venue_drawn) if venue_drawn else 0.0
    return {
        "season_avg": round(season_avg, 2),
        "drawn_avg": round(drawn_avg, 2),
        "last_10": all_committed[-10:],
        "last_10_totals": all_totals[-10:],
        "found_games": len(all_committed),
        "venue_games": len(venue_committed)
    }

@st.cache_data(ttl=43200)
def fetch_league_table_fbref(league_slug):
    url = FBREF_LEAGUES_MAP.get(league_slug)
    if not url:
        return pd.DataFrame()
    try:
        time.sleep(2.0)
        resp = requests.get(url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return pd.DataFrame()
        clean_html = resp.text.replace("<!--", "").replace("-->", "")
        tables = pd.read_html(clean_html)
        for df in tables:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.droplevel(0)
            if {"Squad", "90s", "Fls", "Fld"}.issubset(df.columns):
                res = df[["Squad", "90s", "Fls", "Fld"]].copy()
                res = res[res["Squad"] != "Squad"]
                for col in ["90s", "Fls", "Fld"]:
                    res[col] = pd.to_numeric(res[col], errors="coerce")
                res = res.dropna(subset=["90s", "Fls", "Fld"])
                res = res[res["90s"] > 0]
                res["committed_avg"] = (res["Fls"] / res["90s"]).round(2)
                res["drawn_avg"] = (res["Fld"] / res["90s"]).round(2)
                return res
    except Exception:
        pass
    return pd.DataFrame()

def get_team_fbref_fallback(league_slug, team_name):
    df = fetch_league_table_fbref(league_slug)
    if df.empty:
        return None
    squads = df["Squad"].astype(str).tolist()
    matches = difflib.get_close_matches(team_name, squads, n=1, cutoff=0.45)
    if not matches:
        return None
    row = df[df["Squad"] == matches[0]].iloc[0]
    return {
        "matched_name": matches[0],
        "season_avg": float(row["committed_avg"]),
        "drawn_avg": float(row["drawn_avg"]),
        "games": int(round(row["90s"]))
    }

@st.cache_data(ttl=604800)
def fetch_season_league_avg(league_slug, fallback_avg):
    try:
        now = datetime.now()
        if league_slug in CALENDAR_LEAGUES:
            date_range = f"{now.year}0101-{now.strftime('%Y%m%d')}"
        else:
            start_year = now.year if now.month >= 7 else now.year - 1
            date_range = f"{start_year}0701-{now.strftime('%Y%m%d')}"

        sb_url = f"{ESPN_BASE_URL}/{league_slug}/scoreboard"
        resp = requests.get(sb_url, params={"dates": date_range, "limit": 500}, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            return fallback_avg, 0

        events = resp.json().get("events", [])
        completed_ids = [
            ev.get("id") for ev in events
            if ev.get("competitions", [{}])[0].get("status", {}).get("type", {}).get("completed")
        ]
        if len(completed_ids) < 10:
            return fallback_avg, 0

        def get_match_fouls(ev_id):
            try:
                s_resp = requests.get(
                    f"{ESPN_BASE_URL}/{league_slug}/summary",
                    params={"event": ev_id},
                    headers=HEADERS,
                    timeout=10
                )
                if s_resp.status_code != 200:
                    return None
                match_fouls, teams_cnt = 0.0, 0
                for t_box in s_resp.json().get("boxscore", {}).get("teams", []):
                    for stat in t_box.get("statistics", []):
                        if stat.get("name") in ("foulsCommitted", "fouls"):
                            try:
                                match_fouls += float(stat.get("displayValue", 0))
                                teams_cnt += 1
                            except ValueError:
                                pass
                return match_fouls if (teams_cnt == 2 and match_fouls > 0) else None
            except Exception:
                return None

        with ThreadPoolExecutor(max_workers=15) as executor:
            results = list(executor.map(get_match_fouls, completed_ids))

        totals = [x for x in results if x is not None]
        if len(totals) >= 10:
            return round(sum(totals) / len(totals), 2), len(totals)
        return fallback_avg, 0
    except Exception:
        return fallback_avg, 0

def fetch_match_result_espn(league_slug, home_id, away_id, saved_dt_str):
    if pd.isna(league_slug) or pd.isna(home_id) or pd.isna(away_id) or pd.isna(saved_dt_str):
        return None
    l_slug = str(league_slug).strip()
    h_id_clean = str(home_id).strip().split(".")[0]
    a_id_clean = str(away_id).strip().split(".")[0]

    if not l_slug or l_slug == "nan" or not h_id_clean or h_id_clean == "nan" or not a_id_clean or a_id_clean == "nan":
        return None

    try:
        saved_date = datetime.strptime(str(saved_dt_str)[:10], "%Y-%m-%d").date()

        sched_url = f"{ESPN_BASE_URL}/{l_slug}/teams/{h_id_clean}/schedule"
        resp = requests.get(sched_url, headers=HEADERS, timeout=15)
        if resp.status_code != 200:
            return None

        target_ev_id = None
        for ev in resp.json().get("events", []):
            comps = ev.get("competitions", [])
            if not comps or not comps[0].get("status", {}).get("type", {}).get("completed"):
                continue

            ev_date_str = ev.get("date", "")[:10]
            if ev_date_str:
                ev_date = datetime.strptime(ev_date_str, "%Y-%m-%d").date()
                if abs((ev_date - saved_date).days) > 3:
                    continue

            competitors = comps[0].get("competitors", [])
            h_match = any(str(c.get("team", {}).get("id")) == h_id_clean and c.get("homeAway") == "home" for c in competitors)
            a_match = any(str(c.get("team", {}).get("id")) == a_id_clean and c.get("homeAway") == "away" for c in competitors)
            if h_match and a_match:
                target_ev_id = ev.get("id")
                break

        if not target_ev_id:
            return None

        s_resp = requests.get(
            f"{ESPN_BASE_URL}/{l_slug}/summary",
            params={"event": target_ev_id},
            headers=HEADERS,
            timeout=12
        )
        if s_resp.status_code != 200:
            return None

        total_fouls, teams_found = 0.0, 0
        for t_box in s_resp.json().get("boxscore", {}).get("teams", []):
            for stat in t_box.get("statistics", []):
                if stat.get("name") in ("foulsCommitted", "fouls"):
                    try:
                        total_fouls += float(stat.get("displayValue", 0))
                        teams_found += 1
                    except ValueError:
                        pass

        return round(total_fouls, 1) if teams_found == 2 else None
    except Exception:
        return None

def normalize_history_df(df):
    for col in FIELDNAMES:
        if col not in df.columns:
            if col == "profit":
                df[col] = 0.0
            elif col == "result":
                df[col] = "PENDING"
            elif col == "actual_fouls":
                df[col] = None
            else:
                df[col] = ""
    return df[FIELDNAMES].copy()

def load_history():
    if "history_df" in st.session_state:
        return st.session_state["history_df"]

    if os.path.isfile(HISTORY_FILE):
        try:
            df = pd.read_csv(HISTORY_FILE, encoding="utf-8-sig")
            df = normalize_history_df(df)
            st.session_state["history_df"] = df
            return df
        except Exception:
            pass

    empty_df = pd.DataFrame(columns=FIELDNAMES)
    st.session_state["history_df"] = empty_df
    return empty_df

def save_history_df(df):
    df = normalize_history_df(df)
    st.session_state["history_df"] = df
    try:
        df.to_csv(HISTORY_FILE, index=False, encoding="utf-8-sig")
    except Exception:
        pass

st.title("⚽ Калькулятор тотала фолов (Сезон 2026/2027)")

with st.sidebar:
    st.header("📁 Своя база (CSV)")
    st.caption("Для редких лиг загрузите CSV со столбцами: team, home_fouls, away_fouls, home_drawn, away_drawn, last_5")
    uploaded_csv = st.file_uploader("Загрузить таблицу фолов", type=["csv"])
    sample_csv = (
        "team,home_fouls,away_fouls,home_drawn,away_drawn,last_5\n"
        "Team A,13.5,14.2,11.8,12.0,14 12 15 13 14\n"
        "Team B,11.0,12.4,13.1,12.5,11 13 12 10 14"
    )
    st.download_button("📄 Скачать шаблон CSV", sample_csv.encode("utf-8"), "fouls_template.csv", "text/csv")


tab_calc, tab_hist = st.tabs(["📊 Новый расчет", "📜 История и статистика"])

with tab_calc:
    defaults = {
        "team_a": "Home Team", "team_b": "Away Team", "referee": "",
        "league_slug": "", "home_id": "", "away_id": "",
        "a_season": 12.0, "b_season": 12.0,
        "a_last_str": "12.0", "b_last_str": "12.0",
        "a_drawn": 0.0, "b_drawn": 0.0,
        "a_totals": [], "b_totals": [],
        "league_avg": 24.0, "ref_avg": 24.0
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    st.subheader("1. Источник статистики (Сезон 2026/2027)")
    source_mode = st.radio(
        "Выберите способ ввода:",
        [
            "🌐 Автозагрузка онлайн (ESPN + резерв FBref)",
            "📁 Из загруженного CSV-файла",
            "✍️ Ручной ввод данных"
        ],
        horizontal=True
    )

    if source_mode == "🌐 Автозагрузка онлайн (ESPN + резерв FBref)":
        try:
            selected_league_name = st.selectbox("Выберите лигу", list(LEAGUES_MAP.keys()))
            league_slug = LEAGUES_MAP[selected_league_name]
            teams = fetch_teams_espn(league_slug)
            if not teams:
                st.warning("Список команд для этой лиги временно недоступен.")
            else:
                col_t1, col_t2, col_btn = st.columns([2, 2, 1])
                sel_home = col_t1.selectbox("Хозяева (Команда A)", list(teams.keys()), index=0)
                sel_away = col_t2.selectbox("Гости (Команда B)", list(teams.keys()), index=min(1, len(teams) - 1))
                col_btn.write("")
                col_btn.write("")
                if col_btn.button("📥 Загрузить данные", use_container_width=True):
                    if sel_home == sel_away:
                        st.warning("Выберите разные команды.")
                    else:
                        with st.spinner("Собираем статистику команд и все матчи сезона по лиге..."):
                            prof_a = fetch_team_fouls_espn(league_slug, teams[sel_home], True)
                            prof_b = fetch_team_fouls_espn(league_slug, teams[sel_away], False)
                            fallback_val = LEAGUE_AVG_FOULS.get(league_slug, 24.0)
                            live_l_avg, total_l_games = fetch_season_league_avg(league_slug, fallback_val)

                            st.session_state["league_slug"] = league_slug
                            st.session_state["home_id"] = teams[sel_home]
                            st.session_state["away_id"] = teams[sel_away]
                            st.session_state["team_a"] = sel_home
                            st.session_state["team_b"] = sel_away
                            st.session_state["league_avg"] = live_l_avg
                            st.session_state["ref_avg"] = live_l_avg

                            if prof_a["found_games"] > 0 and prof_b["found_games"] > 0:
                                st.session_state["a_season"] = prof_a["season_avg"]
                                st.session_state["b_season"] = prof_b["season_avg"]
                                st.session_state["a_drawn"] = prof_a["drawn_avg"]
                                st.session_state["b_drawn"] = prof_b["drawn_avg"]
                                st.session_state["a_totals"] = prof_a.get("last_10_totals", [])
                                st.session_state["b_totals"] = prof_b.get("last_10_totals", [])
                                st.session_state["a_last_str"] = (
                                    " ".join(str(int(x)) for x in prof_a["last_10"])
                                    if prof_a["last_10"]
                                    else str(prof_a["season_avg"])
                                )
                                st.session_state["b_last_str"] = (
                                    " ".join(str(int(x)) for x in prof_b["last_10"])
                                    if prof_b["last_10"]
                                    else str(prof_b["season_avg"])
                                )
                                league_info = f"по {total_l_games} играм лиги" if total_l_games > 0 else "база"
                                st.success(
                                    f"Готово (ESPN)! {sel_home} ({prof_a['found_games']} игр, дома: {prof_a['venue_games']}), "
                                    f"{sel_away} ({prof_b['found_games']} игр, в гостях: {prof_b['venue_games']}) | "
                                    f"Среднее лиги: {live_l_avg} ({league_info})"
                                )
                            else:
                                st.session_state["a_totals"] = []
                                st.session_state["b_totals"] = []
                                fb_a = get_team_fbref_fallback(league_slug, sel_home)
                                fb_b = get_team_fbref_fallback(league_slug, sel_away)
                                if fb_a and fb_b:
                                    st.session_state["a_season"] = fb_a["season_avg"]
                                    st.session_state["b_season"] = fb_b["season_avg"]
                                    st.session_state["a_drawn"] = fb_a["drawn_avg"]
                                    st.session_state["b_drawn"] = fb_b["drawn_avg"]
                                    st.session_state["a_last_str"] = str(fb_a["season_avg"])
                                    st.session_state["b_last_str"] = str(fb_b["season_avg"])
                                    st.info(
                                        f"Данные загружены из резервного источника FBref (общие средние за сезон): "
                                        f"{fb_a['matched_name']} ({fb_a['games']} игр) и {fb_b['matched_name']} ({fb_b['games']} игр)."
                                    )
                                else:
                                    st.session_state["a_season"] = prof_a["season_avg"]
                                    st.session_state["b_season"] = prof_b["season_avg"]
                                    st.session_state["a_drawn"] = 0.0
                                    st.session_state["b_drawn"] = 0.0
                                    st.session_state["a_last_str"] = str(prof_a["season_avg"])
                                    st.session_state["b_last_str"] = str(prof_b["season_avg"])
                                    st.warning("Ни ESPN, ни FBref не отдают детальную статистику фолов по этой лиге — подставлены базовые значения.")
        except Exception as e:
            st.error(f"Ошибка загрузки: {e}")

    elif source_mode == "📁 Из загруженного CSV-файла":
        if uploaded_csv is not None:
            try:
                custom_df = pd.read_csv(uploaded_csv)
                required_cols = {"team", "home_fouls", "away_fouls"}
                if not required_cols.issubset(custom_df.columns):
                    st.error(f"В CSV отсутствуют обязательные колонки: {', '.join(required_cols - set(custom_df.columns))}")
                else:
                    c_teams = custom_df["team"].astype(str).tolist()
                    col_c1, col_c2, col_cbtn = st.columns([2, 2, 1])
                    c_home = col_c1.selectbox("Хозяева из CSV", c_teams, index=0)
                    c_away = col_c2.selectbox("Гости из CSV", c_teams, index=min(1, len(c_teams) - 1))
                    col_cbtn.write("")
                    col_cbtn.write("")
                    if col_cbtn.button("📥 Подставить из CSV", use_container_width=True):
                        row_a = custom_df[custom_df["team"] == c_home].iloc[0]
                        row_b = custom_df[custom_df["team"] == c_away].iloc[0]
                        l_avg_csv = round(float(row_a["home_fouls"]) + float(row_b["away_fouls"]), 1)
                        st.session_state["league_slug"] = ""
                        st.session_state["home_id"] = ""
                        st.session_state["away_id"] = ""
                        st.session_state["a_totals"] = []
                        st.session_state["b_totals"] = []
                        st.session_state["team_a"] = c_home
                        st.session_state["team_b"] = c_away
                        st.session_state["a_season"] = float(row_a["home_fouls"])
                        st.session_state["b_season"] = float(row_b["away_fouls"])
                        st.session_state["a_drawn"] = float(row_a.get("home_drawn", 0.0))
                        st.session_state["b_drawn"] = float(row_b.get("away_drawn", 0.0))
                        st.session_state["a_last_str"] = str(row_a.get("last_5", row_a["home_fouls"]))
                        st.session_state["b_last_str"] = str(row_b.get("last_5", row_b["away_fouls"]))
                        st.session_state["league_avg"] = l_avg_csv
                        st.session_state["ref_avg"] = l_avg_csv
                        st.success("Данные из вашей таблицы подставлены!")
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
        a_season = st.number_input(f"{team_a}: фолы ДОМА за сезон", min_value=0.0, step=0.1, key="a_season")
        a_last_raw = st.text_input(f"{team_a}: последние матчи (через пробел)", key="a_last_str")
        a_drawn = st.number_input(f"Фолят НА {team_a} дома", min_value=0.0, step=0.1, key="a_drawn")
    with c2:
        team_b = st.text_input("Команда B (Гости)", key="team_b")
        b_season = st.number_input(f"{team_b}: фолы В ГОСТЯХ за сезон", min_value=0.0, step=0.1, key="b_season")
        b_last_raw = st.text_input(f"{team_b}: последние матчи (через пробел)", key="b_last_str")
        b_drawn = st.number_input(f"Фолят НА {team_b} в гостях", min_value=0.0, step=0.1, key="b_drawn")
    with c3:
        w_last = st.slider("Вес последних матчей", 0.0, 1.0, 0.4, 0.05)
        league_avg = st.number_input("Среднее фолов по лиге", min_value=1.0, step=0.5, key="league_avg")
        referee = st.text_input("Судья (необязательно)", key="referee")
        ref_avg = st.number_input("Средние фолы при судье", min_value=1.0, step=0.5, key="ref_avg")

    st.subheader("3. Линия букмекера и банк")
    b1, b2, b3, b4 = st.columns(4)
    line = b1.number_input("Линия тотала", min_value=0.5, value=24.5, step=0.5)
    odds_o = b2.number_input("Коэф. БОЛЬШЕ", min_value=1.01, value=1.90, step=0.01)
    odds_u = b3.number_input("Коэф. МЕНЬШЕ", min_value=1.01, value=1.90, step=0.01)
    bank = b4.number_input("Ваш банк", min_value=0.0, value=10000.0, step=500.0)

    def parse_series(raw_str):
        nums = [float(x) for x in raw_str.strip().replace(",", ".").split()]
        if not nums:
            raise ValueError("Пустая строка")
        mean_val = sum(nums) / len(nums)
        var_val = sum((x - mean_val) ** 2 for x in nums) / (len(nums) - 1) if len(nums) > 1 else None
        return mean_val, var_val

    try:
        a_last, a_var = parse_series(a_last_raw)
        b_last, b_var = parse_series(b_last_raw)
        safe_l_avg = max(league_avg, 1.0)
        ref_factor = (ref_avg / safe_l_avg) if referee.strip() else 1.0
        a_mixed = a_season * (1 - w_last) + a_last * w_last
        b_mixed = b_season * (1 - w_last) + b_last * w_last
        exp_a = (a_mixed + b_drawn) / 2 if b_drawn > 0 else a_mixed
        exp_b = (b_mixed + a_drawn) / 2 if a_drawn > 0 else b_mixed
        base_lam = exp_a + exp_b
        lam = base_lam * (1 - 0.1 * (base_lam / safe_l_avg - 1)) * ref_factor
        auto_var = (a_var if a_var is not None else a_mixed * 1.15) + (b_var if b_var is not None else b_mixed * 1.15)
        use_nb = auto_var > lam * 1.01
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
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Расчетный тотал (λ)", f"{lam:.2f}", f"Модель: {dist_name} (σ²={auto_var:.1f})")
        m2.metric(f"Вероятность OVER {line}", f"{p_o*100:.1f}%", f"EV: {ev_o:+.3f}")
        m3.metric(f"Вероятность UNDER {line}", f"{p_u*100:.1f}%", f"EV: {ev_u:+.3f}")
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
                "referee": referee,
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
                "actual_fouls": None,
                "result": "PENDING",
                "profit": 0.0
            }])
            df = pd.concat([df, new_row], ignore_index=True)
            save_history_df(df)
            st.success("Ставка сохранена в историю! Чтобы сохранить файл на компьютер, скачайте его во вкладке «История и статистика».")
    except ValueError:
        st.error("Проверьте формат ввода последних матчей — укажите числа через пробел.")
with tab_hist:
    st.subheader("📜 История ставок и аналитика")

    with st.expander("📂 Загрузить старую таблицу / Скачать обновлённый CSV", expanded=True):
        col_up, col_dl = st.columns([2, 1])

        uploaded_hist = col_up.file_uploader(
            "Выберите ваш сохранённый файл истории (.csv)",
            type=["csv"],
            key="hist_csv_uploader"
        )
        if uploaded_hist is not None:
            if col_up.button("📥 Загрузить и объединить с текущей историей", use_container_width=True):
                try:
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
                            subset=["datetime", "match", "line", "recommendation"],
                            keep="last"
                        )

                    save_history_df(merged_df)
                    st.success(f"Загружено записей: {len(merged_df)}!")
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
                file_name=f"fouls_bets_history_{datetime.now().strftime('%Y-%m-%d')}.csv",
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
        pending_mask = df_hist["result"] == "PENDING"
        if pending_mask.any():
            if st.button("🌐 Проверить результаты онлайн (ESPN)", type="primary"):
                updated_cnt = 0
                with st.spinner("Проверяем завершённые матчи и собираем фолы..."):
                    for idx, row in df_hist[pending_mask].iterrows():
                        fouls = fetch_match_result_espn(
                            row.get("league_slug"),
                            row.get("home_id"),
                            row.get("away_id"),
                            row.get("datetime")
                        )
                        if fouls is not None:
                            line_val = float(row["line"]) if pd.notna(row["line"]) else 0.0
                            rec_str = str(row["recommendation"]) if pd.notna(row["recommendation"]) else ""
                            st_val = float(row["stake"]) if pd.notna(row["stake"]) else 0.0
                            is_over = "OVER" in rec_str
                            odds_raw = row["odds_over"] if is_over else row["odds_under"]
                            odds = float(odds_raw) if pd.notna(odds_raw) else 1.0

                            if fouls == line_val:
                                res, prof = "PUSH", 0.0
                            elif (is_over and fouls > line_val) or (not is_over and fouls < line_val):
                                res, prof = "WIN", round(st_val * (odds - 1.0), 2)
                            else:
                                res, prof = "LOSS", round(-st_val, 2)

                            df_hist.at[idx, "actual_fouls"] = fouls
                            df_hist.at[idx, "result"] = res
                            df_hist.at[idx, "profit"] = prof
                            updated_cnt += 1

                if updated_cnt > 0:
                    save_history_df(df_hist)
                    st.success(f"Обновлено ставок: {updated_cnt}! Не забудьте скачать обновлённый CSV сверху.")
                    st.rerun()
                else:
                    st.info("Новых завершённых матчей с доступной статистикой фолов пока нет.")

        settled = df_hist[df_hist["result"].isin(["WIN", "LOSS", "PUSH"])]
        total_staked = pd.to_numeric(settled["stake"], errors="coerce").fillna(0).sum() if not settled.empty else 0.0
        total_profit = pd.to_numeric(settled["profit"], errors="coerce").fillna(0).sum() if not settled.empty else 0.0
        roi = (total_profit / total_staked * 100) if total_staked > 0 else 0.0
        wins = len(settled[settled["result"] == "WIN"])
        losses = len(settled[settled["result"] == "LOSS"])
        winrate = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0.0

        hm1, hm2, hm3, hm4 = st.columns(4)
        hm1.metric("Всего ставок", len(df_hist), f"Рассчитано: {len(settled)}")
        hm2.metric("Чистая прибыль", f"{total_profit:+.2f}", f"Оборот: {total_staked:.2f}")
        hm3.metric("ROI", f"{roi:+.1f}%")
        hm4.metric("Проходимость", f"{winrate:.1f}%", f"{wins}W / {losses}L")

        st.divider()
        st.caption(
            "💡 **Ручное редактирование:** впишите количество фолов в колонку «Фолы в матче» (при статусе `PENDING`) "
            "или выберите `WIN / LOSS / PUSH` вручную, затем нажмите «💾 Сохранить ручные правки»."
        )

        df_edit_view = df_hist.copy()
        df_edit_view["actual_fouls"] = pd.to_numeric(df_edit_view["actual_fouls"], errors="coerce")
        df_edit_view["profit"] = pd.to_numeric(df_edit_view["profit"], errors="coerce").fillna(0.0)

        edited_df = st.data_editor(
            df_edit_view,
            column_config={
                "league_slug": None,
                "home_id": None,
                "away_id": None,
                "actual_fouls": st.column_config.NumberColumn("Фолы в матче"),
                "result": st.column_config.SelectboxColumn(
                    "Результат",
                    options=["PENDING", "WIN", "LOSS", "PUSH"],
                    required=True
                ),
                "profit": st.column_config.NumberColumn("Профит", disabled=True)
            },
            use_container_width=True,
            num_rows="dynamic"
        )

        if st.button("💾 Сохранить ручные правки"):
            edited_df = edited_df.reset_index(drop=True)
            for idx, row in edited_df.iterrows():
                res = str(row["result"]) if pd.notna(row["result"]) and str(row["result"]).strip() != "" else "PENDING"
                edited_df.at[idx, "result"] = res

                st_val = float(row["stake"]) if pd.notna(row.get("stake")) else 0.0
                line_val = float(row["line"]) if pd.notna(row.get("line")) else 0.0
                rec_str = str(row["recommendation"]) if pd.notna(row.get("recommendation")) else ""
                is_over = "OVER" in rec_str
                odds_raw = row.get("odds_over") if is_over else row.get("odds_under")
                odds = float(odds_raw) if pd.notna(odds_raw) else 1.0
                fouls_raw = row.get("actual_fouls")

                if res == "PENDING" and pd.notna(fouls_raw) and str(fouls_raw).strip() != "":
                    try:
                        f_val = float(fouls_raw)
                        if f_val == line_val:
                            res = "PUSH"
                        elif (is_over and f_val > line_val) or (not is_over and f_val < line_val):
                            res = "WIN"
                        else:
                            res = "LOSS"
                        edited_df.at[idx, "result"] = res
                    except ValueError:
                        pass

                if res == "WIN":
                    edited_df.at[idx, "profit"] = round(st_val * (odds - 1.0), 2)
                elif res == "LOSS":
                    edited_df.at[idx, "profit"] = round(-st_val, 2)
                else:
                    edited_df.at[idx, "profit"] = 0.0

            save_history_df(edited_df)
            st.success("Изменения сохранены! Не забудьте скачать актуальный CSV сверху перед закрытием вкладки.")
            st.rerun()
