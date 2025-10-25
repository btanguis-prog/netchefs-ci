set -euo pipefail
cd ~/Projects/netchefs-ci
python - <<'PY'
import pathlib, textwrap
root=pathlib.Path(".")

def w(p,s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(s).lstrip(), encoding="utf-8")

w(root/"netchefs/services/mealplan.py", """
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from ..db import models

@dataclass
class MealPlanRequest:
    days: int = 5
    meals_per_day: int = 3
    include_tag: Optional[str] = None
    exclude_tag: Optional[str] = None
    cuisine: Optional[str] = None
    technique: Optional[str] = None
    max_cost_cents: Optional[int] = None

def query_recipes(db: Session, req: MealPlanRequest):
    q = db.query(models.Recipe)
    if req.cuisine:
        q = q.filter(models.Recipe.cuisine == req.cuisine)
    if req.include_tag:
        q = q.join(models.RecipeDietaryTag, models.DietaryTag).filter(models.DietaryTag.name == req.include_tag)
    if req.exclude_tag:
        sub = db.query(models.RecipeDietaryTag.recipe_id).join(models.DietaryTag).filter(models.DietaryTag.name == req.exclude_tag).subquery()
        q = q.filter(~models.Recipe.id.in_(select(sub.c.recipe_id)))
    if req.technique:
        q = q.join(models.RecipeTechnique, models.Technique).filter(models.Technique.name == req.technique)
    if req.max_cost_cents is not None:
        q = q.filter((models.Recipe.cost_per_serving_cents.is_(None)) | (models.Recipe.cost_per_serving_cents <= req.max_cost_cents))
    q = q.order_by(models.Recipe.id.desc())
    return q.all()

def build_mealplan(db: Session, req: MealPlanRequest):
    pool = query_recipes(db, req)
    if not pool:
        return {"days": [], "note": "no recipes matched filters"}
    total_needed = req.days * req.meals_per_day
    out_days = []
    i = 0
    for d in range(req.days):
        day = []
        for m in range(req.meals_per_day):
            r = pool[i % len(pool)]
            day.append({"recipe_id": r.id, "title": r.title})
            i += 1
        out_days.append({"day": d+1, "meals": day})
    return {"days": out_days, "total_recipes_used": min(total_needed, len(pool))}
""")

api_path = root/"netchefs/api/server.py"
api = api_path.read_text(encoding="utf-8")
if "class MealPlanRequestIn" not in api:
    api += """
from pydantic import BaseModel
from ..services.mealplan import MealPlanRequest, build_mealplan

class MealPlanRequestIn(BaseModel):
    days: int = 5
    meals_per_day: int = 3
    include_tag: str | None = None
    exclude_tag: str | None = None
    cuisine: str | None = None
    technique: str | None = None
    max_cost_cents: int | None = None

@app.post("/mealplans")
def create_mealplan(payload: MealPlanRequestIn, db: Session = Depends(get_db)):
    req = MealPlanRequest(
        days=payload.days,
        meals_per_day=payload.meals_per_day,
        include_tag=payload.include_tag,
        exclude_tag=payload.exclude_tag,
        cuisine=payload.cuisine,
        technique=payload.technique,
        max_cost_cents=payload.max_cost_cents,
    )
    return build_mealplan(db, req)
"""
    api_path.write_text(api, encoding="utf-8")

cli_path = root/"netchefs/cli.py"
cli = cli_path.read_text(encoding="utf-8")
if "gen_mealplan" not in cli:
    cli += """
from .services.mealplan import MealPlanRequest, build_mealplan

@app.command()
def gen_mealplan(days: int = 5, meals_per_day: int = 3, include_tag: str = typer.Option(None), exclude_tag: str = typer.Option(None), cuisine: str = typer.Option(None), technique: str = typer.Option(None), max_cost_cents: int = typer.Option(None)):
    with SessionLocal() as db:
        req = MealPlanRequest(days=days, meals_per_day=meals_per_day, include_tag=include_tag, exclude_tag=exclude_tag, cuisine=cuisine, technique=technique, max_cost_cents=max_cost_cents)
        plan = build_mealplan(db, req)
        import json
        typer.echo(json.dumps(plan, indent=2))
"""
    cli_path.write_text(cli, encoding="utf-8")

print("Phase 4 applied")
PY
