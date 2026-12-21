{{ config(
    materialized='external',
    location='azure://gold/races/gold_season_races.parquet'
) }}

WITH races AS (
    SELECT *
    FROM {{ ref('silver_races') }}
),

results AS (
    SELECT *
    FROM {{ ref('silver_race_results') }}
),

race_summary AS (
    SELECT
        manche,
        COUNT(*) AS nb_partants,
        MAX(CASE WHEN position_arrivee = 1 THEN prenom || ' ' || nom_pilote END) AS vainqueur,
        MAX(CASE WHEN position_arrivee = 1 THEN ecurie END) AS ecurie_vainqueur,
        MAX(CASE WHEN position_arrivee = 1 THEN temps_course END) AS temps_vainqueur,
        MAX(CASE WHEN position_arrivee = 2 THEN prenom || ' ' || nom_pilote END) AS deuxieme,
        MAX(CASE WHEN position_arrivee = 3 THEN prenom || ' ' || nom_pilote END) AS troisieme,
        MAX(CASE WHEN grille_depart = 1 THEN prenom || ' ' || nom_pilote END) AS pole_position,
        MAX(CASE WHEN rang_meilleur_tour = 1 THEN prenom || ' ' || nom_pilote END) AS meilleur_tour_pilote,
        MAX(CASE WHEN rang_meilleur_tour = 1 THEN temps_meilleur_tour END) AS temps_meilleur_tour,
        MAX(tours_completes) AS tours_course
    FROM results
    GROUP BY manche
)

SELECT
    r.saison,
    r.manche,
    r.nom_grand_prix,
    r.date_course,
    r.heure_utc,
    r.nom_circuit,
    r.ville,
    r.pays,
    r.latitude,
    r.longitude,
    CASE
        WHEN s.nb_partants IS NOT NULL AND s.nb_partants > 0 THEN 'Terminée'
        ELSE 'À venir'
    END AS statut_course,
    s.vainqueur,
    s.ecurie_vainqueur,
    s.temps_vainqueur,
    s.deuxieme,
    s.troisieme,
    s.pole_position,
    s.meilleur_tour_pilote,
    s.temps_meilleur_tour,
    s.tours_course
FROM races r
LEFT JOIN race_summary s ON r.manche = s.manche
ORDER BY r.manche ASC

