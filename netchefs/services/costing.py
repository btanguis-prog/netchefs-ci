from __future__ import annotations
from typing import Optional
from sqlalchemy.orm import Session
from ..db import models

_UNIT_TO_GRAMS = {"mg": 0.001, "g": 1.0, "kg": 1000.0}
_UNIT_TO_ML = {"ml": 1.0, "l": 1000.0}
_EACH = {"each": 1.0, "ea": 1.0, "unit": 1.0}

def _to_base_qty(unit: Optional[str], qty: Optional[float], base_unit: Optional[str]) -> Optional[float]:
    if qty is None or base_unit is None: return None
    u = (unit or "").strip().lower()
    bu = base_unit.strip().lower()
    if bu in _UNIT_TO_GRAMS:
        if u in _UNIT_TO_GRAMS: return qty * (_UNIT_TO_GRAMS[u] / _UNIT_TO_GRAMS[bu])
        return None
    if bu in _UNIT_TO_ML:
        if u in _UNIT_TO_ML: return qty * (_UNIT_TO_ML[u] / _UNIT_TO_ML[bu])
        return None
    if bu in _EACH:
        if u in _EACH: return qty
        # if unit not provided, assume each
        if u == "": return qty
        return None
    return None

def compute_recipe_cost_cents(db: Session, recipe_id: int, override_servings: Optional[float] = None) -> Optional[int]:
    r = db.query(models.Recipe).get(recipe_id)
    if not r: return None
    total_cents = 0.0
    for ri in r.ingredients:
        ing = ri.ingredient
        if not ing or ing.unit_cost_cents is None or not ing.base_unit: 
            continue
        q_base = _to_base_qty(ri.unit, ri.quantity, ing.base_unit)
        if q_base is None: 
            continue
        total_cents += float(ing.unit_cost_cents) * float(q_base)
    servings = None
    if override_servings is not None:
        servings = float(override_servings)
    elif r.yield_quantity:
        try:
            servings = float(r.yield_quantity)
        except Exception:
            servings = None
    if servings and servings > 0:
        cps = int(round(total_cents / servings))
    else:
        cps = int(round(total_cents))
    r.cost_per_serving_cents = cps
    db.add(r); db.commit(); db.refresh(r)
    return cps
