# app/services/vision_service.py - WITH DATABASE MATCHING
import os
import io
import json
import logging
from pathlib import Path
from typing import List, Dict
from PIL import Image
from transformers import CLIPProcessor, CLIPModel
from dotenv import load_dotenv

from app.services.gemini_service import gemini_service
from app.core.database import SessionLocal  # ✅ Import database

logger = logging.getLogger(__name__)

env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

CLIP_MODEL = "openai/clip-vit-base-patch32"


class VisionService:
    """Image analysis: CLIP + Groq + Database matching"""

    CANDIDATE_LABELS = [
        "a plate of Bengali food with fish curry, rice, crab, prawn, or meat dish on a dining table",
        "a hotel bedroom, resort room interior, hotel swimming pool, or hotel building exterior",
        "a beach with sand, ocean waves, sea, coastal scenery, or sunset over water",
        "a person doing water sports, parasailing, jet ski, surfing, or outdoor adventure activity"
    ]

    LABEL_TO_CATEGORY = {
        "food": "Food",
        "hotel": "Hotel",
        "beach": "Location",
        "sports": "Activity"
    }

    def __init__(self):
        try:
            logger.info("📊 Loading CLIP model...")
            self.model = CLIPModel.from_pretrained(CLIP_MODEL)
            self.processor = CLIPProcessor.from_pretrained(CLIP_MODEL)
            logger.info("✅ CLIP model loaded!")
        except Exception as e:
            logger.error(f"❌ CLIP load failed: {e}")
            self.model = None
            self.processor = None

    def _analyze_with_clip(self, image: Image.Image) -> Dict:
        """Get category from CLIP"""
        if not self.model or not self.processor:
            return {"category": "Location", "details": "Image", "confidence": 0}

        try:
            import torch
            inputs = self.processor(
                text=self.CANDIDATE_LABELS,
                images=image,
                return_tensors="pt",
                padding=True
            )
            with torch.no_grad():
                outputs = self.model(**inputs)
                probs = outputs.logits_per_image.softmax(dim=1)[0]

            best_idx = probs.argmax().item()
            best_label = self.CANDIDATE_LABELS[best_idx]
            best_conf = probs[best_idx].item()

            category = "Location"
            for key, cat in self.LABEL_TO_CATEGORY.items():
                if key in best_label.lower():
                    category = cat
                    break

            return {
                "category": category,
                "details": best_label,
                "confidence": best_conf
            }
        except Exception as e:
            logger.error(f"CLIP error: {e}")
            return {"category": "Location", "details": "Image", "confidence": 0}

    def _find_matching_locations(self, category: str, limit: int = 5) -> List[Dict]:
        """
        ✅ NEW: Find real tourist spots from database matching the category
        Returns actual location details with prices, ratings, etc.
        """
        try:
            from app.models.tourist_spot import TouristSpot
            from sqlalchemy import or_

            db = SessionLocal()
            try:
                # Query database for spots in this category
                spots = db.query(TouristSpot).filter(
                    TouristSpot.category.ilike(f"%{category}%")
                ).limit(limit).all()

                results = []
                for spot in spots:
                    # Parse details_json if exists
                    details = {}
                    if spot.details_json:
                        if isinstance(spot.details_json, str):
                            try:
                                details = json.loads(spot.details_json)
                            except:
                                details = {}
                        elif isinstance(spot.details_json, dict):
                            details = spot.details_json

                    results.append({
                        "id": spot.id,
                        "title": spot.title,
                        "category": spot.category,
                        "description": spot.description or "",
                        "location_name": spot.location_name or "",
                        "image_url": spot.image_url or "",
                        "latitude": spot.latitude,
                        "longitude": spot.longitude,
                        "price_range": details.get("price_range", "N/A"),
                        "rating": details.get("rating", 0),
                        "must_try": details.get("must_try", []),
                        "special_features": details.get("special_features", []),
                        "contact": details.get("contact", ""),
                        "google_maps_url": f"https://www.google.com/maps?q={spot.latitude},{spot.longitude}" if spot.latitude else ""
                    })

                logger.info(f"✅ Found {len(results)} locations in database for category: {category}")
                return results

            finally:
                db.close()

        except Exception as e:
            logger.error(f"Database matching error: {e}")
            return []

    def _generate_description_with_groq(self, category: str, user_question: str = "",
                                        locations: List[Dict] = None) -> str:
        """
        ✅ Generate description using Groq + real database locations
        """
        try:
            # Build context from real database locations
            locations_text = ""
            if locations:
                locations_text = "\n\nACTUAL LOCATIONS IN OUR DATABASE:\n"
                for i, loc in enumerate(locations[:3], 1):
                    loc_info = f"{i}. {loc['title']}"
                    if loc['location_name']:
                        loc_info += f" - {loc['location_name']}"
                    if loc['price_range'] and loc['price_range'] != 'N/A':
                        loc_info += f" - Price: {loc['price_range']}"
                    if loc['rating']:
                        loc_info += f" - Rating: {loc['rating']}/5"
                    if loc['description']:
                        desc = loc['description'][:150]
                        loc_info += f"\n   {desc}..."
                    locations_text += loc_info + "\n"

            if user_question:
                prompt = f"""You are a tourism expert for Cox's Bazar, Bangladesh.

Image category: {category}
User's question: {user_question}

{locations_text}

Provide a helpful 2-3 sentence response. Mention the specific locations above if relevant. Use ৳ for prices.

Your response:"""
            else:
                prompt = f"""You are a tourism expert for Cox's Bazar, Bangladesh.

An image showing {category} was uploaded to our tourism website.

{locations_text}

Based on the image category and the locations in our database, write a detailed 3-4 sentence description. 

If there are matching locations above, mention 1-2 of them by name with their prices and ratings. If no locations match, describe what's typical for this category in Cox's Bazar.

IMPORTANT: Use ৳ (NOT ₹) for all prices.

Your description:"""

            description = gemini_service.chat(prompt=prompt, temperature=0.5)

            if not description or description.strip() == "":
                return self._fallback_description(category, locations)

            return description
        except Exception as e:
            logger.error(f"Groq error: {e}")
            return self._fallback_description(category, locations)

    def _fallback_description(self, category: str, locations: List[Dict] = None) -> str:
        """Fallback with real locations if available"""
        if locations:
            # Use first 2 real locations
            text = f"Here are some popular {category} options in Cox's Bazar:\n\n"
            for i, loc in enumerate(locations[:3], 1):
                text += f"{i}. **{loc['title']}**"
                if loc['location_name']:
                    text += f" - {loc['location_name']}"
                if loc['price_range'] and loc['price_range'] != 'N/A':
                    text += f" - {loc['price_range']}"
                if loc['rating']:
                    text += f" (⭐ {loc['rating']}/5)"
                text += "\n"
                if loc['description']:
                    text += f"   {loc['description'][:120]}...\n\n"
            return text.strip()

        # No locations, generic description
        descriptions = {
            "Food": "This image shows Bengali cuisine from Cox's Bazar. Popular dishes include fresh seafood like steamed crab, grilled fish, ilish (hilsa) curry, priced ৳300-৳1,000.",
            "Hotel": "This shows a hotel in Cox's Bazar. Popular options include Sayeman Beach Resort and Hotel Cox's Today, priced ৳3,000-৳15,000 per night.",
            "Location": "This shows a scenic location in Cox's Bazar - the world's longest natural sea beach (120km). Popular spots include Kolatoli, Sugandha, and Marine Drive.",
            "Activity": "This shows an adventure activity in Cox's Bazar. Popular options include parasailing, jet skiing, and surfing, priced ৳500-৳3,000."
        }
        return descriptions.get(category, "Welcome to Cox's Bazar!")

    def analyze_image(
            self,
            image_bytes: bytes = None,
            image_path: str = None,
            user_question: str = "",
            query: str = None,
            db=None
    ) -> dict:
        """Main analyze method - returns description + matched locations"""
        try:
            if not self.model or not self.processor:
                return {
                    "success": False,
                    "error": "CLIP model not loaded",
                    "description": self._fallback_description("Location"),
                    "detected_category": "Location",
                    "matched_locations": []
                }

            if query:
                user_question = query

            if image_bytes:
                image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                logger.info(f"📸 Analyzing ({len(image_bytes)} bytes)")
            elif image_path:
                image = Image.open(image_path).convert("RGB")
                logger.info(f"📸 Analyzing: {image_path}")
            else:
                return {
                    "success": False,
                    "error": "image_bytes or image_path required",
                    "description": "",
                    "detected_category": "Unknown",
                    "matched_locations": []
                }

            # Step 1: CLIP category
            clip_result = self._analyze_with_clip(image)
            category = clip_result["category"]
            logger.info(f"✅ Category: {category}")

            # Step 2: Find matching locations from database
            matched_locations = self._find_matching_locations(category, limit=5)
            logger.info(f"✅ Found {len(matched_locations)} matching locations")

            # Step 3: Generate description with real location data
            description = self._generate_description_with_groq(category, user_question, matched_locations)

            return {
                "success": True,
                "image": image_path or "uploaded_image",
                "query": user_question,
                "description": description,
                "detected_category": category,
                "confidence": clip_result["confidence"],
                "analysis_score": clip_result["confidence"],
                "matched_locations": matched_locations,  # ✅ Real locations!
                "location_count": len(matched_locations)
            }

        except Exception as e:
            logger.error(f"Analysis failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "description": self._fallback_description("Location"),
                "detected_category": "Location",
                "matched_locations": []
            }

    def analyze_image(
            self,
            image_bytes: bytes = None,
            image_path: str = None,
            user_question: str = "",
            query: str = None,
            db=None
    ) -> dict:
        """Main analyze method - returns description + matched locations"""
        try:
            if not self.model or not self.processor:
                return {
                    "success": False,
                    "error": "CLIP model not loaded",
                    "ai_description": "CLIP model not loaded",
                    "description": "",
                    "detected_category": "Location",
                    "identified_items": [],
                    "matched_locations": []
                }

            if query:
                user_question = query

            if image_bytes:
                image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                logger.info(f"📸 Analyzing ({len(image_bytes)} bytes)")
            elif image_path:
                image = Image.open(image_path).convert("RGB")
                logger.info(f"📸 Analyzing: {image_path}")
            else:
                return {
                    "success": False,
                    "error": "image_bytes or image_path required",
                    "ai_description": "No image provided",
                    "description": "",
                    "detected_category": "Unknown",
                    "identified_items": [],
                    "matched_locations": []
                }

            # Step 1: CLIP category
            clip_result = self._analyze_with_clip(image)
            category = clip_result["category"]
            logger.info(f"✅ Category: {category}")

            # Step 2: Find matching locations from database
            matched_locations = self._find_matching_locations(category, limit=5)
            logger.info(f"✅ Found {len(matched_locations)} matching locations")

            # Step 3: Generate description with real location data
            description = self._generate_description_with_groq(category, user_question, matched_locations)

            # Build identified items from matched locations or fallback tags
            identified_items = [loc["title"] for loc in matched_locations[:3]]
            if not identified_items:
                identified_items = [category, "Cox's Bazar", "Tourism Spot"]

            return {
                "success": True,
                "image": image_path or "uploaded_image",
                "query": user_question,
                "ai_description": description,  # ✅ Added for App.jsx Tab 3
                "description": description,  # Kept for backward compatibility
                "detected_category": category,  # ✅ Added for App.jsx Tab 3
                "identified_items": identified_items,  # ✅ Added for App.jsx Tab 3
                "confidence": clip_result["confidence"],
                "analysis_score": clip_result["confidence"],
                "matched_locations": matched_locations,
                "location_count": len(matched_locations)
            }

        except Exception as e:
            logger.error(f"Analysis failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "ai_description": self._fallback_description("Location"),
                "description": self._fallback_description("Location"),
                "detected_category": "Location",
                "identified_items": ["Cox's Bazar"],
                "matched_locations": []
            }

    def extract_text_from_image(self, image_path=None, image_bytes=None) -> str:
        try:
            if image_bytes:
                image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            elif image_path:
                image = Image.open(image_path).convert("RGB")
            else:
                return ""
            clip_result = self._analyze_with_clip(image)
            return self._generate_description_with_groq(clip_result["category"], "Extract text")
        except:
            return ""

    def search_similar_images(
            self,
            image_path: str = None,
            image_bytes: bytes = None,
            all_images: list = None
    ) -> list:
        try:
            if not self.model or not self.processor:
                return []
            if image_bytes:
                ref_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            elif image_path:
                ref_image = Image.open(image_path).convert("RGB")
            else:
                return []
            import torch
            ref_inputs = self.processor(images=ref_image, return_tensors="pt")
            ref_outputs = self.model.get_image_features(**ref_inputs)
            results = []
            for img_path in (all_images or []):
                try:
                    img = Image.open(img_path).convert("RGB")
                    img_inputs = self.processor(images=img, return_tensors="pt")
                    img_outputs = self.model.get_image_features(**img_inputs)
                    similarity = (ref_outputs @ img_outputs.T).item()
                    results.append({"image": img_path, "similarity": similarity})
                except:
                    pass
            results.sort(key=lambda x: x["similarity"], reverse=True)
            return results
        except:
            return []

    def predict_category(self, image: Image.Image) -> str:
        if not self.model or not self.processor:
            return "Location"
        try:
            import torch
            inputs = self.processor(
                text=self.CANDIDATE_LABELS,
                images=image,
                return_tensors="pt",
                padding=True
            )
            with torch.no_grad():
                outputs = self.model(**inputs)
                probs = outputs.logits_per_image.softmax(dim=1)[0]
            best_idx = probs.argmax().item()
            label = self.CANDIDATE_LABELS[best_idx].lower()
            for key, cat in self.LABEL_TO_CATEGORY.items():
                if key in label:
                    return cat
            return "Location"
        except:
            return "Location"

    def get_location_details(self, location_id: int) -> Dict:
        """Get full details of a specific location by ID"""
        try:
            from app.models.tourist_spot import TouristSpot

            db = SessionLocal()
            try:
                spot = db.query(TouristSpot).filter(TouristSpot.id == location_id).first()
                if not spot:
                    return {"error": "Location not found"}

                details = {}
                if spot.details_json:
                    if isinstance(spot.details_json, str):
                        try:
                            details = json.loads(spot.details_json)
                        except:
                            details = {}
                    elif isinstance(spot.details_json, dict):
                        details = spot.details_json

                return {
                    "id": spot.id,
                    "title": spot.title,
                    "category": spot.category,
                    "description": spot.description,
                    "location_name": spot.location_name,
                    "address": getattr(spot, 'address', ''),
                    "phone": details.get("contact", ""),
                    "price_range": details.get("price_range", ""),
                    "rating": details.get("rating", 0),
                    "image_url": spot.image_url,
                    "latitude": spot.latitude,
                    "longitude": spot.longitude,
                    "must_try": details.get("must_try", []),
                    "special_features": details.get("special_features", []),
                    "opening_hours": details.get("opening_hours", ""),
                    "google_maps_url": f"https://www.google.com/maps?q={spot.latitude},{spot.longitude}" if spot.latitude else ""
                }
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Get location error: {e}")
            return {"error": str(e)}


vision_service = VisionService()
__all__ = ['vision_service', 'VisionService']