import json
from pydantic import BaseModel, field_validator
from typing import Optional, Dict, Any, Union

class TouristSpotResponse(BaseModel):
    id: int
    title: str
    category: str
    description: str
    location_name: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    image_url: Optional[str] = None
    details_json: Optional[Union[Dict[str, Any], str]] = None

    @field_validator("details_json", mode="before")
    @classmethod
    def parse_details_json(cls, v):
        """Automatically converts text strings from the database into a Python dictionary."""
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return {}
        return v

    class Config:
        from_attributes = True  # SQLAlchemy Model কে Pydantic এ অটো কনভার্ট করার জন্য[cite: 2]