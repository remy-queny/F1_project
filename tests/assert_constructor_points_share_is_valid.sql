SELECT id_constructeur, ecurie, part_points_pct
FROM {{ ref('gold_constructor_standings') }}
WHERE part_points_pct < 0 OR part_points_pct > 100

