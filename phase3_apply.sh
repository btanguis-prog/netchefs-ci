set -euo pipefail
cd ~/Projects/netchefs-ci
python - <<'PY'
import pathlib, textwrap
root=pathlib.Path(".")

def w(p,s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(s).lstrip(), encoding="utf-8")

w(root/"netchefs/ingestion/parsers/jsonld_recipe.py", """
from __future__ import annotations
import json
from typing import Any, Dict, List

def _coerce_list(x):
    if x is None: return []
    if isinstance(x, list): return x
    return [x]

def _pull_recipe_objects(blob: Any)->List[Dict[str,Any]]:
    items=[]
    if isinstance(blob, dict):
        t=blob.get("@type")
        if t=="Recipe" or (isinstance(t,list) and "Recipe" in t):
            items.append(blob)
        for v in blob.values():
            if isinstance(v,(dict,list)):
                items.extend(_pull_recipe_objects(v))
    elif isinstance(blob, list):
        for it in blob:
            items.extend(_pull_recipe_objects(it))
    return items

def extract_jsonld_recipes(html_bytes: bytes)->List[Dict[str,Any]]:
    out=[]
    try:
        text=html_bytes.decode("utf-8","ignore")
    except Exception:
        return out
    start=0
    while True:
        i=text.find("<script", start)
        if i<0: break
        j=text.find(">", i)
        if j<0: break
        tag=text[i:j+1]
        if 'type="application/ld+json"' in tag or "type='application/ld+json'" in tag:
            k=text.find("</script>", j)
            if k<0: break
            payload=text[j+1:k].strip()
            try:
                blob=json.loads(payload)
                out.extend(_pull_recipe_objects(blob))
            except Exception:
                pass
            start=k+9
        else:
            start=j+1
    return out

def normalize_recipe(rec: Dict[str,Any])->Dict[str,Any]:
    title = rec.get("name") or rec.get("headline") or "Untitled"
    ing = _coerce_list(rec.get("recipeIngredient"))
    instr = rec.get("recipeInstructions")
    steps=[]
    if isinstance(instr, str):
        steps=[instr]
    elif isinstance(instr, list):
        for s in instr:
            if isinstance(s, str):
                steps.append(s)
            elif isinstance(s, dict):
                nm=s.get("text") or s.get("name")
                if nm: steps.append(nm)
    instructions_text="\\n".join([str(s).strip() for s in steps if s])
    return {"title": title, "ingredients": [str(x).strip() for x in ing if x], "instructions_text": instructions_text}
""")

w(root/"netchefs/ingestion/html_to_recipe.py", """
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
""")

cli_path = root/"netchefs/cli.py"
cli = cli_path.read_text(encoding="utf-8")
if "parse_html_document" not in cli:
    cli = cli.replace("from .ingestion.parsers.pdf_parser import extract_pdf_text",
                      "from .ingestion.parsers.pdf_parser import extract_pdf_text\nfrom .ingestion.html_to_recipe import parse_html_document_bytes")
    cli += """
from pathlib import Path

@app.command()
def parse_html_document(document_id: int):
    with SessionLocal() as db:
        doc = db.query(models.SourceDocument).get(document_id)
        if not doc or not doc.raw_path or not (doc.content_type or "").startswith("text/html"):
            raise typer.Exit(code=1)
        b = Path(doc.raw_path).read_bytes()
        n = parse_html_document_bytes(db, src_doc_id=doc.id, html_bytes=b)
        typer.echo(f"created {n} recipes from document id={doc.id}")

@app.command()
def parse_recent_html(limit: int = 10):
    with SessionLocal() as db:
        rows = db.query(models.SourceDocument)\
                 .filter(models.SourceDocument.content_type.ilike("%html%"))\
                 .order_by(models.SourceDocument.id.desc()).limit(limit).all()
        total=0
        for d in rows:
            if not d.raw_path: continue
            b = Path(d.raw_path).read_bytes()
            total += parse_html_document_bytes(db, src_doc_id=d.id, html_bytes=b)
        typer.echo(f"created {total} recipes from last {len(rows)} html docs")
"""
    cli_path.write_text(cli, encoding="utf-8")

api_path = root/"netchefs/api/server.py"
api = api_path.read_text(encoding="utf-8")
if "/recipes/" not in api:
    api += """
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

class IngredientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category: str | None = None

class RecipeDetailOut(RecipeOut):
    ingredients: list[IngredientOut] = []
    instructions_text: str | None = None

@app.get("/recipes/{recipe_id}", response_model=RecipeDetailOut)
def get_recipe(recipe_id: int, db: Session = Depends(get_db)):
    r = db.query(models.Recipe).get(recipe_id)
    if not r: raise HTTPException(status_code=404, detail="not found")
    ings = [IngredientOut.model_validate(ri.ingredient) for ri in r.ingredients]
    return RecipeDetailOut(
        id=r.id, title=r.title, cuisine=r.cuisine, total_time_min=r.total_time_min,
        cost_per_serving_cents=r.cost_per_serving_cents,
        ingredients=ings, instructions_text=r.instructions_text
    )
"""
    api_path.write_text(api, encoding="utf-8")

print("Phase 3 applied")
PY
