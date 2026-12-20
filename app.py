import streamlit as st
import requests
import pandas as pd
import math
import os
from datetime import datetime

st.set_page_config(page_title="Калькулятор фолов", layout="wide")

HISTORY_FILE = "fouls_bets_history_v3.csv"
FIELDNAMES = [
    "datetime", "match", "referee", "line", "odds_over", "odds_under",
    "a_home_season", "b_away_season", "a_last", "b_last", "weight_last",
    "a_mixed", "b_mixed", "lam", "variance", "dist_model",
    "p_over", "p_push", "p_under",
    "ev_over", "ev_under", "recommendation", "kelly_pct",
    "stake", "result", "profit"
]

def poisson_pmf(k, lam):
    return math.exp(-lam) * (lam ** k) / math.factorial(k)

def neg_binom_pmf(k, lam, var):
    p = lam / var
    r = (lam ** 2) / (var - lam)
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

def api_get(endpoint, params, api_key, is_rapidapi=False):
    if is_rapidapi:
        url = "https://" + "https://rapidapi.com" + endpoint
        headers = {
            "X-RapidAPI-Key": api_key,
            "X-RapidAPI-Host": "https://rapidapi.com"
        }
    else:
        url = "https://" + "v3.football.api-sports.io/" + endpoint
        headers = {"x-apisports-key": api_key}
    resp = requests.get(url, headers=headers, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json().get("response", [])
@st.cache_data(ttl=86400)
def fetch_leagues(api_key, is_rapidapi):
    data = api_get("leagues", {}, api_key, is_rapidapi)
    leagues = {}
    for item in data:
        l_id = item["league"]["id"]
        name = f"{item['country']['name']} — {item['league']['name']}"
        seasons = sorted([s["year"] for s in item["seasons"]], reverse=True)
        if seasons:
            leagues[name] = (l_id, seasons)
    return dict(sorted(leagues.items()))

@st.cache_data(ttl=86400)
def fetch_teams(league_id, season, api_key, is_rapidapi):
    data = api_get("teams", {"league": league_id, "season": season}, api_key, is_rapidapi)
    return {item["team"]["name"]: item["team"]["id"] for item in data}

@st.cache_data(ttl=3600)
def fetch_team_fouls_profile(team_id, league_id, season, api_key, is_rapidapi, is_home_target):
    fixtures = api_get("fixtures", {"team": team_id, "league": league_id, "season": season, "status": "FT"}, api_key, is_rapidapi)
    fixtures.sort(key=lambda x: x["fixture"]["timestamp"])
    venue_committed, venue_drawn, all_committed = [], [], []
    for fix in fixtures[-15:]:
        f_id = fix["fixture"]["id"]
        is_home = (fix["teams"]["home"]["id"] == team_id)
        stats = api_get("fixtures/statistics", {"fixture": f_id}, api_key, is_rapidapi)
        if len(stats) < 2:
            continue
        team_fouls, opp_fouls = None, None
        for team_stat in stats:
            t_id = team_stat["team"]["id"]
            fouls_val = next((s["value"] for s in team_stat["statistics"] if s["type"] == "Fouls"), None)
            if fouls_val is not None:
                if t_id == team_id:
                    team_fouls = float(fouls_val)
                else:
                    opp_fouls = float(fouls_val)
        if team_fouls is not None:
            all_committed.append(team_fouls)
            if is_home == is_home_target:
                venue_committed.append(team_fouls)
                if opp_fouls is not None:
                    venue_drawn.append(opp_fouls)
    season_avg = sum(venue_committed) / len(venue_committed) if venue_committed else (sum(all_committed) / len(all_committed) if all_committed else 12.0)
    drawn_avg = sum(venue_drawn) / len(venue_drawn) if venue_drawn else 0.0
    return {"season_avg": round(season_avg, 2), "drawn_avg": round(drawn_avg, 2), "last_5": all_committed[-5:]}

def load_history():
    if os.path.isfile(HISTORY_FILE):
        return pd.read_csv(HISTORY_FILE)
    return pd.DataFrame(columns=FIELDNAMES)

def save_history_df(df):
    df.to_csv(HISTORY_FILE, index=False, encoding="utf-8")
st.title("⚽ Калькулятор тотала фолов (Poisson / NegBin)")

with st.sidebar:
    st.header("🔑 Настройки API-Football")
    api_key = st.text_input("API Ключ", value=st.secrets.get("API_FOOTBALL_KEY", ""), type="password")
    is_rapidapi = st.checkbox("Ключ получен через RapidAPI", value=False)
    st.info("Без ключа — ручной режим. С ключом — автозагрузка лиг, команд и фолов.")

tab_calc, tab_hist = st.tabs(["📊 Новый расчет", "📜 История и статистика"])

with tab_calc:
    defaults = {
        "team_a": "Home Team", "team_b": "Away Team", "referee": "",
        "a_season": 12.0, "b_season": 12.0,
        "a_last_str": "12.0", "b_last_str": "12.0",
        "a_drawn": 0.0, "b_drawn": 0.0, "league_avg": 24.0
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    if api_key:
        st.subheader("1. Выбор матча из базы (Автосбор)")
        try:
            leagues = fetch_leagues(api_key, is_rapidapi)
            col_l, col_s = st.columns([3, 1])
            selected_league = col_l.selectbox("Выберите лигу", list(leagues.keys()))
            l_id, seasons_list = leagues[selected_league]
            season = col_s.selectbox("Сезон", seasons_list, index=0)
            teams = fetch_teams(l_id, season, api_key, is_rapidapi)
            if not teams:
                st.warning("На бесплатном тарифе этот сезон недоступен. Выберите более ранний сезон (например, 2024 или 2023) в списке справа.")
            else:
                col_t1, col_t2, col_btn = st.columns([2, 2, 1])
                sel_home = col_t1.selectbox("Хозяева (Команда A)", list(teams.keys()), index=0)
                sel_away = col_t2.selectbox("Гости (Команда B)", list(teams.keys()), index=min(1, len(teams)-1))
                col_btn.write("")
                col_btn.write("")
                if col_btn.button("📥 Загрузить данные", use_container_width=True):
                    if sel_home == sel_away:
                        st.warning("Выберите разные команды.")
                    else:
                        with st.spinner("Загружаем статистику фолов..."):
                            prof_a = fetch_team_fouls_profile(teams[sel_home], l_id, season, api_key, is_rapidapi, True)
                            prof_b = fetch_team_fouls_profile(teams[sel_away], l_id, season, api_key, is_rapidapi, False)
                            st.session_state["team_a"] = sel_home
                            st.session_state["team_b"] = sel_away
                            st.session_state["a_season"] = prof_a["season_avg"]
                            st.session_state["b_season"] = prof_b["season_avg"]
                            st.session_state["a_drawn"] = prof_a["drawn_avg"]
                            st.session_state["b_drawn"] = prof_b["drawn_avg"]
                            st.session_state["a_last_str"] = " ".join(str(int(x)) for x in prof_a["last_5"]) if prof_a["last_5"] else str(prof_a["season_avg"])
                            st.session_state["b_last_str"] = " ".join(str(int(x)) for x in prof_b["last_5"]) if prof_b["last_5"] else str(prof_b["season_avg"])
                            st.session_state["league_avg"] = round(prof_a["season_avg"] + prof_b["season_avg"], 1)
                            st.success("Данные загружены!")
        except Exception as e:
            st.error(f"Ошибка API: {e}")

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
        ref_avg = st.number_input("Средние фолы при судье", min_value=1.0, step=0.5, value=league_avg)
    st.subheader("3. Линия букмекера и банк")
    b1, b2, b3, b4 = st.columns(4)
    line = b1.number_input("Линия тотала", min_value=0.5, value=24.5, step=0.5)
    odds_o = b2.number_input("Коэф. БОЛЬШЕ", min_value=1.01, value=1.90, step=0.01)
    odds_u = b3.number_input("Коэф. МЕНЬШЕ", min_value=1.01, value=1.90, step=0.01)
    bank = b4.number_input("Ваш банк", min_value=0.0, value=1000.0, step=100.0)

    def parse_series(raw_str):
        nums = [float(x) for x in raw_str.strip().replace(",", ".").split()]
        mean_val = sum(nums) / len(nums)
        var_val = sum((x - mean_val) ** 2 for x in nums) / (len(nums) - 1) if len(nums) > 1 else None
        return mean_val, var_val

    try:
        a_last, a_var = parse_series(a_last_raw)
        b_last, b_var = parse_series(b_last_raw)
        ref_factor = (ref_avg / league_avg) if referee.strip() else 1.0
        a_mixed = a_season * (1 - w_last) + a_last * w_last
        b_mixed = b_season * (1 - w_last) + b_last * w_last
        exp_a = (a_mixed + b_drawn) / 2 if b_drawn > 0 else a_mixed
        exp_b = (b_mixed + a_drawn) / 2 if a_drawn > 0 else b_mixed
        base_lam = exp_a + exp_b
        lam = base_lam * (1 + 0.1 * (base_lam / league_avg - 1)) * ref_factor
        auto_var = (a_var if a_var is not None else a_mixed) + (b_var if b_var is not None else b_mixed)
        use_nb = auto_var > lam * 1.01
        dist_name = "NegBin" if use_nb else "Poisson"
        p_o, p_p, p_u = calculate_probabilities(lam, line, auto_var if use_nb else None)
        ev_o, ev_u = ev_with_push(p_o, p_u, odds_o), ev_with_push(p_u, p_o, odds_u)
        k_o, k_u = kelly_with_push(p_o, p_u, odds_o), kelly_with_push(p_u, p_o, odds_u)

        if ev_o > 0 and ev_o > ev_u:
            rec, k_pct = f"OVER {line}", k_o * 25
        elif ev_u > 0 and ev_u > ev_o:
            rec, k_pct = f"UNDER {line}", k_u * 25
        else:
            rec, k_pct = "SKIP", 0.0
        stake = bank * k_pct / 100 if bank > 0 else 0.0

        st.divider()
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Расчетный тотал (λ)", f"{lam:.2f}", f"Модель: {dist_name} (σ²={auto_var:.1f})")
        m2.metric(f"Вероятность OVER {line}", f"{p_o*100:.1f}%", f"EV: {ev_o:+.3f}")
        m3.metric(f"Вероятность UNDER {line}", f"{p_u*100:.1f}%", f"EV: {ev_u:+.3f}")
        m4.metric("РЕКОМЕНДАЦИЯ", rec, f"Ставка: {k_pct:.1f}% ({stake:.2f})")

        if rec != "SKIP" and st.button("💾 Сохранить ставку в историю", type="primary"):
            df = load_history()
            new_row = pd.DataFrame([{
                "datetime": datetime.now().strftime("%Y-%m-%d %H:%M"), "match": f"{team_a} vs {team_b}",
                "referee": referee, "line": line, "odds_over": odds_o, "odds_under": odds_u,
                "a_home_season": a_season, "b_away_season": b_season, "a_last": round(a_last, 2), "b_last": round(b_last, 2),
                "weight_last": w_last, "a_mixed": round(a_mixed, 2), "b_mixed": round(b_mixed, 2),
                "lam": round(lam, 2), "variance": round(auto_var, 2), "dist_model": dist_name,
                "p_over": round(p_o, 4), "p_push": round(p_p, 4), "p_under": round(p_u, 4),
                "ev_over": round(ev_o, 4), "ev_under": round(ev_u, 4), "recommendation": rec,
                "kelly_pct": round(k_pct, 2), "stake": round(stake, 2), "result": "pending", "profit": 0.0
            }])
            save_history_df(pd.concat([df, new_row], ignore_index=True))
            st.success("Ставка сохранена!")
    except ValueError:
        st.error("Проверьте формат ввода последних матчей.")

with tab_hist:
    df = load_history()
    if df.empty:
        st.info("История ставок пока пуста.")
    else:
        settled = df[df["result"].isin(["win", "lose", "push"])]
        if not settled.empty:
            wins = (settled["result"] == "win").sum()
            losses = (settled["result"] == "lose").sum()
            staked = settled["stake"].sum()
            profit = settled["profit"].sum()
            wr = (wins / (wins + losses) * 100) if (wins + losses) > 0 else 0.0
            roi = (profit / staked * 100) if staked > 0 else 0.0
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Рассчитано ставок", f"{len(settled)} из {len(df)}")
            s2.metric("Винрейт", f"{wr:.1f}%", f"{wins}W / {losses}L")
            s3.metric("Чистый профит", f"{profit:+.2f}")
            s4.metric("ROI", f"{roi:+.2f}%")

        st.subheader("Управление ставками")
        pending_df = df[df["result"] == "pending"]
        if not pending_df.empty:
            col_sel, col_res, col_upd = st.columns([3, 1, 1])
            idx_to_upd = col_sel.selectbox(
                "Выберите матч", pending_df.index,
                format_func=lambda i: f"[{i}] {df.loc[i, 'match']} | {df.loc[i, 'recommendation']}"
            )
            new_res = col_res.selectbox("Исход", ["win", "lose", "push"])
            col_upd.write("")
            col_upd.write("")
            if col_upd.button("Обновить"):
                row = df.loc[idx_to_upd]
                odds = row["odds_over"] if str(row["recommendation"]).startswith("OVER") else row["odds_under"]
                prof = row["stake"] * (odds - 1.0) if new_res == "win" else (-row["stake"] if new_res == "lose" else 0.0)
                df.at[idx_to_upd, "result"] = new_res
                df.at[idx_to_upd, "profit"] = round(prof, 2)
                save_history_df(df)
                st.rerun()

        st.dataframe(df, use_container_width=True)
        st.download_button("⬇️ Скачать историю (CSV)", df.to_csv(index=False).encode("utf-8"), "fouls_bets_history_v3.csv", "text/csv")
