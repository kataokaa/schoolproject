import os
import json
import logging
import time
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import FastAPI, HTTPException, UploadFile, File, Body
from pydantic import BaseModel
from tinydb import TinyDB, Query
from dotenv import load_dotenv
from google import genai 

load_dotenv()
app = FastAPI(title="NutriPlan Backend")
logging.basicConfig(level=logging.INFO)

sessions_db = TinyDB('sessions_db.json')
prefs_db = TinyDB('user_prefs_db.json')
User = Query()

# --- THE MOST ROBUST CLIENT SETUP ---
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY"),
    # v1beta often has 'experimental' free quotas that are more lenient
    http_options={'api_version': 'v1beta'} 
)

# SWITCHED: 'flash-lite' is the most likely to have free quota available
MODEL_ID = "gemini-2.0-flash-lite"

@app.on_event("startup")
async def startup_event():
    print(f"--- ATTEMPTING STARTUP WITH: {MODEL_ID} ---")

# --- DATA MODELS ---
class UserPreferences(BaseModel):
    sessionId: str
    diet: str
    budget: str
    cuisines: List[str]
    allergens: List[str]
    kitchen_equipment: List[str]
    number_of_people: int
    notification_options: str

class IngredientList(BaseModel):
    sessionId: str
    ingredients: List[str]

# --- ENDPOINTS ---

@app.post("/preferences/user")
async def add_user_prefs(data: UserPreferences):
    user_id = sessions_db.search(User.sessionId == data.sessionId)[0]['userId']
    item = data.model_dump(exclude={"sessionId"})
    item['user_id'] = user_id
    prefs_db.upsert(item, User.user_id == user_id)
    return {"status": "success"}

@app.post("/scanner/text-input")
async def add_ingredients_text(data: IngredientList):
    user_id = sessions_db.search(User.sessionId == data.sessionId)[0]['userId']
    formatted_ingredients = [{"name": ing, "estimated_expiry": "Unknown"} for ing in data.ingredients]
    prefs_db.update({"ingredients": formatted_ingredients}, User.user_id == user_id)
    return {"status": "success"}

@app.post("/planner/generate")
async def generate_plan(sessionId: str, preferences: str, num_days: int = 3):
    user_data = prefs_db.get(User.user_id == (sessions_db.search(User.sessionId == sessionId)[0]['userId'])) or {}
    
    # We strip the prompt to the bare minimum to save tokens
    prompt = f"Create a {num_days}-day meal plan for a {user_data.get('diet', 'Standard')} diet. Ingredients: {user_data.get('ingredients', [])}. Return ONLY JSON with 'recipes' and 'grocery_list' keys."
    
    try:
        response = client.models.generate_content(model=MODEL_ID, contents=prompt)
        
        # Super-aggressive JSON cleaning
        raw_text = response.text.strip()
        if "```" in raw_text:
            raw_text = raw_text.split("```json")[-1].split("```")[0].strip()
        
        plan_json = json.loads(raw_text)
        
        today = datetime.now()
        for i, recipe in enumerate(plan_json.get('recipes', [])):
            recipe['date'] = (today + timedelta(days=i)).strftime("%Y-%m-%d")

        prefs_db.update({"current_meal_plan": plan_json}, User.user_id == user_data['user_id'])
        return plan_json
    except Exception as e:
        # LOG THE FULL ERROR SO WE CAN SEE IF IT SAYS 'limit: 0'
        logging.error(f"FATAL AI ERROR: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/planner/current")
async def get_current_plan(sessionId: str):
    user_id = sessions_db.search(User.sessionId == sessionId)[0]['userId']
    user_data = prefs_db.get(User.user_id == user_id) or {}
    return user_data.get("current_meal_plan", {"error": "No plan found"})

@app.get("/debug/create-session")
def create_debug_session():
    sessions_db.insert({'sessionId': 'test-123', 'userId': 'local-user-daniel'})
    return {"message": "Session test-123 created"}