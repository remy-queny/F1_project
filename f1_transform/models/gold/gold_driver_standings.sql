{{ config(
    materialized='external',
    location='azure://gold/standings/gold_driver_standings.parquet'
) }}

WITH standings AS (
    SELECT *
    FROM {{ ref('silver_driver_standings') }}
),

results_stats AS (
    SELECT
        id_pilote,
        COUNT(*) AS courses_disputees,
        SUM(CASE WHEN position_arrivee <= 3 THEN 1 ELSE 0 END) AS podiums,
        SUM(CASE WHEN points > 0 THEN 1 ELSE 0 END) AS top_10,
        SUM(CASE WHEN grille_depart = 1 THEN 1 ELSE 0 END) AS pole_positions,
        SUM(CASE WHEN rang_meilleur_tour = 1 THEN 1 ELSE 0 END) AS meilleurs_tours,
        ROUND(AVG(position_arrivee), 1) AS position_moyenne
    FROM {{ ref('silver_race_results') }}
    GROUP BY id_pilote
),

max_points AS (
    SELECT MAX(points) AS leader_points
    FROM standings
)

SELECT
    s.saison,
    s.manche,
    s.position,
    s.id_pilote,
    s.numero_pilote,
    s.acronyme,
    s.prenom,
    s.nom_pilote,
    s.prenom || ' ' || s.nom_pilote AS nom_complet,
    s.nationalite,
    s.ecurie,
    s.points,
    ROUND(s.points - m.leader_points, 1) AS ecart_leader,
    s.victoires,
    COALESCE(r.podiums, 0) AS podiums,
    COALESCE(r.pole_positions, 0) AS pole_positions,
    COALESCE(r.meilleurs_tours, 0) AS meilleurs_tours,
    COALESCE(r.top_10, 0) AS courses_dans_les_points,
    COALESCE(r.courses_disputees, 0) AS courses_disputees,
    r.position_moyenne
FROM standings s
CROSS JOIN max_points m
LEFT JOIN results_stats r ON s.id_pilote = r.id_pilote
ORDER BY s.position ASC NULLS LAST, s.points DESC

