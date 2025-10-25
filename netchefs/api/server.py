from __future__ import annotations
from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..db.base import SessionLocal
from ..db import models
from ..services.mealplan import MealPlanRequest, build_mealplan

app = FastAPI(title="NetChefs API")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class RecipeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    cuisine: str | None = None
    total_time_min: int | None = None
    cost_per_serving_cents: int | None = None

class IngredientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category: str | None = None

class RecipeDetailOut(RecipeOut):
    ingredients: list[IngredientOut] = []
    instructions_text: str | None = None

class MealPlanRequestIn(BaseModel):
    days: int = 5
    meals_per_day: int = 3
    include_tag: str | None = None
    exclude_tag: str | None = None
    cuisine: str | None = None
    technique: str | None = None
    max_cost_cents: int | None = None

class SetIngredientCostIn(BaseModel):
    name: str
    base_unit: str
    unit_cost_cents: int

class RecalcReq(BaseModel):
    recipe_id: int | None = None
    servings: float | None = None

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/recipes", response_model=list[RecipeOut])
def list_recipes(limit: int = 20, offset: int = 0, tag: str | None = None, technique: str | None = None, db: Session = Depends(get_db)):
    qry = db.query(models.Recipe)
    if tag:
        qry = (qry
            .join(models.RecipeDietaryTag, models.RecipeDietaryTag.recipe_id == models.Recipe.id)
            .join(models.DietaryTag, models.DietaryTag.id == models.RecipeDietaryTag.dietary_tag_id)
            .filter(models.DietaryTag.name == tag)
        )
    if technique:
        qry = (qry
            .join(models.RecipeTechnique, models.RecipeTechnique.recipe_id == models.Recipe.id)
            .join(models.Technique, models.Technique.id == models.RecipeTechnique.technique_id)
            .filter(models.Technique.name == technique)
        )
    rows = (qry.order_by(models.Recipe.id.desc()).offset(offset).limit(limit).all())
    return [RecipeOut.model_validate(r) for r in rows]

@app.get("/recipes/{recipe_id}", response_model=RecipeDetailOut)
def get_recipe(recipe_id: int, db: Session = Depends(get_db)):
    r = db.query(models.Recipe).get(recipe_id)
    if not r:
        raise HTTPException(status_code=404, detail="not found")
    ings = [IngredientOut.model_validate(ri.ingredient) for ri in r.ingredients]
    return RecipeDetailOut(
        id=r.id,
        title=r.title,
        cuisine=r.cuisine,
        total_time_min=r.total_time_min,
        cost_per_serving_cents=r.cost_per_serving_cents,
        ingredients=ings,
        instructions_text=r.instructions_text,
    )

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

from ..services.costing import compute_recipe_cost_cents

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
