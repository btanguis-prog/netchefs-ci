from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import select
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
        q = (
            q.join(models.RecipeDietaryTag, models.RecipeDietaryTag.recipe_id == models.Recipe.id)
             .join(models.DietaryTag, models.DietaryTag.id == models.RecipeDietaryTag.dietary_tag_id)
             .filter(models.DietaryTag.name == req.include_tag)
        )

    if req.exclude_tag:
        sub = (
            db.query(models.RecipeDietaryTag.recipe_id)
              .join(models.DietaryTag, models.DietaryTag.id == models.RecipeDietaryTag.dietary_tag_id)
              .filter(models.DietaryTag.name == req.exclude_tag)
              .subquery()
        )
        q = q.filter(~models.Recipe.id.in_(select(sub.c.recipe_id)))

    if req.technique:
        q = (
            q.join(models.RecipeTechnique, models.RecipeTechnique.recipe_id == models.Recipe.id)
             .join(models.Technique, models.Technique.id == models.RecipeTechnique.technique_id)
             .filter(models.Technique.name == req.technique)
        )

    if req.max_cost_cents is not None:
        q = q.filter(
            (models.Recipe.cost_per_serving_cents.is_(None)) |
            (models.Recipe.cost_per_serving_cents <= req.max_cost_cents)
        )

    return q.order_by(models.Recipe.id.desc()).all()

def build_mealplan(db: Session, req: MealPlanRequest):
    pool = query_recipes(db, req)
    if not pool:
        return {"days": [], "note": "no recipes matched filters"}
    total_needed = req.days * req.meals_per_day
    out_days = []
    i = 0
    for d in range(req.days):
        day = []
        for _ in range(req.meals_per_day):
            r = pool[i % len(pool)]
            day.append({"recipe_id": r.id, "title": r.title})
            i += 1
        out_days.append({"day": d + 1, "meals": day})
    return {"days": out_days, "total_recipes_used": min(total_needed, len(pool))}
