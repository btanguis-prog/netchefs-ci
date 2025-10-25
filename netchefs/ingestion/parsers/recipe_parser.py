from typing import TypedDict
class RawRecipe(TypedDict, total=False):
    title:str; ingredients:list[str]; instructions:list[str]; yield_quantity:float; yield_unit:str; cuisine:str; time_prep_min:int; time_cook_min:int; chef:str
class NormalizedRecipe(TypedDict, total=False):
    title:str; ingredients:list[dict]; instructions_text:str; yield_quantity:float; yield_unit:str; cuisine:str; prep_time_min:int; cook_time_min:int
def normalize(raw: RawRecipe):
    ingredients=[{"name":line,"quantity":None,"unit":None,"prep_note":None} for line in raw.get("ingredients",[])]
    instructions_text="\n".join(raw.get("instructions",[]))
    return {"title":raw.get("title","Untitled"),"ingredients":ingredients,"instructions_text":instructions_text,"yield_quantity":raw.get("yield_quantity"),"yield_unit":raw.get("yield_unit"),"cuisine":raw.get("cuisine"),"prep_time_min":raw.get("time_prep_min"),"cook_time_min":raw.get("time_cook_min")}
