import streamlit as st
import requests
import pandas as pd

API = "http://localhost:8001"

st.set_page_config(page_title="NetChefs Explorer", layout="wide")
st.title("NetChefs — Chef Explorer")

if "menu" not in st.session_state:
    st.session_state.menu = []

colA, colB, colC = st.columns([2,1,1])
with colA:
    tag = st.text_input("Filter by tag", value="michelin_style")
with colB:
    limit = st.number_input("Max recipes", value=100, min_value=1, max_value=2000, step=50)
with colC:
    q = st.text_input("Title contains", value="")

def fetch_recipes(tag, limit):
    params = {"limit": int(limit)}
    if tag.strip():
        params["tag"] = tag.strip()
    r = requests.get(f"{API}/recipes", params=params, timeout=20)
    r.raise_for_status()
    items = r.json()
    if q:
        items = [i for i in items if q.lower() in i["title"].lower()]
    return items

try:
    recipes = fetch_recipes(tag, limit)
except Exception as e:
    st.error(f"API error: {e}")
    recipes = []

st.subheader("Recipes")
if recipes:
    df = pd.DataFrame(recipes)
    cols = ["id","title","cuisine","total_time_min","cost_per_serving_cents"]
    for c in cols:
        if c not in df.columns: df[c] = None
    df = df[cols]
    df.rename(columns={
        "id":"ID",
        "title":"Title",
        "cuisine":"Cuisine",
        "total_time_min":"Time (min)",
        "cost_per_serving_cents":"Cost/serv (¢)"
    }, inplace=True)
    st.dataframe(df, use_container_width=True, hide_index=True)
else:
    st.info("No recipes found with current filters.")

st.subheader("Build a Menu")
col1, col2, col3, col4 = st.columns(4)
with col1:
    course = st.selectbox("Course", ["Amuse", "Starter", "Main", "Dessert"])
with col2:
    default_id = recipes[0]["id"] if recipes else 1
    pick_id = st.number_input("Recipe ID to add", min_value=1, value=default_id)
with col3:
    if st.button("Add to Menu"):
        title = None
        for r in recipes:
            if r["id"] == pick_id:
                title = r["title"]
                break
        if title is None:
            title = f"Recipe #{pick_id}"
        st.session_state.menu.append({"course": course, "id": pick_id, "title": title})
with col4:
    if st.button("Clear Menu"):
        st.session_state.menu = []

if st.session_state.menu:
    st.markdown("#### Current Menu")
    menu_df = pd.DataFrame(st.session_state.menu)
    st.dataframe(menu_df, use_container_width=True, hide_index=True)
    txt = "\n".join(f"• {m['course']}: {m['title']} (#{m['id']})" for m in st.session_state.menu)
    st.download_button("Download Menu (.txt)", data=txt, file_name="menu.txt")

st.subheader("Auto-generate Sample Menus")
g_days = st.number_input("Days", min_value=1, value=2)
g_meals = st.number_input("Courses per Day", min_value=1, value=3)
if st.button("Generate via Mealplan API"):
    try:
        r = requests.post(f"{API}/mealplans",
                          json={"days": int(g_days), "meals_per_day": int(g_meals), "include_tag": tag or None},
                          timeout=30)
        r.raise_for_status()
        plan = r.json()
        for day in plan.get("days", []):
            st.markdown(f"**Day {day['day']}**")
            for m in day["meals"]:
                st.write(f"• {m['title']} (#{m['recipe_id']})")
        st.caption(f"Total recipes used: {plan.get('total_recipes_used')}")
    except Exception as e:
        st.error(f"Mealplan error: {e}")
