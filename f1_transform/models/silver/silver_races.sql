{{ config(
    materialized='external',
    location='azure://silver/races/silver_races.parquet'
) }}

WITH source_data AS (
    SELECT *
    FROM {{ source('bronze_sources', 'races_latest') }}
)

SELECT
    TRY_CAST(season AS INTEGER) AS saison,
    TRY_CAST(round AS INTEGER) AS manche,
    CAST(raceName AS VARCHAR) AS nom_grand_prix,
    TRY_CAST(date AS DATE) AS date_course,
    CAST(time AS VARCHAR) AS heure_utc,
    CAST(circuitId AS VARCHAR) AS id_circuit,
    CAST(circuitName AS VARCHAR) AS nom_circuit,
    CAST(locality AS VARCHAR) AS ville,
    CAST(country AS VARCHAR) AS pays,
    TRY_CAST(lat AS DOUBLE) AS latitude,
    TRY_CAST(long AS DOUBLE) AS longitude,
    CAST(url AS VARCHAR) AS url_course
FROM source_data
WHERE round IS NOT NULL

