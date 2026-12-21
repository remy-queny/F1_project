SELECT manche, id_pilote, grille_depart, position_arrivee, gain_positions, points, categorie_statut
FROM {{ ref('gold_race_results_detail') }}
WHERE points < 0
   OR (position_arrivee IS NOT NULL AND position_arrivee <= 0)
   OR (grille_depart > 0 AND position_arrivee IS NOT NULL AND gain_positions <> (grille_depart - position_arrivee))
   OR categorie_statut NOT IN ('Classé', 'Abandon / Non classé')

