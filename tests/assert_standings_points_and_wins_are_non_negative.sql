SELECT id_pilote AS identifiant, points, victoires, 'gold_driver_standings' AS table_source
FROM {{ ref('gold_driver_standings') }}
WHERE points < 0 OR victoires < 0 OR podiums < 0 OR pole_positions < 0

UNION ALL

SELECT id_constructeur AS identifiant, points, victoires, 'gold_constructor_standings' AS table_source
FROM {{ ref('gold_constructor_standings') }}
WHERE points < 0 OR victoires < 0 OR podiums < 0 OR pole_positions < 0

