"""Heuristic rename detection using multi-signal scoring."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from odoo_shift.core.enums import ChangeType, MatchConfidence, Severity
from odoo_shift.core.models import (
    DatabaseSnapshot,
    FieldChange,
    ModelChange,
    OdooFieldInfo,
)
from odoo_shift.config.settings import AnalysisWeights
from odoo_shift.utils.text_similarity import model_name_similarity, xmlid_similarity
from odoo_shift.utils.scoring import weighted_score

logger = logging.getLogger(__name__)

# Fields present in almost every Odoo model — they provide no discriminative
# signal when comparing two models for structural similarity.
_UNIVERSAL_FIELDS = frozenset({
    "id", "create_uid", "create_date", "write_uid", "write_date",
    "__last_update", "display_name", "name", "active", "sequence",
    "company_id", "message_ids", "message_follower_ids",
    "message_partner_ids", "message_main_attachment_id",
    "activity_ids", "activity_state", "activity_user_id",
    "activity_type_id", "activity_date_deadline",
    "website_message_ids",
})


@dataclass
class RenameCandidate:
    """A potential rename match with scoring breakdown."""

    old_name: str
    new_name: str
    total_score: float
    name_score: float = 0.0
    ttype_score: float = 0.0
    relation_score: float = 0.0
    xmlid_score: float = 0.0
    attributes_score: float = 0.0


class RenameDetector:
    """Detects potential field and model renames using heuristic scoring.

    Scoring signals (configurable weights):
    - Name similarity (Jaro-Winkler): 0.30
    - Same ttype / structural overlap: 0.25
    - Same relation target: 0.15
    - XML ID similarity: 0.20
    - Same attributes (required/stored/index): 0.10

    Confidence levels (facilitates human review):
    - >= 0.85 = HIGH confidence (very likely, auto-accept)
    - 0.70-0.85 = MEDIUM confidence (probable, review recommended)
    - 0.50-0.70 = LOW confidence (uncertain, review mandatory)
    - < 0.50 = filtered out (not emitted)

    Ambiguity detection: if the gap between the best and second-best
    candidate for the same field is < 0.05, confidence is downgraded
    by one level (HIGH→MEDIUM, MEDIUM→LOW).
    """

    def __init__(
        self,
        weights: AnalysisWeights | None = None,
        high_threshold: float = 0.85,
        rename_threshold: float = 0.70,
        confirm_threshold: float = 0.50,
    ) -> None:
        self.weights = weights or AnalysisWeights()
        self.high_threshold = high_threshold
        self.rename_threshold = rename_threshold
        self.confirm_threshold = confirm_threshold

    def _classify_confidence(
        self, score: float, is_ambiguous: bool = False
    ) -> MatchConfidence:
        """Classify a score into a confidence level.

        Thresholds:
          >= 0.85 → HIGH (very likely, no review needed)
          >= 0.70 → MEDIUM (probable, review recommended)
          >= 0.50 → LOW (uncertain, review mandatory)

        Ambiguity (competitor within 0.05) downgrades by one level:
          HIGH → MEDIUM, MEDIUM → LOW.
        """
        if score >= self.high_threshold:
            confidence = MatchConfidence.HIGH
        elif score >= self.rename_threshold:
            confidence = MatchConfidence.MEDIUM
        else:
            confidence = MatchConfidence.LOW

        if is_ambiguous:
            if confidence == MatchConfidence.HIGH:
                confidence = MatchConfidence.MEDIUM
            elif confidence == MatchConfidence.MEDIUM:
                confidence = MatchConfidence.LOW

        return confidence

    # ──────────────────────────────────────────────
    # Model renames
    # ──────────────────────────────────────────────

    def detect_model_renames(
        self,
        removed_models: list[str],
        added_models: list[str],
        source: DatabaseSnapshot,
        target: DatabaseSnapshot,
    ) -> list[ModelChange]:
        """Detect potential model renames using greedy matching."""
        if not removed_models or not added_models:
            return []

        candidates: list[RenameCandidate] = []
        for old_name in removed_models:
            for new_name in added_models:
                score = self._score_model_match(old_name, new_name, source, target)
                if score.total_score >= self.confirm_threshold:
                    candidates.append(score)

        candidates.sort(key=lambda x: x.total_score, reverse=True)

        results: list[ModelChange] = []
        used_old: set[str] = set()
        used_new: set[str] = set()

        for cand in candidates:
            if cand.old_name in used_old or cand.new_name in used_new:
                continue

            confidence = self._classify_confidence(cand.total_score)

            old_m = source.models.get(cand.old_name)
            new_m = target.models.get(cand.new_name)

            results.append(ModelChange(
                model=cand.new_name,
                change_type=ChangeType.RENAMED,
                severity=Severity.WARNING,
                confidence=confidence,
                old_name=cand.old_name,
                new_name=cand.new_name,
                rename_score=cand.total_score,
                old_table=old_m.table_name if old_m else None,
                new_table=new_m.table_name if new_m else None,
                details=(
                    f"[{confidence.value.upper()}] Score: {cand.total_score:.3f} "
                    f"(name={cand.name_score:.2f}, struct={cand.ttype_score:.2f}, "
                    f"rel={cand.relation_score:.2f}, xid={cand.xmlid_score:.2f})"
                ),
            ))
            used_old.add(cand.old_name)
            used_new.add(cand.new_name)

        return results

    # ──────────────────────────────────────────────
    # Field renames
    # ──────────────────────────────────────────────

    def detect_field_renames(
        self,
        model: str,
        removed_fields: dict[str, OdooFieldInfo],
        added_fields: dict[str, OdooFieldInfo],
    ) -> list[FieldChange]:
        """Detect potential field renames within a model using greedy matching.

        Robustness measures for fields (where ambiguity is high):
        1. Hard filter: ttype must match (done in _score_field_match).
        2. All N×M pairs scored, sorted by descending score.
        3. Exclusive assignment: each old/new field used at most once.
        4. Ambiguity detection: if the best candidate for a field has a score
           within 0.05 of the second-best (for the same old field), the match
           is downgraded to MEDIUM confidence regardless of absolute score.
           This prevents false matches when multiple fields look similar
           (e.g. several boolean fields with generic names).
        """
        if not removed_fields or not added_fields:
            return []

        # 1. Compute all scores (N × M matrix)
        candidates: list[RenameCandidate] = []
        for old_name, old_field in removed_fields.items():
            for new_name, new_field in added_fields.items():
                score = self._score_field_match(old_name, new_name, old_field, new_field)
                if score.total_score >= self.confirm_threshold:
                    candidates.append(score)

        # 2. Sort by score descending (best matches first)
        candidates.sort(key=lambda x: x.total_score, reverse=True)

        # 3. Build "best competitor" map for ambiguity detection
        # For each old_name, track the top-2 scores to detect close calls
        best_by_old: dict[str, list[float]] = {}
        for cand in candidates:
            scores_list = best_by_old.setdefault(cand.old_name, [])
            if len(scores_list) < 2:
                scores_list.append(cand.total_score)

        # Same for new_name (multiple old fields competing for same new)
        best_by_new: dict[str, list[float]] = {}
        for cand in candidates:
            scores_list = best_by_new.setdefault(cand.new_name, [])
            if len(scores_list) < 2:
                scores_list.append(cand.total_score)

        # 4. Greedy exclusive assignment
        results: list[FieldChange] = []
        used_old: set[str] = set()
        used_new: set[str] = set()

        for cand in candidates:
            if cand.old_name in used_old or cand.new_name in used_new:
                continue

            # Ambiguity check: if the 2nd-best score for the same old_name
            # (or same new_name) is within 0.05 of the best, downgrade
            AMBIGUITY_MARGIN = 0.05
            old_scores = best_by_old.get(cand.old_name, [])
            new_scores = best_by_new.get(cand.new_name, [])

            is_ambiguous = False
            if len(old_scores) >= 2 and (old_scores[0] - old_scores[1]) < AMBIGUITY_MARGIN:
                is_ambiguous = True
            if len(new_scores) >= 2 and (new_scores[0] - new_scores[1]) < AMBIGUITY_MARGIN:
                is_ambiguous = True

            confidence = self._classify_confidence(cand.total_score, is_ambiguous)

            results.append(FieldChange(
                model=model,
                field_name=cand.new_name,
                change_type=ChangeType.RENAMED,
                severity=Severity.WARNING,
                confidence=confidence,
                old_name=cand.old_name,
                new_name=cand.new_name,
                rename_score=cand.total_score,
                source_field=removed_fields[cand.old_name],
                target_field=added_fields[cand.new_name],
                details=(
                    f"[{confidence.value.upper()}] Score: {cand.total_score:.3f} "
                    f"(name={cand.name_score:.2f}, rel={cand.relation_score:.2f}, "
                    f"attrs={cand.attributes_score:.2f})"
                    + (" [AMBIGUOUS]" if is_ambiguous else "")
                ),
            ))

            used_old.add(cand.old_name)
            used_new.add(cand.new_name)

            logger.info(
                "Detected field rename in %s: %s -> %s (score: %.3f%s)",
                model, cand.old_name, cand.new_name, cand.total_score,
                " [ambiguous]" if is_ambiguous else "",
            )

        return results

    # ──────────────────────────────────────────────
    # Scoring functions
    # ──────────────────────────────────────────────

    def _score_model_match(
        self,
        old_name: str,
        new_name: str,
        source: DatabaseSnapshot,
        target: DatabaseSnapshot,
    ) -> RenameCandidate:
        """Score how likely old_name was renamed to new_name.

        Key robustness measures:
        - Excludes universal Odoo fields (name, active, company_id, etc.)
          from structural comparison to avoid false positives.
        - Only counts a field as a structural match if BOTH its name AND
          ttype match between source and target.
        - Uses Jaccard-like ratio (intersection / union) for field overlap
          instead of just intersection / max, which penalizes size mismatches.
        """
        w = self.weights
        src_m = source.models.get(old_name)
        tgt_m = target.models.get(new_name)

        if not src_m or not tgt_m:
            return RenameCandidate(old_name, new_name, 0.0)

        # 1. Name similarity (token-aware, handles acronyms)
        name_sim = model_name_similarity(old_name, new_name)

        # 2. Structural field overlap (excluding universal fields)
        src_fields = {
            k: v for k, v in src_m.fields.items()
            if k not in _UNIVERSAL_FIELDS
        }
        tgt_fields = {
            k: v for k, v in tgt_m.fields.items()
            if k not in _UNIVERSAL_FIELDS
        }

        # Fields with same name AND same ttype = true structural match
        common_names = set(src_fields.keys()) & set(tgt_fields.keys())
        matched_fields = sum(
            1 for f in common_names
            if src_fields[f].ttype == tgt_fields[f].ttype
        )

        # Jaccard-style: matched / union (not just max)
        union_size = len(set(src_fields.keys()) | set(tgt_fields.keys()))
        field_score = matched_fields / max(union_size, 1)

        # 3. Relation target consistency (among matched relational fields)
        rel_fields = [
            f for f in common_names
            if src_fields[f].ttype == tgt_fields[f].ttype
            and (src_fields[f].relation or tgt_fields[f].relation)
        ]
        rel_score = 0.0
        if rel_fields:
            rel_score = sum(
                1 for f in rel_fields
                if src_fields[f].relation == tgt_fields[f].relation
            ) / len(rel_fields)

        # 4. Build weighted score
        scores = {"name": name_sim, "fields": field_score}
        active_weights = {"name": w.name_similarity, "fields": w.same_ttype}

        if rel_fields:
            scores["rel"] = rel_score
            active_weights["rel"] = w.same_relation

        # XML ID similarity (optional signal)
        xid_sim = 0.0
        if hasattr(src_m, "xmlids") and hasattr(tgt_m, "xmlids"):
            if src_m.xmlids and tgt_m.xmlids:
                xid_sim = max(
                    xmlid_similarity(s, t)
                    for s in src_m.xmlids
                    for t in tgt_m.xmlids
                )
                scores["xid"] = xid_sim
                active_weights["xid"] = w.xmlid_similarity

        total = weighted_score(scores, active_weights)

        return RenameCandidate(
            old_name=old_name,
            new_name=new_name,
            total_score=total,
            name_score=name_sim,
            ttype_score=field_score,
            relation_score=rel_score,
            xmlid_score=xid_sim,
        )

    def _score_field_match(
        self,
        old_name: str,
        new_name: str,
        f_old: OdooFieldInfo,
        f_new: OdooFieldInfo,
    ) -> RenameCandidate:
        """Score how likely a field was renamed.

        Critical rule: if the ttype differs, score is 0 (different field types
        cannot be the same field renamed).
        """
        w = self.weights

        # Hard filter: different ttype = not a rename
        if f_old.ttype != f_new.ttype:
            return RenameCandidate(old_name, new_name, 0.0)

        # Name similarity (token-aware, handles acronyms and underscores)
        name_sim = model_name_similarity(old_name, new_name)

        # Attributes match (required, stored, index)
        attr_score = sum([
            f_old.required == f_new.required,
            f_old.stored == f_new.stored,
            f_old.index == f_new.index,
        ]) / 3.0

        scores = {"name": name_sim, "ttype": 1.0, "attr": attr_score}
        active_weights = {
            "name": w.name_similarity,
            "ttype": w.same_ttype,
            "attr": w.same_attributes,
        }

        # Relation target match (for relational fields)
        if f_old.relation or f_new.relation:
            rel_sim = 1.0 if f_old.relation == f_new.relation else 0.0
            scores["rel"] = rel_sim
            active_weights["rel"] = w.same_relation

        total = weighted_score(scores, active_weights)

        return RenameCandidate(
            old_name=old_name,
            new_name=new_name,
            total_score=total,
            name_score=name_sim,
            ttype_score=1.0,
            relation_score=scores.get("rel", 0.0),
            attributes_score=attr_score,
        )
