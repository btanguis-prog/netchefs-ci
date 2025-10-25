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
    instructions_text="\n".join([str(s).strip() for s in steps if s])
    return {"title": title, "ingredients": [str(x).strip() for x in ing if x], "instructions_text": instructions_text}
