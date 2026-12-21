{{ config(
    materialized='external',
    location='azure://gold/standings/gold_constructor_standings.parquet'
) }}

WITH standings AS (
    SELECT *
    FROM {{ ref('silver_constructor_standings') }}
),

results_stats AS (
    SELECT
        id_constructeur,
        SUM(CASE WHEN position_arrivee <= 3 THEN 1 ELSE 0 END) AS podiums,
        SUM(CASE WHEN grille_depart = 1 THEN 1 ELSE 0 END) AS pole_positions,
        SUM(CASE WHEN rang_meilleur_tour = 1 THEN 1 ELSE 0 END) AS meilleurs_tours,
        MIN(position_arrivee) AS meilleure_position,
        COUNT(DISTINCT id_pilote) AS nb_pilotes
    FROM {{ ref('silver_race_results') }}
    GROUP BY id_constructeur
),

totals AS (
    SELECT
        MAX(points) AS leader_points,
        NULLIF(SUM(points), 0) AS total_season_points
    FROM standings
)

SELECT
    s.saison,
    s.manche,
    s.position,
    s.id_constructeur,
    s.ecurie,
    s.nationalite_ecurie,
    s.points,
    ROUND(s.points - t.leader_points, 1) AS ecart_leader,
    ROUND(COALESCE(s.points * 100.0 / t.total_season_points, 0.0), 1) AS part_points_pct,
    s.victoires,
    COALESCE(r.podiums, 0) AS podiums,
    COALESCE(r.pole_positions, 0) AS pole_positions,
    COALESCE(r.meilleurs_tours, 0) AS meilleurs_tours,
    r.meilleure_position,
    COALESCE(r.nb_pilotes, 0) AS nb_pilotes
FROM standings s
CROSS JOIN totals t
LEFT JOIN results_stats r ON s.id_constructeur = r.id_constructeur
ORDER BY s.position ASC NULLS LAST, s.points DESC
