import os
import pandas as pd
import requests
import streamlit as st

from f1_chat_ui import render_f1_chat_widget


# =============================================================================
# CONFIGURATION ET STYLE
# =============================================================================

st.set_page_config(
    page_title="Dashboard F1 - Saison Actuelle",
    page_icon="🏎️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        /* Réduction de l'espace au-dessus de la page */
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2rem;
        }

        /* En-tête principal */
        .hero {
            padding: 2rem;
            margin-bottom: 1.5rem;
            color: white;
            border-radius: 18px;
            background: linear-gradient(
                120deg,
                #e10600 0%,
                #9e0500 45%,
                #15151e 100%
            );
            box-shadow: 0 8px 25px rgba(0, 0, 0, 0.20);
        }

        .hero h1 {
            margin: 0;
            padding: 0;
            color: white;
            font-size: 2.4rem;
            font-weight: 800;
        }

        .hero p {
            margin-top: 0.65rem;
            margin-bottom: 0;
            color: #f1f1f1;
            font-size: 1.05rem;
        }

        /* Conteneurs des sections */
        div[data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 14px;
        }

        /* Indicateurs */
        div[data-testid="stMetric"] {
            padding: 1rem;
            border: 1px solid rgba(128, 128, 128, 0.18);
            border-radius: 14px;
            background-color: rgba(128, 128, 128, 0.05);
        }

        /* Boutons */
        .stButton > button {
            width: 100%;
            border-radius: 10px;
            font-weight: 600;
        }

        .stDownloadButton > button {
            width: 100%;
            border-radius: 10px;
            font-weight: 600;
        }

        /* Séparateur rouge */
        .f1-separator {
            height: 4px;
            margin: 0.5rem 0 1.5rem 0;
            border-radius: 4px;
            background: linear-gradient(
                90deg,
                #e10600,
                #ff8700,
                transparent
            );
        }

        /* Pied de page */
        .footer {
            margin-top: 2rem;
            color: #777777;
            text-align: center;
            font-size: 0.85rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# =============================================================================
# CHARGEMENT DES DONNÉES (AZURE GOLD + FALLBACK API JOLPICA)
# =============================================================================

JOLPICA_BASE_URL = "https://api.jolpi.ca/ergast/f1/current"

GOLD_PATHS = {
    "drivers_by_country": "az://gold/drivers/gold_drivers_by_country.parquet",
    "driver_standings": "az://gold/standings/gold_driver_standings.parquet",
    "constructor_standings": "az://gold/standings/gold_constructor_standings.parquet",
    "season_races": "az://gold/races/gold_season_races.parquet",
    "race_results_detail": "az://gold/results/gold_race_results_detail.parquet",
}


def get_azure_connection_string() -> str | None:
    """Récupère la chaîne de connexion Azure depuis Streamlit secrets ou l'environnement."""
    try:
        if "AZURE_STORAGE_CONNECTION_STRING" in st.secrets:
            return st.secrets["AZURE_STORAGE_CONNECTION_STRING"]
    except Exception:
        pass
    return os.environ.get("AZURE_STORAGE_CONNECTION_STRING")


def _fetch_jolpica_fallback() -> dict[str, pd.DataFrame]:
    """
    Construit les tables au schéma Gold directement depuis l'API Jolpica
    si certaines nouvelles tables Gold n'ont pas encore été générées sur Azure.
    """
    # 1. Résultats des courses (avec pagination)
    results_rows = []
    limit = 100
    offset = 0
    total = None

    while total is None or offset < total:
        resp = requests.get(
            f"{JOLPICA_BASE_URL}/results.json?limit={limit}&offset={offset}",
            timeout=30,
        )
        resp.raise_for_status()
        mr_data = resp.json().get("MRData", {})
        total = int(mr_data.get("total", 0))
        races_page = mr_data.get("RaceTable", {}).get("Races", [])
        if not races_page:
            break

        for race in races_page:
            circuit = race.get("Circuit", {})
            location = circuit.get("Location", {})
            for res in race.get("Results", []):
                driver = res.get("Driver", {})
                constructor = res.get("Constructor", {})
                r_time = res.get("Time", {})
                fl = res.get("FastestLap", {})
                fl_time = fl.get("Time", {})
                fl_speed = fl.get("AverageSpeed", {})

                grid = int(res["grid"]) if str(res.get("grid", "")).isdigit() else 0
                pos = (
                    int(res["position"])
                    if str(res.get("position", "")).isdigit()
                    else None
                )
                status = res.get("status", "")
                prenom = driver.get("givenName", "")
                nom = str(driver.get("familyName", "")).upper()

                results_rows.append(
                    {
                        "saison": int(race.get("season", 0)),
                        "manche": int(race.get("round", 0)),
                        "nom_grand_prix": race.get("raceName"),
                        "date_course": race.get("date"),
                        "nom_circuit": circuit.get("circuitName"),
                        "pays": location.get("country"),
                        "position_arrivee": pos,
                        "position_texte": res.get("positionText"),
                        "numero_voiture": (
                            int(res["number"])
                            if str(res.get("number", "")).isdigit()
                            else None
                        ),
                        "id_pilote": driver.get("driverId"),
                        "acronyme": driver.get("code"),
                        "prenom": prenom,
                        "nom_pilote": nom,
                        "nom_complet": f"{prenom} {nom}".strip(),
                        "nationalite_pilote": driver.get("nationality"),
                        "id_constructeur": constructor.get("constructorId"),
                        "ecurie": constructor.get("name"),
                        "grille_depart": grid,
                        "gain_positions": (
                            (grid - pos) if (grid > 0 and pos is not None) else 0
                        ),
                        "tours_completes": (
                            int(res["laps"])
                            if str(res.get("laps", "")).isdigit()
                            else 0
                        ),
                        "temps_course": r_time.get("time"),
                        "statut": status,
                        "categorie_statut": (
                            "Classé"
                            if (status == "Finished" or str(status).startswith("+"))
                            else "Abandon / Non classé"
                        ),
                        "points": float(res.get("points", 0.0)),
                        "rang_meilleur_tour": (
                            int(fl["rank"])
                            if str(fl.get("rank", "")).isdigit()
                            else None
                        ),
                        "tour_meilleur_tour": (
                            int(fl["lap"])
                            if str(fl.get("lap", "")).isdigit()
                            else None
                        ),
                        "temps_meilleur_tour": fl_time.get("time"),
                        "vitesse_meilleur_tour": (
                            float(fl_speed["speed"])
                            if fl_speed.get("speed") is not None
                            else None
                        ),
                    }
                )
        offset += limit

    df_results_detail = pd.DataFrame(results_rows)

    # 2. Classement Pilotes
    resp_ds = requests.get(
        f"{JOLPICA_BASE_URL}/driverStandings.json?limit=100", timeout=30
    )
    resp_ds.raise_for_status()
    ds_lists = (
        resp_ds.json()
        .get("MRData", {})
        .get("StandingsTable", {})
        .get("StandingsLists", [])
    )

    driver_rows = []
    if ds_lists:
        latest_ds = ds_lists[0]
        season = int(latest_ds.get("season", 0))
        round_num = int(latest_ds.get("round", 0))
        standings = latest_ds.get("DriverStandings", [])
        leader_pts = (
            max((float(x.get("points", 0)) for x in standings), default=0.0)
        )

        for item in standings:
            drv = item.get("Driver", {})
            constructors = item.get("Constructors", [])
            ecurie = " / ".join(
                c.get("name", "") for c in constructors if c.get("name")
            )
            drv_id = drv.get("driverId")
            prenom = drv.get("givenName", "")
            nom = str(drv.get("familyName", "")).upper()
            pts = float(item.get("points", 0.0))

            if not df_results_detail.empty and drv_id in df_results_detail["id_pilote"].values:
                sub = df_results_detail[df_results_detail["id_pilote"] == drv_id]
                courses_disp = len(sub)
                podiums = int((sub["position_arrivee"] <= 3).sum())
                poles = int((sub["grille_depart"] == 1).sum())
                fl_count = int((sub["rang_meilleur_tour"] == 1).sum())
                top10 = int((sub["points"] > 0).sum())
                pos_moy = round(float(sub["position_arrivee"].dropna().mean()), 1) if not sub["position_arrivee"].dropna().empty else None
            else:
                courses_disp = 0
                podiums = 0
                poles = 0
                fl_count = 0
                top10 = 0
                pos_moy = None

            driver_rows.append(
                {
                    "saison": season,
                    "manche": round_num,
                    "position": (
                        int(item["position"])
                        if str(item.get("position", "")).isdigit()
                        else None
                    ),
                    "id_pilote": drv_id,
                    "numero_pilote": (
                        int(drv["permanentNumber"])
                        if str(drv.get("permanentNumber", "")).isdigit()
                        else None
                    ),
                    "acronyme": drv.get("code"),
                    "prenom": prenom,
                    "nom_pilote": nom,
                    "nom_complet": f"{prenom} {nom}".strip(),
                    "nationalite": drv.get("nationality"),
                    "ecurie": ecurie,
                    "points": pts,
                    "ecart_leader": round(pts - leader_pts, 1),
                    "victoires": int(item.get("wins", 0)),
                    "podiums": podiums,
                    "pole_positions": poles,
                    "meilleurs_tours": fl_count,
                    "courses_dans_les_points": top10,
                    "courses_disputees": courses_disp,
                    "position_moyenne": pos_moy,
                }
            )
    df_driver_standings = pd.DataFrame(driver_rows)

    # 3. Classement Constructeurs
    resp_cs = requests.get(
        f"{JOLPICA_BASE_URL}/constructorStandings.json?limit=100", timeout=30
    )
    resp_cs.raise_for_status()
    cs_lists = (
        resp_cs.json()
        .get("MRData", {})
        .get("StandingsTable", {})
        .get("StandingsLists", [])
    )

    constructor_rows = []
    if cs_lists:
        latest_cs = cs_lists[0]
        season = int(latest_cs.get("season", 0))
        round_num = int(latest_cs.get("round", 0))
        c_standings = latest_cs.get("ConstructorStandings", [])
        leader_c_pts = max(
            (float(x.get("points", 0)) for x in c_standings), default=0.0
        )
        total_c_pts = sum(float(x.get("points", 0)) for x in c_standings)

        for item in c_standings:
            c = item.get("Constructor", {})
            c_id = c.get("constructorId")
            pts = float(item.get("points", 0.0))

            if not df_results_detail.empty and c_id in df_results_detail["id_constructeur"].values:
                sub = df_results_detail[
                    df_results_detail["id_constructeur"] == c_id
                ]
                podiums = int((sub["position_arrivee"] <= 3).sum())
                poles = int((sub["grille_depart"] == 1).sum())
                fl_count = int((sub["rang_meilleur_tour"] == 1).sum())
                best_pos = (
                    int(sub["position_arrivee"].dropna().min())
                    if not sub["position_arrivee"].dropna().empty
                    else None
                )
                nb_pilotes = int(sub["id_pilote"].nunique())
            else:
                podiums = 0
                poles = 0
                fl_count = 0
                best_pos = None
                nb_pilotes = 0

            constructor_rows.append(
                {
                    "saison": season,
                    "manche": round_num,
                    "position": (
                        int(item["position"])
                        if str(item.get("position", "")).isdigit()
                        else None
                    ),
                    "id_constructeur": c_id,
                    "ecurie": c.get("name"),
                    "nationalite_ecurie": c.get("nationality"),
                    "points": pts,
                    "ecart_leader": round(pts - leader_c_pts, 1),
                    "part_points_pct": (
                        round(pts * 100.0 / total_c_pts, 1)
                        if total_c_pts > 0
                        else 0.0
                    ),
                    "victoires": int(item.get("wins", 0)),
                    "podiums": podiums,
                    "pole_positions": poles,
                    "meilleurs_tours": fl_count,
                    "meilleure_position": best_pos,
                    "nb_pilotes": nb_pilotes,
                }
            )
    df_constructor_standings = pd.DataFrame(constructor_rows)

    # 4. Calendrier et synthèse des courses
    resp_races = requests.get(f"{JOLPICA_BASE_URL}.json?limit=100", timeout=30)
    resp_races.raise_for_status()
    races_list = (
        resp_races.json().get("MRData", {}).get("RaceTable", {}).get("Races", [])
    )

    races_rows = []
    for race in races_list:
        manche = int(race.get("round", 0))
        circuit = race.get("Circuit", {})
        loc = circuit.get("Location", {})

        vainqueur = None
        ecurie_vainqueur = None
        temps_vainqueur = None
        deuxieme = None
        troisieme = None
        pole_position = None
        meilleur_tour_pilote = None
        temps_meilleur_tour = None
        tours_course = None
        statut_course = "À venir"

        if not df_results_detail.empty and manche in df_results_detail["manche"].values:
            sub = df_results_detail[df_results_detail["manche"] == manche]
            if not sub.empty:
                statut_course = "Terminée"
                p1 = sub[sub["position_arrivee"] == 1]
                p2 = sub[sub["position_arrivee"] == 2]
                p3 = sub[sub["position_arrivee"] == 3]
                pole = sub[sub["grille_depart"] == 1]
                fl = sub[sub["rang_meilleur_tour"] == 1]

                if not p1.empty:
                    vainqueur = p1.iloc[0]["nom_complet"]
                    ecurie_vainqueur = p1.iloc[0]["ecurie"]
                    temps_vainqueur = p1.iloc[0]["temps_course"]
                if not p2.empty:
                    deuxieme = p2.iloc[0]["nom_complet"]
                if not p3.empty:
                    troisieme = p3.iloc[0]["nom_complet"]
                if not pole.empty:
                    pole_position = pole.iloc[0]["nom_complet"]
                if not fl.empty:
                    meilleur_tour_pilote = fl.iloc[0]["nom_complet"]
                    temps_meilleur_tour = fl.iloc[0]["temps_meilleur_tour"]
                tours_course = int(sub["tours_completes"].max())

        races_rows.append(
            {
                "saison": int(race.get("season", 0)),
                "manche": manche,
                "nom_grand_prix": race.get("raceName"),
                "date_course": race.get("date"),
                "heure_utc": race.get("time"),
                "nom_circuit": circuit.get("circuitName"),
                "ville": loc.get("locality"),
                "pays": loc.get("country"),
                "latitude": (
                    float(loc["lat"]) if loc.get("lat") is not None else None
                ),
                "longitude": (
                    float(loc["long"]) if loc.get("long") is not None else None
                ),
                "statut_course": statut_course,
                "vainqueur": vainqueur,
                "ecurie_vainqueur": ecurie_vainqueur,
                "temps_vainqueur": temps_vainqueur,
                "deuxieme": deuxieme,
                "troisieme": troisieme,
                "pole_position": pole_position,
                "meilleur_tour_pilote": meilleur_tour_pilote,
                "temps_meilleur_tour": temps_meilleur_tour,
                "tours_course": tours_course,
            }
        )
    df_season_races = pd.DataFrame(races_rows)

    # 5. Pilotes par nationalité
    resp_drv = requests.get(
        f"{JOLPICA_BASE_URL}/drivers.json?limit=100", timeout=30
    )
    resp_drv.raise_for_status()
    drv_list = (
        resp_drv.json()
        .get("MRData", {})
        .get("DriverTable", {})
        .get("Drivers", [])
    )
    df_drv_raw = pd.DataFrame(drv_list)
    if not df_drv_raw.empty and "permanentNumber" in df_drv_raw.columns:
        df_drv_raw = df_drv_raw[df_drv_raw["permanentNumber"].notna()]
        df_drivers_by_country = (
            df_drv_raw.groupby("nationality", as_index=False)
            .size()
            .rename(
                columns={
                    "nationality": "nationalite",
                    "size": "nombre_de_pilotes",
                }
            )
            .sort_values("nombre_de_pilotes", ascending=False)
        )
    else:
        df_drivers_by_country = pd.DataFrame(
            columns=["nationalite", "nombre_de_pilotes"]
        )

    return {
        "drivers_by_country": df_drivers_by_country,
        "driver_standings": df_driver_standings,
        "constructor_standings": df_constructor_standings,
        "season_races": df_season_races,
        "race_results_detail": df_results_detail,
    }


@st.cache_data(
    ttl=3600,
    show_spinner="Chargement des données F1 (Couche Gold Azure / Jolpica)...",
)
def load_all_data() -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """
    Charge les 5 tables de la couche Gold depuis Azure Data Lake.
    Si une table Gold n'est pas encore présente sur Azure, utilise le fallback Jolpica
    pour garantir un affichage complet sans interruption.
    """
    connection_string = get_azure_connection_string()
    datasets: dict[str, pd.DataFrame] = {}
    sources_status: dict[str, str] = {}
    fallback_data: dict[str, pd.DataFrame] | None = None

    for key, azure_path in GOLD_PATHS.items():
        loaded_from_azure = False
        if connection_string:
            try:
                df = pd.read_parquet(
                    azure_path,
                    storage_options={"connection_string": connection_string},
                )
                datasets[key] = df
                sources_status[key] = f"Azure Gold ({azure_path})"
                loaded_from_azure = True
            except Exception:
                loaded_from_azure = False

        if not loaded_from_azure:
            if fallback_data is None:
                fallback_data = _fetch_jolpica_fallback()
            datasets[key] = fallback_data[key]
            sources_status[key] = "API Jolpica (En attente du prochain build Gold Azure)"

    return datasets, sources_status


# =============================================================================
# EN-TÊTE PRINCIPAL
# =============================================================================

st.markdown(
    """
    <div class="hero">
        <h1>🏎️ Tableau de bord Formule 1 — Saison Actuelle</h1>
        <p>
            Suivi complet du Championnat du Monde : classement des pilotes, constructeurs,
            calendrier des Grands Prix, résultats détaillés par course et répartition par nationalité.
        </p>
    </div>
    <div class="f1-separator"></div>
    """,
    unsafe_allow_html=True,
)


# =============================================================================
# CHARGEMENT ET BARRE LATÉRALE
# =============================================================================

try:
    data_dict, sources_info = load_all_data()

    df_driver_standings = data_dict["driver_standings"]
    df_constructor_standings = data_dict["constructor_standings"]
    df_season_races = data_dict["season_races"]
    df_race_results = data_dict["race_results_detail"]
    df_drivers_country = data_dict["drivers_by_country"]

    current_season = (
        int(df_season_races["saison"].iloc[0])
        if not df_season_races.empty and "saison" in df_season_races.columns
        else "Actuelle"
    )
    completed_rounds = (
        int((df_season_races["statut_course"] == "Terminée").sum())
        if not df_season_races.empty and "statut_course" in df_season_races.columns
        else 0
    )
    total_rounds = len(df_season_races)

    with st.sidebar:
        st.header(f"🏁 Saison {current_season}")
        st.caption(
            f"Progression : **{completed_rounds} / {total_rounds}** Grands Prix disputés"
        )
        if total_rounds > 0:
            st.progress(min(1.0, completed_rounds / total_rounds))

        st.divider()
        st.subheader("🔍 Filtres globaux")

        all_teams = (
            sorted(df_driver_standings["ecurie"].dropna().unique().tolist())
            if not df_driver_standings.empty and "ecurie" in df_driver_standings.columns
            else []
        )
        selected_teams = st.multiselect(
            "Écuries (Classement Pilotes)",
            options=all_teams,
            default=all_teams,
            placeholder="Toutes les écuries",
        )

        race_status_filter = st.radio(
            "Affichage du calendrier",
            options=["Toutes les courses", "Terminée", "À venir"],
            index=0,
        )

        st.divider()

        if st.button("🔄 Actualiser les données", type="primary"):
            load_all_data.clear()
            st.rerun()

        st.caption("Architecture Medallion : Bronze → Silver → Gold")

    # =========================================================================
    # NAVIGATION PAR ONGLETS
    # =========================================================================

    (
        tab_drivers,
        tab_constructors,
        tab_calendar,
        tab_race_detail,
        tab_nationalities,
    ) = st.tabs(
        [
            "🏆 Classement Pilotes",
            "🛠️ Classement Constructeurs",
            "📅 Calendrier & Courses",
            "🏁 Analyse par Grand Prix",
            "🌍 Nationalités des Pilotes",
        ]
    )

    # =========================================================================
    # ONGLET 1 : CLASSEMENT PILOTES
    # =========================================================================
    with tab_drivers:
        if df_driver_standings.empty:
            st.info("Aucun classement pilote disponible pour la saison actuelle.")
        else:
            df_ds_filtered = (
                df_driver_standings[
                    df_driver_standings["ecurie"].isin(selected_teams)
                ].copy()
                if selected_teams
                else df_driver_standings.copy()
            )
            df_ds_filtered = df_ds_filtered.sort_values(
                ["position", "points"], ascending=[True, False]
            )

            leader_row = df_driver_standings.iloc[0]
            p2_gap = (
                abs(float(df_driver_standings.iloc[1]["ecart_leader"]))
                if len(df_driver_standings) > 1
                else 0.0
            )
            distinct_winners = int((df_driver_standings["victoires"] > 0).sum())
            distinct_podiums = int((df_driver_standings["podiums"] > 0).sum())

            k1, k2, k3, k4 = st.columns(4)
            with k1:
                st.metric(
                    label="🥇 Leader du Championnat",
                    value=leader_row["nom_complet"],
                    delta=f"{leader_row['points']:g} pts ({leader_row['ecurie']})",
                )
            with k2:
                st.metric(
                    label="⚡ Écart P1 ↔ P2",
                    value=f"{p2_gap:g} pts",
                )
            with k3:
                st.metric(
                    label="🏆 Vainqueurs différents",
                    value=distinct_winners,
                )
            with k4:
                st.metric(
                    label="🍾 Pilotes sur le podium",
                    value=distinct_podiums,
                )

            st.write("")

            col_chart, col_podium = st.columns([2, 1], gap="large")

            with col_chart:
                with st.container(border=True):
                    st.subheader("📊 Points au Championnat Pilotes")
                    st.caption(
                        "Classement des pilotes selon le total de points inscrits cette saison."
                    )
                    if df_ds_filtered.empty:
                        st.info("Aucun pilote ne correspond aux filtres sélectionnés.")
                    else:
                        st.bar_chart(
                            data=df_ds_filtered.head(20),
                            x="nom_complet",
                            y="points",
                            color="#E10600",
                            horizontal=True,
                            sort="-points",
                            height=500,
                        )

            with col_podium:
                with st.container(border=True):
                    st.subheader("🏅 Top 5 du Championnat")
                    for _, row in df_ds_filtered.head(5).iterrows():
                        pos = int(row["position"]) if pd.notna(row["position"]) else 0
                        medal = (
                            "🥇"
                            if pos == 1
                            else "🥈"
                            if pos == 2
                            else "🥉"
                            if pos == 3
                            else "🏁"
                        )
                        st.markdown(
                            f"""
                            **{medal} {pos}. {row['nom_complet']}** (`{row['acronyme'] or '-'}`)  
                            🏎️ *{row['ecurie']}* • **{row['points']:g} pts** ({row['ecart_leader']:+g})  
                            🏆 {int(row['victoires'])} vict. | 🍾 {int(row['podiums'])} pod. | ⚡ {int(row['pole_positions'])} pole(s)
                            """
                        )
                        st.divider()

            st.write("")

            with st.container(border=True):
                title_col, dl_col = st.columns([4, 1], vertical_alignment="center")
                with title_col:
                    st.subheader("📋 Tableau complet du Classement Pilotes")
                    st.caption(f"{len(df_ds_filtered)} pilote(s) affiché(s).")
                with dl_col:
                    st.download_button(
                        label="⬇️ Télécharger CSV",
                        data=df_ds_filtered.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"f1_classement_pilotes_{current_season}.csv",
                        mime="text/csv",
                        key="dl_drivers",
                    )

                display_cols = [
                    "position",
                    "nom_complet",
                    "acronyme",
                    "numero_pilote",
                    "ecurie",
                    "nationalite",
                    "points",
                    "ecart_leader",
                    "victoires",
                    "podiums",
                    "pole_positions",
                    "meilleurs_tours",
                    "courses_disputees",
                    "position_moyenne",
                ]
                available_cols = [c for c in display_cols if c in df_ds_filtered.columns]

                st.dataframe(
                    df_ds_filtered[available_cols],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "position": st.column_config.NumberColumn("Pos.", format="%d"),
                        "nom_complet": st.column_config.TextColumn("Pilote", width="medium"),
                        "acronyme": st.column_config.TextColumn("Code"),
                        "numero_pilote": st.column_config.NumberColumn("N°", format="%d"),
                        "ecurie": st.column_config.TextColumn("Écurie", width="medium"),
                        "nationalite": st.column_config.TextColumn("Nationalité"),
                        "points": st.column_config.NumberColumn("Points", format="%.1f"),
                        "ecart_leader": st.column_config.NumberColumn("Écart", format="%+.1f"),
                        "victoires": st.column_config.NumberColumn("Victoires", format="%d"),
                        "podiums": st.column_config.NumberColumn("Podiums", format="%d"),
                        "pole_positions": st.column_config.NumberColumn("Poles", format="%d"),
                        "meilleurs_tours": st.column_config.NumberColumn("Meilleurs Tours", format="%d"),
                        "courses_disputees": st.column_config.NumberColumn("Courses", format="%d"),
                        "position_moyenne": st.column_config.NumberColumn("Pos. Moyenne", format="%.1f"),
                    },
                    height=460,
                )

    # =========================================================================
    # ONGLET 2 : CLASSEMENT CONSTRUCTEURS
    # =========================================================================
    with tab_constructors:
        if df_constructor_standings.empty:
            st.info("Aucun classement constructeur disponible pour la saison actuelle.")
        else:
            df_cs = df_constructor_standings.sort_values(
                ["position", "points"], ascending=[True, False]
            )
            top_team = df_cs.iloc[0]
            c_gap = (
                abs(float(df_cs.iloc[1]["ecart_leader"]))
                if len(df_cs) > 1
                else 0.0
            )
            winning_teams = int((df_cs["victoires"] > 0).sum())

            c1, c2, c3, c4 = st.columns(4)
            with c1:
                st.metric(
                    label="🥇 Écurie Leader",
                    value=top_team["ecurie"],
                    delta=f"{top_team['points']:g} pts",
                )
            with c2:
                st.metric(
                    label="⚡ Écart P1 ↔ P2",
                    value=f"{c_gap:g} pts",
                )
            with c3:
                st.metric(
                    label="📈 Part des points du leader",
                    value=f"{top_team['part_points_pct']:.1f} %",
                )
            with c4:
                st.metric(
                    label="🏁 Écuries victorieuses",
                    value=f"{winning_teams} / {len(df_cs)}",
                )

            st.write("")

            col_c_chart, col_c_podium = st.columns([2, 1], gap="large")

            with col_c_chart:
                with st.container(border=True):
                    st.subheader("📊 Points au Championnat Constructeurs")
                    st.caption("Total des points cumulés par chaque écurie.")
                    st.bar_chart(
                        data=df_cs,
                        x="ecurie",
                        y="points",
                        color="#FF8700",
                        horizontal=True,
                        sort="-points",
                        height=440,
                    )

            with col_c_podium:
                with st.container(border=True):
                    st.subheader("🏆 Top 5 Constructeurs")
                    for _, row in df_cs.head(5).iterrows():
                        pos = int(row["position"]) if pd.notna(row["position"]) else 0
                        medal = (
                            "🥇"
                            if pos == 1
                            else "🥈"
                            if pos == 2
                            else "🥉"
                            if pos == 3
                            else "🏁"
                        )
                        st.markdown(
                            f"""
                            **{medal} {pos}. {row['ecurie']}** ({row['nationalite_ecurie']})  
                            **{row['points']:g} pts** ({row['part_points_pct']:.1f}% des points)  
                            🏆 {int(row['victoires'])} vict. | 🍾 {int(row['podiums'])} pod. | ⚡ {int(row['pole_positions'])} pole(s)
                            """
                        )
                        st.divider()

            st.write("")

            with st.container(border=True):
                t_col, d_col = st.columns([4, 1], vertical_alignment="center")
                with t_col:
                    st.subheader("📋 Tableau complet des Constructeurs")
                    st.caption(f"{len(df_cs)} écuries engagées.")
                with d_col:
                    st.download_button(
                        label="⬇️ Télécharger CSV",
                        data=df_cs.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"f1_classement_constructeurs_{current_season}.csv",
                        mime="text/csv",
                        key="dl_constructors",
                    )

                c_cols = [
                    "position",
                    "ecurie",
                    "nationalite_ecurie",
                    "points",
                    "ecart_leader",
                    "part_points_pct",
                    "victoires",
                    "podiums",
                    "pole_positions",
                    "meilleurs_tours",
                    "meilleure_position",
                    "nb_pilotes",
                ]
                avail_c_cols = [c for c in c_cols if c in df_cs.columns]

                st.dataframe(
                    df_cs[avail_c_cols],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "position": st.column_config.NumberColumn("Pos.", format="%d"),
                        "ecurie": st.column_config.TextColumn("Écurie", width="medium"),
                        "nationalite_ecurie": st.column_config.TextColumn("Nationalité"),
                        "points": st.column_config.NumberColumn("Points", format="%.1f"),
                        "ecart_leader": st.column_config.NumberColumn("Écart", format="%+.1f"),
                        "part_points_pct": st.column_config.ProgressColumn(
                            "Part des points (%)",
                            format="%.1f %%",
                            min_value=0,
                            max_value=100,
                        ),
                        "victoires": st.column_config.NumberColumn("Victoires", format="%d"),
                        "podiums": st.column_config.NumberColumn("Podiums", format="%d"),
                        "pole_positions": st.column_config.NumberColumn("Poles", format="%d"),
                        "meilleurs_tours": st.column_config.NumberColumn("Meilleurs Tours", format="%d"),
                        "meilleure_position": st.column_config.NumberColumn("Meilleur Résultat", format="P%d"),
                        "nb_pilotes": st.column_config.NumberColumn("Pilotes utilisés", format="%d"),
                    },
                    height=420,
                )

    # =========================================================================
    # ONGLET 3 : CALENDRIER & COURSES DE LA SAISON
    # =========================================================================
    with tab_calendar:
        if df_season_races.empty:
            st.info("Aucun calendrier disponible pour la saison actuelle.")
        else:
            df_races_filtered = df_season_races.copy()
            if race_status_filter != "Toutes les courses":
                df_races_filtered = df_races_filtered[
                    df_races_filtered["statut_course"] == race_status_filter
                ].copy()

            completed_df = df_season_races[
                df_season_races["statut_course"] == "Terminée"
            ]
            upcoming_df = df_season_races[
                df_season_races["statut_course"] == "À venir"
            ]

            last_race_name = (
                completed_df.iloc[-1]["nom_grand_prix"]
                if not completed_df.empty
                else "Aucune course terminée"
            )
            last_winner = (
                completed_df.iloc[-1]["vainqueur"]
                if not completed_df.empty
                else "-"
            )
            next_race_name = (
                upcoming_df.iloc[0]["nom_grand_prix"]
                if not upcoming_df.empty
                else "Saison terminée"
            )
            next_race_date = (
                str(upcoming_df.iloc[0]["date_course"])
                if not upcoming_df.empty
                else "-"
            )

            r1, r2, r3, r4 = st.columns(4)
            with r1:
                st.metric("🗓️ Total Grands Prix", total_rounds)
            with r2:
                st.metric("🏁 Courses terminées", len(completed_df))
            with r3:
                st.metric(
                    "🥇 Dernier Grand Prix",
                    last_race_name,
                    delta=f"Vainqueur : {last_winner}" if last_winner != "-" else None,
                )
            with r4:
                st.metric(
                    "⏭️ Prochain Grand Prix",
                    next_race_name,
                    delta=next_race_date if next_race_date != "-" else None,
                )

            st.write("")

            map_col, recent_col = st.columns([3, 2], gap="large")

            with map_col:
                with st.container(border=True):
                    st.subheader("🗺️ Carte mondiale des circuits de la saison")
                    st.caption(
                        "Localisation géographique de tous les circuits inscrits au calendrier."
                    )
                    df_map = df_races_filtered.dropna(
                        subset=["latitude", "longitude"]
                    ).copy()
                    if not df_map.empty:
                        st.map(
                            df_map,
                            latitude="latitude",
                            longitude="longitude",
                            color="#E10600",
                            zoom=1,
                            height=420,
                        )
                    else:
                        st.info("Coordonnées géographiques non disponibles.")

            with recent_col:
                with st.container(border=True):
                    st.subheader("🍾 Derniers Podiums")
                    if completed_df.empty:
                        st.info("Aucune course n'a encore été disputée cette saison.")
                    else:
                        for _, r_row in completed_df.tail(4).iloc[::-1].iterrows():
                            st.markdown(
                                f"""
                                **Manche {int(r_row['manche'])} — {r_row['nom_grand_prix']}** ({r_row['date_course']})  
                                🥇 **{r_row['vainqueur'] or '-'}** (*{r_row['ecurie_vainqueur'] or '-'}*)  
                                🥈 {r_row['deuxieme'] or '-'} • 🥉 {r_row['troisieme'] or '-'}  
                                ⚡ Pole : {r_row['pole_position'] or '-'} | ⏱️ MT : {r_row['meilleur_tour_pilote'] or '-'} ({r_row['temps_meilleur_tour'] or '-'})
                                """
                            )
                            st.divider()

            st.write("")

            with st.container(border=True):
                cal_title_col, cal_dl_col = st.columns(
                    [4, 1], vertical_alignment="center"
                )
                with cal_title_col:
                    st.subheader("📋 Calendrier officiel & Résultats de la saison")
                    st.caption(
                        f"{len(df_races_filtered)} Grand(s) Prix affiché(s)."
                    )
                with cal_dl_col:
                    st.download_button(
                        label="⬇️ Télécharger CSV",
                        data=df_races_filtered.to_csv(index=False).encode(
                            "utf-8-sig"
                        ),
                        file_name=f"f1_calendrier_{current_season}.csv",
                        mime="text/csv",
                        key="dl_calendar",
                    )

                cal_cols = [
                    "manche",
                    "nom_grand_prix",
                    "date_course",
                    "nom_circuit",
                    "ville",
                    "pays",
                    "statut_course",
                    "vainqueur",
                    "ecurie_vainqueur",
                    "deuxieme",
                    "troisieme",
                    "pole_position",
                    "meilleur_tour_pilote",
                    "temps_meilleur_tour",
                ]
                avail_cal_cols = [
                    c for c in cal_cols if c in df_races_filtered.columns
                ]

                st.dataframe(
                    df_races_filtered[avail_cal_cols],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "manche": st.column_config.NumberColumn("Manche", format="%d"),
                        "nom_grand_prix": st.column_config.TextColumn("Grand Prix", width="medium"),
                        "date_course": st.column_config.DateColumn("Date"),
                        "nom_circuit": st.column_config.TextColumn("Circuit", width="medium"),
                        "ville": st.column_config.TextColumn("Ville"),
                        "pays": st.column_config.TextColumn("Pays"),
                        "statut_course": st.column_config.TextColumn("Statut"),
                        "vainqueur": st.column_config.TextColumn("🥇 Vainqueur"),
                        "ecurie_vainqueur": st.column_config.TextColumn("Écurie Gagnante"),
                        "deuxieme": st.column_config.TextColumn("🥈 2e"),
                        "troisieme": st.column_config.TextColumn("🥉 3e"),
                        "pole_position": st.column_config.TextColumn("⚡ Pole Position"),
                        "meilleur_tour_pilote": st.column_config.TextColumn("⏱️ Meilleur Tour"),
                        "temps_meilleur_tour": st.column_config.TextColumn("Temps MT"),
                    },
                    height=480,
                )

    # =========================================================================
    # ONGLET 4 : ANALYSE DÉTAILLÉE PAR GRAND PRIX
    # =========================================================================
    with tab_race_detail:
        if df_race_results.empty:
            st.info(
                "Aucun résultat détaillé de Grand Prix n'est encore disponible pour cette saison."
            )
        else:
            races_available = (
                df_race_results[["manche", "nom_grand_prix", "date_course"]]
                .drop_duplicates()
                .sort_values("manche", ascending=False)
            )
            race_options = {
                f"Manche {int(row['manche'])} — {row['nom_grand_prix']} ({row['date_course']})": int(
                    row["manche"]
                )
                for _, row in races_available.iterrows()
            }

            selected_race_label = st.selectbox(
                "🏁 Sélectionner un Grand Prix disputé",
                options=list(race_options.keys()),
                index=0,
            )
            selected_round = race_options[selected_race_label]

            df_gp = (
                df_race_results[df_race_results["manche"] == selected_round]
                .sort_values("position_arrivee", ascending=True, na_position="last")
                .copy()
            )

            p1_gp = df_gp[df_gp["position_arrivee"] == 1]
            pole_gp = df_gp[df_gp["grille_depart"] == 1]
            fl_gp = df_gp[df_gp["rang_meilleur_tour"] == 1]
            best_climber = df_gp.sort_values("gain_positions", ascending=False).iloc[0]
            classified_count = int((df_gp["categorie_statut"] == "Classé").sum())

            g1, g2, g3, g4 = st.columns(4)
            with g1:
                st.metric(
                    "🥇 Vainqueur du GP",
                    p1_gp.iloc[0]["nom_complet"] if not p1_gp.empty else "-",
                    delta=p1_gp.iloc[0]["temps_course"] if not p1_gp.empty else None,
                )
            with g2:
                st.metric(
                    "⚡ Pole Position",
                    pole_gp.iloc[0]["nom_complet"] if not pole_gp.empty else "-",
                    delta=pole_gp.iloc[0]["ecurie"] if not pole_gp.empty else None,
                )
            with g3:
                st.metric(
                    "⏱️ Meilleur Tour en course",
                    fl_gp.iloc[0]["nom_complet"] if not fl_gp.empty else "-",
                    delta=(
                        f"{fl_gp.iloc[0]['temps_meilleur_tour']} (Tour {int(fl_gp.iloc[0]['tour_meilleur_tour'])})"
                        if not fl_gp.empty
                        and pd.notna(fl_gp.iloc[0]["temps_meilleur_tour"])
                        else None
                    ),
                )
            with g4:
                st.metric(
                    "🚀 Plus forte remontée",
                    best_climber["nom_complet"],
                    delta=f"{int(best_climber['gain_positions']):+d} places (P{int(best_climber['grille_depart'])} → P{int(best_climber['position_arrivee']) if pd.notna(best_climber['position_arrivee']) else '-'} | {classified_count}/{len(df_gp)} classés)",
                )

            st.write("")

            gp_col1, gp_col2 = st.columns(2, gap="large")

            with gp_col1:
                with st.container(border=True):
                    st.subheader("📈 Positions gagnées / perdues (Grille vs Arrivée)")
                    st.caption(
                        "Différence entre la position sur la grille de départ et la position finale."
                    )
                    st.bar_chart(
                        data=df_gp,
                        x="nom_complet",
                        y="gain_positions",
                        color="#E10600",
                        horizontal=True,
                        sort="-gain_positions",
                        height=440,
                    )

            with gp_col2:
                with st.container(border=True):
                    st.subheader("🏅 Points marqués sur ce Grand Prix")
                    st.caption("Pilotes ayant terminé dans le Top 10.")
                    df_gp_points = df_gp[df_gp["points"] > 0]
                    if df_gp_points.empty:
                        st.info("Aucun point attribué.")
                    else:
                        st.bar_chart(
                            data=df_gp_points,
                            x="nom_complet",
                            y="points",
                            color="#FF8700",
                            horizontal=True,
                            sort="-points",
                            height=440,
                        )

            st.write("")

            with st.container(border=True):
                gp_t_col, gp_dl_col = st.columns(
                    [4, 1], vertical_alignment="center"
                )
                with gp_t_col:
                    st.subheader(
                        f"📋 Classement officiel — {df_gp.iloc[0]['nom_grand_prix']}"
                    )
                    st.caption(
                        f"Circuit : {df_gp.iloc[0]['nom_circuit']} ({df_gp.iloc[0]['pays']}) • {len(df_gp)} pilotes engagés."
                    )
                with gp_dl_col:
                    st.download_button(
                        label="⬇️ Télécharger CSV",
                        data=df_gp.to_csv(index=False).encode("utf-8-sig"),
                        file_name=f"f1_resultats_manche_{selected_round}_{current_season}.csv",
                        mime="text/csv",
                        key="dl_gp_detail",
                    )

                gp_cols = [
                    "position_arrivee",
                    "nom_complet",
                    "acronyme",
                    "numero_voiture",
                    "ecurie",
                    "grille_depart",
                    "gain_positions",
                    "tours_completes",
                    "temps_course",
                    "statut",
                    "temps_meilleur_tour",
                    "vitesse_meilleur_tour",
                    "points",
                ]
                avail_gp_cols = [c for c in gp_cols if c in df_gp.columns]

                st.dataframe(
                    df_gp[avail_gp_cols],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "position_arrivee": st.column_config.NumberColumn("Pos.", format="%d"),
                        "nom_complet": st.column_config.TextColumn("Pilote", width="medium"),
                        "acronyme": st.column_config.TextColumn("Code"),
                        "numero_voiture": st.column_config.NumberColumn("N°", format="%d"),
                        "ecurie": st.column_config.TextColumn("Écurie", width="medium"),
                        "grille_depart": st.column_config.NumberColumn("Grille", format="%d"),
                        "gain_positions": st.column_config.NumberColumn("Gain / Perte", format="%+d"),
                        "tours_completes": st.column_config.NumberColumn("Tours", format="%d"),
                        "temps_course": st.column_config.TextColumn("Temps"),
                        "statut": st.column_config.TextColumn("Statut"),
                        "temps_meilleur_tour": st.column_config.TextColumn("Meilleur Tour"),
                        "vitesse_meilleur_tour": st.column_config.NumberColumn(
                            "Vitesse MT (km/h)", format="%.1f"
                        ),
                        "points": st.column_config.NumberColumn("Points", format="%.1f"),
                    },
                    height=500,
                )

    # =========================================================================
    # ONGLET 5 : RÉPARTITION DES PILOTES PAR NATIONALITÉ
    # =========================================================================
    with tab_nationalities:
        if df_drivers_country.empty:
            st.warning("Aucune donnée de nationalité des pilotes disponible.")
        else:
            nationalities = sorted(
                df_drivers_country["nationalite"].dropna().unique().tolist()
            )

            filter_col1, filter_col2 = st.columns([3, 1])
            with filter_col1:
                selected_nationalities = st.multiselect(
                    "Filtrer par nationalités",
                    options=nationalities,
                    default=nationalities,
                    placeholder="Sélectionner une nationalité",
                )
            with filter_col2:
                maximum_rows = max(1, len(nationalities))
                top_n = st.slider(
                    "Top N nationalités",
                    min_value=1,
                    max_value=maximum_rows,
                    value=min(10, maximum_rows),
                )

            if selected_nationalities:
                df_nat_filtered = df_drivers_country[
                    df_drivers_country["nationalite"].isin(selected_nationalities)
                ].copy()
            else:
                df_nat_filtered = df_drivers_country.iloc[0:0].copy()

            df_nat_chart = df_nat_filtered.sort_values(
                "nombre_de_pilotes", ascending=False
            ).head(top_n)

            total_drivers = int(df_nat_filtered["nombre_de_pilotes"].sum())
            total_nationalities = df_nat_filtered["nationalite"].nunique()

            if not df_nat_chart.empty:
                leading_country = df_nat_chart.iloc[0]["nationalite"]
                leading_value = int(df_nat_chart.iloc[0]["nombre_de_pilotes"])
            else:
                leading_country = "Aucune"
                leading_value = 0

            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.metric(
                    label="Nombre total de pilotes",
                    value=f"{total_drivers:,}".replace(",", " "),
                )
            with m2:
                st.metric(
                    label="Nationalités représentées",
                    value=total_nationalities,
                )
            with m3:
                st.metric(
                    label="Nationalité dominante",
                    value=leading_country,
                )
            with m4:
                st.metric(
                    label="Pilotes de cette nationalité",
                    value=leading_value,
                )

            st.write("")

            chart_col, ranking_col = st.columns([2, 1], gap="large")

            with chart_col:
                with st.container(border=True):
                    st.subheader("📊 Répartition des pilotes par nationalité")
                    st.caption(
                        f"Top {min(top_n, len(df_nat_chart))} des nationalités selon le nombre de pilotes."
                    )
                    if df_nat_chart.empty:
                        st.info("Aucune donnée ne correspond aux filtres sélectionnés.")
                    else:
                        st.bar_chart(
                            data=df_nat_chart,
                            x="nationalite",
                            y="nombre_de_pilotes",
                            color="#E10600",
                            horizontal=True,
                            sort="-nombre_de_pilotes",
                            height=450,
                        )

            with ranking_col:
                with st.container(border=True):
                    st.subheader("🏆 Classement par pays")
                    if df_nat_chart.empty:
                        st.info("Aucun classement disponible.")
                    else:
                        ranking = df_nat_chart.reset_index(drop=True).copy()
                        ranking.index = ranking.index + 1

                        for position, row in ranking.head(5).iterrows():
                            medal = (
                                "🥇"
                                if position == 1
                                else "🥈"
                                if position == 2
                                else "🥉"
                                if position == 3
                                else "🏁"
                            )
                            st.markdown(
                                f"""
                                **{medal} {position}. {row["nationalite"]}**  
                                {int(row["nombre_de_pilotes"])} pilote(s)
                                """
                            )
                            if position < min(5, len(ranking)):
                                st.divider()

            st.write("")

            with st.container(border=True):
                table_title_col, download_col = st.columns(
                    [4, 1],
                    vertical_alignment="center",
                )
                with table_title_col:
                    st.subheader("📋 Données détaillées par nationalité")
                    st.caption(f"{len(df_nat_filtered)} ligne(s) affichée(s).")
                with download_col:
                    csv_data = df_nat_filtered.to_csv(index=False).encode("utf-8-sig")
                    st.download_button(
                        label="⬇️ Télécharger CSV",
                        data=csv_data,
                        file_name="f1_pilotes_par_nationalite.csv",
                        mime="text/csv",
                        key="dl_nat",
                    )

                st.dataframe(
                    df_nat_filtered.sort_values(
                        "nombre_de_pilotes", ascending=False
                    ),
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "nationalite": st.column_config.TextColumn(
                            "Nationalité",
                            help="Nationalité des pilotes",
                            width="large",
                        ),
                        "nombre_de_pilotes": st.column_config.NumberColumn(
                            "Nombre de pilotes",
                            help="Nombre de pilotes pour ce pays",
                            format="%d",
                        ),
                    },
                    height=400,
                )

    # =========================================================================
    # INFORMATIONS TECHNIQUES
    # =========================================================================
    st.write("")
    with st.expander("ℹ️ Informations techniques & État de la couche Gold"):
        for dataset_name, source_desc in sources_info.items():
            df_cur = data_dict[dataset_name]
            st.markdown(
                f"- **`{dataset_name}`** : {len(df_cur)} lignes • {len(df_cur.columns)} colonnes — *Source : {source_desc}*"
            )

    st.markdown(
        """
        <div class="footer">
            Dashboard F1 • Architecture Medallion (Azure Data Lake + dbt + DuckDB + Jolpica API) • Réalisé avec Streamlit
        </div>
        """,
        unsafe_allow_html=True,
    )

    # =========================================================================
    # AGENT IA F1 (BULLE FLOTTANTE EN BAS À DROITE)
    # =========================================================================
    render_f1_chat_widget(
        data_dict=data_dict,
        season_hint=current_season,
        sources_info=sources_info,
    )

except Exception as error:
    st.error("Impossible de charger les données du tableau de bord F1.")

    with st.expander("Afficher le détail de l'erreur"):
        st.exception(error)

    st.info(
        """
        Vérifiez les éléments suivants :

        1. la variable `AZURE_STORAGE_CONNECTION_STRING` est définie dans `.streamlit/secrets.toml` ou dans les variables d'environnement ;
        2. la fonction Azure (`function_app.py`) a alimenté le conteneur `bronze` ;
        3. `dbt build` a généré les tables dans le conteneur `gold` ;
        4. l'accès réseau vers Azure / l'API Jolpica est disponible.
        """
    )
