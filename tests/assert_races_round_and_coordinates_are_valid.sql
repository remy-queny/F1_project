SELECT manche, nom_grand_prix, latitude, longitude, statut_course
FROM {{ ref('gold_season_races') }}
WHERE manche <= 0
   OR (latitude IS NOT NULL AND (latitude < -90 OR latitude > 90))
   OR (longitude IS NOT NULL AND (longitude < -180 OR longitude > 180))
   OR statut_course NOT IN ('Terminée', 'À venir')

