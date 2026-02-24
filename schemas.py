from pydantic import BaseModel
from typing import List, Optional

class UserPrefIn(BaseModel):
    sessionId: str
    diet: str
    budget: str
    cuisines: List[str]
    allergens: List[str]
    kitchen_equipment: List[str]
    number_of_people: int
    notification_options: str
    fitbit_access_token: Optional[str] = None

class FoodPrefIn(BaseModel):
    sessionId: str
    food_id: str
    is_liked: bool

class RecipeFeedback(BaseModel):
    sessionId: str
    recipeTitle: str
    feedback: str