SELECT id_pilote, nom_pilote, 'silver_drivers' AS source_model
FROM {{ ref('silver_drivers') }}
WHERE nom_pilote <> upper(nom_pilote)

UNION ALL

SELECT id_pilote, nom_pilote, 'silver_driver_standings' AS source_model
FROM {{ ref('silver_driver_standings') }}
WHERE nom_pilote <> upper(nom_pilote)

UNION ALL

SELECT id_pilote, nom_pilote, 'silver_race_results' AS source_model
FROM {{ ref('silver_race_results') }}
WHERE nom_pilote <> upper(nom_pilote)
