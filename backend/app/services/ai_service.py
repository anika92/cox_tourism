# app/services/ai_service.py - GEMINI VISION VERSION
import os
import io
import logging
from pathlib import Path
from PIL import Image
from typing import Optional, Dict
import torch
from sentence_transformers import SentenceTransformer
from transformers import CLIPProcessor, CLIPModel

# ✅ Load Gemini (you already have this)
from app.services.gemini_service import gemini_service

# ✅ Load .env for Gemini API key
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

logger = logging.getLogger(__name__)


class AIService:
    """AI Service with Gemini Vision (fast!) + CLIP for category detection"""

    CANDIDATE_LABELS = [
        "a photo of food, Bengali cuisine, seafood platter, crab, fish, or restaurant dish on a table",
        "a photo of a hotel, resort building, bedroom interior, or swimming pool",
        "a photo of beach, ocean waves, sand, coastal scenery",
        "a photo of outdoor sports, parasailing, jet ski, or adventure activity"
    ]

    LABEL_TO_CATEGORY = {
        "food": "Food",
        "hotel": "Hotel",
        "beach": "Location",
        "sports": "Activity"
    }

    def __init__(self):
        print("🔄 Loading AI services...")
        try:
            # ✅ Load CLIP for fast category detection (local, fast)
            self.clip_processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
            self.clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
            print("✅ CLIP model loaded (for category detection)")

            # ✅ Try to load text embedding model (optional, may be slow)
            try:
                self.text_model = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
                print("✅ Text embedding model loaded")
            except Exception as e:
                print(f"⚠️ Text model not loaded (optional): {e}")
                self.text_model = None

            print("✅ AI services loaded successfully")
            print("✅ Vision: Using Gemini (fast cloud API)")

        except Exception as e:
            print(f"❌ AI loading error: {e}")
            self.clip_model = None
            self.clip_processor = None
            self.text_model = None

    def generate_text_embedding(self, text: str) -> list:
        """Generate text embedding using local model."""
        if not self.text_model:
            return []
        return self.text_model.encode(text).tolist()

    def generate_image_embedding(self, image: Image.Image) -> list:
        """Generate image embedding using CLIP."""
        if not self.clip_model or not self.clip_processor:
            return []
        try:
            inputs = self.clip_processor(images=image, return_tensors="pt")
            with torch.no_grad():
                features = self.clip_model.get_image_features(**inputs)
            features = features / features.norm(p=2, dim=-1, keepdim=True)
            return features.squeeze().tolist()
        except Exception as e:
            logger.error(f"Image embedding error: {e}")
            return []

    def predict_image_category(self, image: Image.Image) -> str:
        """Fast category detection using CLIP (local, instant)."""
        if not self.clip_model or not self.clip_processor:
            return "Location"
        try:
            inputs = self.clip_processor(
                text=self.CANDIDATE_LABELS,
                images=image,
                return_tensors="pt",
                padding=True
            )
            with torch.no_grad():
                outputs = self.clip_model(**inputs)
                probs = outputs.logits_per_image.softmax(dim=1)[0]
            best_idx = probs.argmax().item()
            label = self.CANDIDATE_LABELS[best_idx].lower()
            for key, cat in self.LABEL_TO_CATEGORY.items():
                if key in label:
                    return cat
            return "Location"
        except Exception as e:
            logger.error(f"Category prediction error: {e}")
            return "Location"

    def analyze_image_with_gemini(self, image_bytes: bytes, user_question: str = "") -> str:
        """
        ✅ Analyze image using Gemini Vision (fast + accurate)
        This replaces the slow Ollama llava call.
        """
        try:
            # Prepare image for Gemini
            image = Image.open(io.BytesIO(image_bytes))

            # Build prompt
            if user_question:
                prompt = f"Analyze this image. User's question: {user_question}\n\nProvide a detailed description (2-3 sentences)."
            else:
                prompt = (
                    "Analyze this image for a Cox's Bazar tourism website. Provide:\n"
                    "1. Detailed description (2-3 sentences)\n"
                    "2. Identify the type: place/landmark, food/dish, hotel/resort, or activity\n"
                    "3. Specific items you recognize (dish names, place names, features)\n"
                    "4. Cultural context if any (Bengali, South Asian, etc.)\n"
                    "Be specific and helpful."
                )

            # ✅ Use Gemini for vision (if using new google-genai package)
            try:
                from google import genai
                from google.genai import types

                GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
                if GEMINI_API_KEY:
                    client = genai.Client(api_key=GEMINI_API_KEY)

                    response = client.models.generate_content(
                        model="gemini-1.5-flash",
                        contents=[prompt, image],
                        config=types.GenerateContentConfig(
                            temperature=0.3,
                            max_output_tokens=500,
                        )
                    )
                    return response.text
            except ImportError:
                pass
            except Exception as e:
                logger.warning(f"Gemini Vision failed, trying Groq fallback: {e}")

            # ✅ Fallback: Use Groq (if Gemini not available)
            # Groq doesn't support vision, so we use CLIP for description
            return self._describe_with_clip(image)

        except Exception as e:
            logger.error(f"Vision analysis error: {e}")
            return f"Could not analyze image: {str(e)}"

    def _describe_with_clip(self, image: Image.Image) -> str:
        """
        Fallback: Use CLIP to generate basic description
        """
        try:
            # Use CLIP to find best matching label
            inputs = self.clip_processor(
                text=self.CANDIDATE_LABELS,
                images=image,
                return_tensors="pt",
                padding=True
            )
            with torch.no_grad():
                outputs = self.clip_model(**inputs)
                probs = outputs.logits_per_image.softmax(dim=1)[0]

            best_idx = probs.argmax().item()
            best_label = self.CANDIDATE_LABELS[best_idx]
            confidence = probs[best_idx].item()

            return f"This appears to be {best_label} (confidence: {confidence:.1%}). For detailed AI analysis, please configure Gemini API key."
        except Exception as e:
            return f"Image analysis: {str(e)}"

    def analyze_image(self, image_bytes: bytes, user_question: str = "") -> Dict:
        """
        ✅ Main vision analysis method - uses Gemini Vision
        Fast (2-3 seconds) instead of Ollama llava (30-60 seconds)
        """
        try:
            # Open image
            image = Image.open(io.BytesIO(image_bytes)).convert("RGB")

            # Step 1: Fast category detection (CLIP, local, instant)
            detected_category = self.predict_image_category(image)

            # Step 2: Detailed vision analysis (Gemini, fast)
            vision_description = self.analyze_image_with_gemini(image_bytes, user_question)

            return {
                "success": True,
                "description": vision_description,
                "detected_category": detected_category,
                "identified_items": self._extract_items(vision_description)
            }
        except Exception as e:
            logger.error(f"Image analysis error: {e}", exc_info=True)
            return {
                "success": False,
                "description": f"Could not analyze image: {str(e)}",
                "detected_category": "Unknown",
                "identified_items": []
            }

    def _extract_items(self, text: str) -> list:
        """Extract identified items from description."""
        keywords = [
            "hilsa", "ilish", "crab", "prawn", "rice", "curry", "biryani",
            "mishti doi", "roshogolla", "fish", "chicken", "beef",
            "beach", "ocean", "sea", "sunset", "pool", "resort",
            "parasailing", "jet ski", "boat", "hotel", "room"
        ]
        text_lower = text.lower()
        found = [k for k in keywords if k in text_lower]
        return [k.title() for k in found[:5]]

    # Keep these for backward compatibility (but they won't be used)
    def ask_ollama(self, prompt: str, context: str = "", image_bytes: Optional[bytes] = None) -> str:
        """Legacy method - now uses Gemini instead of Ollama"""
        if image_bytes:
            return self.analyze_image_with_gemini(image_bytes, prompt)
        return gemini_service.chat(prompt=prompt, system_instruction=context)

    def _ask_text_only(self, prompt: str, context: str = "") -> str:
        return gemini_service.chat(prompt=prompt, system_instruction=context)

    def _ask_with_vision(self, prompt: str, context: str, image_bytes: bytes) -> str:
        return self.analyze_image_with_gemini(image_bytes, prompt)

    def ask_lm_studio(self, prompt: str, context: str = "") -> str:
        return gemini_service.chat(prompt=prompt, system_instruction=context)


# Singleton instance
ai_service = AIService()
