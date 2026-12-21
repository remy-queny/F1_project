{{ config(
    materialized='external',
    location='azure://silver/standings/silver_constructor_standings.parquet'
) }}

WITH source_data AS (
    SELECT *
    FROM {{ source('bronze_sources', 'constructor_standings_latest') }}
)

SELECT
    TRY_CAST(season AS INTEGER) AS saison,
    TRY_CAST(round AS INTEGER) AS manche,
    TRY_CAST(position AS INTEGER) AS position,
    CAST(positionText AS VARCHAR) AS position_texte,
    COALESCE(TRY_CAST(points AS DOUBLE), 0.0) AS points,
    COALESCE(TRY_CAST(wins AS INTEGER), 0) AS victoires,
    CAST(constructorId AS VARCHAR) AS id_constructeur,
    CAST(constructorName AS VARCHAR) AS ecurie,
    CAST(constructorNationality AS VARCHAR) AS nationalite_ecurie,
    CAST(url AS VARCHAR) AS url_ecurie
FROM source_data
WHERE constructorId IS NOT NULL

