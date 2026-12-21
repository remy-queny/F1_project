{{ config(
    materialized='external',
    location='azure://silver/results/silver_race_results.parquet'
) }}

WITH source_data AS (
    SELECT *
    FROM {{ source('bronze_sources', 'race_results_latest') }}
)

SELECT
    TRY_CAST(season AS INTEGER) AS saison,
    TRY_CAST(round AS INTEGER) AS manche,
    CAST(raceName AS VARCHAR) AS nom_grand_prix,
    TRY_CAST(raceDate AS DATE) AS date_course,
    CAST(circuitId AS VARCHAR) AS id_circuit,
    CAST(circuitName AS VARCHAR) AS nom_circuit,
    CAST(country AS VARCHAR) AS pays,
    CAST(driverId AS VARCHAR) AS id_pilote,
    CAST(driverCode AS VARCHAR) AS acronyme,
    CAST(givenName AS VARCHAR) AS prenom,
    UPPER(CAST(familyName AS VARCHAR)) AS nom_pilote,
    CAST(driverNationality AS VARCHAR) AS nationalite_pilote,
    CAST(constructorId AS VARCHAR) AS id_constructeur,
    CAST(constructorName AS VARCHAR) AS ecurie,
    TRY_CAST(number AS INTEGER) AS numero_voiture,
    TRY_CAST(grid AS INTEGER) AS grille_depart,
    TRY_CAST(position AS INTEGER) AS position_arrivee,
    CAST(positionText AS VARCHAR) AS position_texte,
    COALESCE(TRY_CAST(points AS DOUBLE), 0.0) AS points,
    TRY_CAST(laps AS INTEGER) AS tours_completes,
    CAST(status AS VARCHAR) AS statut,
    CAST(raceTime AS VARCHAR) AS temps_course,
    TRY_CAST(fastestLapRank AS INTEGER) AS rang_meilleur_tour,
    TRY_CAST(fastestLapNumber AS INTEGER) AS tour_meilleur_tour,
    CAST(fastestLapTime AS VARCHAR) AS temps_meilleur_tour,
    TRY_CAST(fastestLapSpeed AS DOUBLE) AS vitesse_meilleur_tour
FROM source_data
WHERE round IS NOT NULL AND driverId IS NOT NULL

