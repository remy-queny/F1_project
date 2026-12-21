{{ config(
    materialized='external',
    location='azure://gold/results/gold_race_results_detail.parquet'
) }}

WITH results AS (
    SELECT *
    FROM {{ ref('silver_race_results') }}
)

SELECT
    saison,
    manche,
    nom_grand_prix,
    date_course,
    nom_circuit,
    pays,
    position_arrivee,
    position_texte,
    numero_voiture,
    id_pilote,
    acronyme,
    prenom,
    nom_pilote,
    prenom || ' ' || nom_pilote AS nom_complet,
    nationalite_pilote,
    id_constructeur,
    ecurie,
    grille_depart,
    CASE
        WHEN grille_depart > 0 AND position_arrivee IS NOT NULL
        THEN grille_depart - position_arrivee
        ELSE 0
    END AS gain_positions,
    tours_completes,
    temps_course,
    statut,
    CASE
        WHEN statut = 'Finished' OR statut LIKE '+%' THEN 'Classé'
        ELSE 'Abandon / Non classé'
    END AS categorie_statut,
    points,
    rang_meilleur_tour,
    tour_meilleur_tour,
    temps_meilleur_tour,
    vitesse_meilleur_tour
FROM results
ORDER BY manche ASC, position_arrivee ASC NULLS LAST

