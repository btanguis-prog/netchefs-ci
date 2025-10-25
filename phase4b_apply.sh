set -euo pipefail
cd ~/Projects/netchefs-ci

docker compose exec -T db psql -U netchefs -d netchefs -v ON_ERROR_STOP=1 -c "alter table ingredients add column if not exists base_unit text; alter table ingredients add column if not exists unit_cost_cents integer;"

python - <<'PY'
import pathlib, textwrap
root=pathlib.Path(".")

def w(p,s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(s).lstrip(), encoding="utf-8")

w(root/"netchefs/services/costing.py", """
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
""")

api_path = root/"netchefs/api/server.py"
api = api_path.read_text(encoding="utf-8")
if "/costs/recalc" not in api:
    api += """
class SetIngredientCostIn(BaseModel):
    name: str
    base_unit: str
    unit_cost_cents: int

@app.post("/ingredients/set-cost")
def set_ingredient_cost(payload: SetIngredientCostIn, db: Session = Depends(get_db)):
    name_norm = payload.name.strip().lower()
    ing = db.query(models.Ingredient).filter(models.Ingredient.name==name_norm).one_or_none()
    if not ing:
        ing = models.Ingredient(name=name_norm)
    ing.base_unit = payload.base_unit.strip().lower()
    ing.unit_cost_cents = int(payload.unit_cost_cents)
    db.add(ing); db.commit(); db.refresh(ing)
    return {"id": ing.id, "name": ing.name, "base_unit": ing.base_unit, "unit_cost_cents": ing.unit_cost_cents}

class RecalcReq(BaseModel):
    recipe_id: int | None = None
    servings: float | None = None

from ..services.costing import compute_recipe_cost_cents

@app.post("/costs/recalc")
def recalc_costs(payload: RecalcReq, db: Session = Depends(get_db)):
    if payload.recipe_id:
        cps = compute_recipe_cost_cents(db, payload.recipe_id, override_servings=payload.servings)
        return {"recipe_id": payload.recipe_id, "cost_per_serving_cents": cps}
    updated = 0
    for r in db.query(models.Recipe).all():
        cps = compute_recipe_cost_cents(db, r.id, override_servings=None)
        if cps is not None:
            updated += 1
    return {"updated": updated}
"""
    api_path.write_text(api, encoding="utf-8")

cli_path = root/"netchefs/cli.py"
cli = cli_path.read_text(encoding="utf-8")
if "set_ingredient_cost" not in cli:
    cli += """
from .services.costing import compute_recipe_cost_cents

@app.command()
def set_ingredient_cost(name: str, base_unit: str, unit_cost_cents: int):
    with SessionLocal() as db:
        nm = name.strip().lower()
        ing = db.query(models.Ingredient).filter(models.Ingredient.name==nm).one_or_none()
        if not ing:
            ing = models.Ingredient(name=nm)
        ing.base_unit = base_unit.strip().lower()
        ing.unit_cost_cents = int(unit_cost_cents)
        db.add(ing); db.commit(); db.refresh(ing)
        typer.echo(f"ingredient {ing.name} base_unit={ing.base_unit} unit_cost_cents={ing.unit_cost_cents}")

@app.command()
def recalc_cost(recipe_id: int, servings: float = typer.Option(None)):
    with SessionLocal() as db:
        cps = compute_recipe_cost_cents(db, recipe_id, override_servings=servings)
        typer.echo(f"recipe_id={recipe_id} cost_per_serving_cents={cps}")

@app.command()
def recalc_cost_all():
    with SessionLocal() as db:
        n=0
        for r in db.query(models.Recipe).all():
            cps = compute_recipe_cost_cents(db, r.id)
            if cps is not None: n+=1
        typer.echo(f"updated {n} recipes")
"""
    cli_path.write_text(cli, encoding="utf-8")

print("Phase 4b applied")
PY
