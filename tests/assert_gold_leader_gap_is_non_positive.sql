SELECT id_pilote AS identifiant, points, ecart_leader, 'gold_driver_standings' AS table_source
FROM {{ ref('gold_driver_standings') }}
WHERE ecart_leader > 0

UNION ALL

SELECT id_constructeur AS identifiant, points, ecart_leader, 'gold_constructor_standings' AS table_source
FROM {{ ref('gold_constructor_standings') }}
WHERE ecart_leader > 0

