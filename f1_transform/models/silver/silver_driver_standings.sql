{{ config(
    materialized='external',
    location='azure://silver/standings/silver_driver_standings.parquet'
) }}

WITH source_data AS (
    SELECT *
    FROM {{ source('bronze_sources', 'driver_standings_latest') }}
)

SELECT
    TRY_CAST(season AS INTEGER) AS saison,
    TRY_CAST(round AS INTEGER) AS manche,
    TRY_CAST(position AS INTEGER) AS position,
    CAST(positionText AS VARCHAR) AS position_texte,
    COALESCE(TRY_CAST(points AS DOUBLE), 0.0) AS points,
    COALESCE(TRY_CAST(wins AS INTEGER), 0) AS victoires,
    CAST(driverId AS VARCHAR) AS id_pilote,
    TRY_CAST(permanentNumber AS INTEGER) AS numero_pilote,
    CAST(code AS VARCHAR) AS acronyme,
    CAST(givenName AS VARCHAR) AS prenom,
    UPPER(CAST(familyName AS VARCHAR)) AS nom_pilote,
    TRY_CAST(dateOfBirth AS DATE) AS date_naissance,
    CAST(nationality AS VARCHAR) AS nationalite,
    CAST(constructorId AS VARCHAR) AS id_constructeur,
    CAST(constructorName AS VARCHAR) AS ecurie,
    CAST(constructorNationality AS VARCHAR) AS nationalite_ecurie
FROM source_data
WHERE driverId IS NOT NULL

