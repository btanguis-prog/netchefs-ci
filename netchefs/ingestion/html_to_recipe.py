from __future__ import annotations
from sqlalchemy.orm import Session
from .parsers.jsonld_recipe import extract_jsonld_recipes, normalize_recipe
from ..db import models

def get_or_create_ingredient(db: Session, name: str):
    name_norm = name.strip().lower()
    ing = db.query(models.Ingredient).filter(models.Ingredient.name==name_norm).one_or_none()
    if not ing:
        ing = models.Ingredient(name=name_norm, category=None, notes=None)
        db.add(ing); db.commit(); db.refresh(ing)
    return ing

def create_recipe_from_jsonld(db: Session, src_doc_id: int, chef_id: int|None, data: dict)->models.Recipe:
    r = models.Recipe(
        title=data["title"],
        source_document_id=src_doc_id,
        chef_id=chef_id,
        cuisine=None,
        instructions_text=data.get("instructions_text") or ""
    )
    db.add(r); db.commit(); db.refresh(r)
    for line in data.get("ingredients", []):
        ing = get_or_create_ingredient(db, line)
        db.add(models.RecipeIngredient(recipe_id=r.id, ingredient_id=ing.id, quantity=None, unit=None, prep_note=None, substitution_group=None))
    db.commit()
    return r

def parse_html_document_bytes(db: Session, src_doc_id: int, html_bytes: bytes)->int:
    recipes = extract_jsonld_recipes(html_bytes)
    count=0
    for rec_blob in recipes:
        nrm = normalize_recipe(rec_blob)
        if not nrm.get("title"): continue
        create_recipe_from_jsonld(db, src_doc_id, chef_id=None, data=nrm)
        count+=1
    return count
