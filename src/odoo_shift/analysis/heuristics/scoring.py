"""Scoring utilities for heuristic matching."""

from __future__ import annotations

def weighted_score(scores: dict[str, float], weights: dict[str, float]) -> float:
    """
    Calcule un score pondéré à partir de signaux et de poids.
    
    Robustesse :
    - Les deux dictionnaires doivent partager les mêmes clés (ex: 'name', 'ttype').
    - Si une clé est présente dans 'weights' mais absente dans 'scores', le score est traité comme 0.0.
    - Les poids sont normalisés dynamiquement (leur somme est ramenée à 1.0) pour que l'absence 
      d'un critère ne pénalise pas injustement le score final.
    """
    # On ne considère que les clés présentes dans les poids
    # Cela permet d'ignorer des scores calculés mais non activés par la config
    active_keys = weights.keys()
    
    # Calcul de la somme des poids applicables pour la normalisation
    total_weight = sum(weights.values())
    
    if total_weight == 0:
        return 0.0

    # Calcul de la somme pondérée
    # Chaque score est multiplié par son poids relatif (poids / somme_totale)
    weighted_sum = sum(
        scores.get(key, 0.0) * (weights[key] / total_weight)
        for key in active_keys
    )

    return weighted_sum

# --- EXEMPLE D'UTILISATION ---
# weights = {"name": 0.3, "fields": 0.5, "xmlid": 0.2}
# scores  = {"name": 0.9, "fields": 0.8}  # XMLID manquant
# print(weighted_score(scores, weights)) 
# -> Ici, le calcul se fera sur (0.3+0.5) = 0.8 de poids total.



def confidence_label(score: float, high: float = 0.70, medium: float = 0.50) -> str:
    """Label de confiance avec une zone de doute pour la robustesse."""
    if score >= high:
        return "high"     # Automatisable
    if score >= medium:
        return "medium"   # Nécessite confirmation humaine
    if score >= 0.30:
        return "low"      # Probablement une coïncidence, mais à vérifier
    return "none"

