SELECT *
FROM {{ ref('gold_drivers_by_country') }}
WHERE nombre_de_pilotes <= 0
