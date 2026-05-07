"""Detect potential model merges (multiple source models -> one target model)."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from odoo_shift.core.models import DatabaseSnapshot

logger = logging.getLogger(__name__)


@dataclass
class MergeCandidate:
    """A potential model merge."""

    source_models: list[str]
    target_model: str
    confidence: float
    field_overlap_scores: dict[str, float]  # source_model -> overlap ratio


class MergeDetector:
    """Détecte les fusions de modèles (plusieurs sources -> une cible)."""

    def __init__(self, min_overlap: float = 0.50) -> None:
        self.min_overlap = min_overlap

    def detect_merges(
        self,
        removed_models: list[str],
        added_models: list[str],
        source: "DatabaseSnapshot",
        target: "DatabaseSnapshot",
        already_renamed: set[str] = None, # Pour éviter les conflits avec RenameDetector
    ) -> list[MergeCandidate]:
        """Détecte les fusions potentielles parmi les modèles restants."""
        if not removed_models or not added_models:
            return []

        candidates: list[MergeCandidate] = []
        renamed = already_renamed or set()

        for new_name in added_models:
            if new_name in renamed: continue
            
            tgt_model = target.models.get(new_name)
            if not tgt_model or not tgt_model.fields: continue
            
            tgt_fields = tgt_model.fields
            overlapping_sources: dict[str, float] = {}
            total_matched_fields: set[str] = set()

            for old_name in removed_models:
                if old_name in renamed: continue
                
                src_model = source.models.get(old_name)
                if not src_model or not src_model.fields: continue
                
                # Calcul de l'overlap technique (Nom + Type identique)
                src_fields = src_model.fields
                common_fields = [
                    fname for fname in (set(src_fields.keys()) & set(tgt_fields.keys()))
                    if src_fields[fname].ttype == tgt_fields[fname].ttype
                ]
                
                overlap = len(common_fields) / len(src_fields)
                
                if overlap >= self.min_overlap:
                    overlapping_sources[old_name] = overlap
                    total_matched_fields.update(common_fields)

            # Une fusion nécessite au moins 2 sources
            if len(overlapping_sources) >= 2:
                # La confiance est renforcée si les sources couvrent bien la cible
                coverage_ratio = len(total_matched_fields) / len(tgt_fields)
                avg_overlap = sum(overlapping_sources.values()) / len(overlapping_sources)
                
                # Confiance finale pondérée entre l'overlap source et la couverture cible
                final_confidence = (avg_overlap + coverage_ratio) / 2

                candidates.append(MergeCandidate(
                    source_models=sorted(overlapping_sources.keys()),
                    target_model=new_name,
                    confidence=final_confidence,
                    field_overlap_scores=overlapping_sources,
                ))
                
                logger.info(
                    "Detected potential merge: %s -> %s (conf: %.2f, coverage: %.2f)",
                    list(overlapping_sources.keys()), new_name, final_confidence, coverage_ratio
                )

        return candidates

