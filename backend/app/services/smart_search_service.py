import json
import logging
import re
import ollama
from typing import Dict, List
from sqlalchemy import text
from app.core.database import engine
from app.services.rag_service import rag_service
from app.services.gemini_service import gemini_service
logger = logging.getLogger(__name__)
LLM_MODEL = "qwen2.5:1.5b"  # Fast local model for intent & response


class SmartSearchService:

    # ==========================================
    # 1. SEARCH TAB: Direct Database Filter Search
    # ==========================================
    def direct_filter_search(self, query: str) -> List[Dict]:
        """Fast, direct SQL filter search for the Search Tab across all columns."""
        try:
            with engine.connect() as conn:
                search_term = f"%{query.strip().lower()}%"

                sql = """
                    SELECT id, title, category, description, location_name,
                           latitude, longitude, image_url, details_json
                    FROM tourist_spots
                    WHERE LOWER(title) LIKE :term 
                       OR LOWER(category) LIKE :term 
                       OR LOWER(description) LIKE :term 
                       OR LOWER(location_name) LIKE :term
                       OR LOWER(details_json::text) LIKE :term
                    LIMIT 12;
                """
                result = conn.execute(text(sql), {"term": search_term})
                raw_spots = [dict(row._mapping) for row in result]

                enriched = []
                for spot in raw_spots:
                    details = spot.get('details_json')
                    if isinstance(details, str):
                        try:
                            details = json.loads(details)
                        except:
                            details = {}

                    enriched.append({
                        "id": spot.get('id'),
                        "title": spot.get('title'),
                        "category": spot.get('category'),
                        "description": spot.get('description'),
                        "location_name": spot.get('location_name'),
                        "image_url": spot.get('image_url'),
                        "rating": details.get('rating') if isinstance(details, dict) else None,
                        "price_range": details.get('price_range') if isinstance(details, dict) else None,
                        "google_maps_url": f"https://www.google.com/maps?q={spot.get('latitude')},{spot.get('longitude')}" if spot.get('latitude') else ""
                    })
                return enriched
        except Exception as e:
            logger.error(f"Direct filter search failed: {e}")
            return []

    # ==========================================
    # 2. ASK AI SECTION: Intent → SQL + PDF RAG → LLM Answer
    # ==========================================
    def understand_query(self, user_query: str) -> Dict:
        """Step 1: LLM understands intent and extracts structured parameters."""
        prompt = f"""Analyze this travel query and extract structured information.

Query: "{user_query}"

Return ONLY valid JSON (no markdown, no explanation):
{{
    "category": "Hotel" OR "Food" OR "Activity" OR "Location" OR null,
    "keywords": ["word1", "word2"],
    "features": ["feature1"],
    "budget": "low" OR "medium" OR "high" OR null,
    "min_rating": 4.0 or null
}}

JSON:"""

        try:
            response = ollama.chat(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}]
            )
            result = response["message"]["content"].strip()
            result = re.sub(r'```json\s*|\s*```', '', result).strip()

            if "{" in result and "}" in result:
                json_str = result[result.find("{"):result.rfind("}") + 1]
                parsed = json.loads(json_str)
                if isinstance(parsed, dict):
                    return parsed
        except Exception as e:
            logger.error(f"Query understanding failed: {e}")

        return {
            "category": None,
            "keywords": user_query.split()[:5],
            "features": [],
            "budget": None,
            "min_rating": None
        }

    def search_database_by_intent(self, intent: Dict) -> List[Dict]:
        """Step 2: Dynamic SQL query builder searching any column/field."""
        try:
            with engine.connect() as conn:
                query_parts = ["1=1"]
                params = {}

                if intent.get("category"):
                    query_parts.append("category ILIKE :cat")
                    params["cat"] = f"%{intent['category']}%"

                min_rating = intent.get("min_rating")
                if min_rating is not None:
                    try:
                        val = float(min_rating)
                        if val > 0:
                            query_parts.append("(details_json->>'rating')::float >= :min_rating")
                            params["min_rating"] = val
                    except (ValueError, TypeError):
                        pass

                kw_list = intent.get("keywords") or []
                feat_list = intent.get("features") or []
                all_terms = list(set([t.lower() for t in (kw_list + feat_list) if t]))[:5]

                if all_terms:
                    keyword_conditions = []
                    for i, term in enumerate(all_terms):
                        keyword_conditions.append(
                            f"(title ILIKE :t{i} OR description ILIKE :t{i} OR location_name ILIKE :t{i} OR details_json::text ILIKE :t{i})"
                        )
                        params[f"t{i}"] = f"%{term}%"
                    if keyword_conditions:
                        query_parts.append("(" + " OR ".join(keyword_conditions) + ")")

                sql = f"""
                    SELECT id, title, category, description, location_name,
                           latitude, longitude, image_url, details_json
                    FROM tourist_spots
                    WHERE {' AND '.join(query_parts)}
                    LIMIT 8
                """
                result = conn.execute(text(sql), params)
                return [dict(row._mapping) for row in result]

        except Exception as e:
            logger.error(f"AI Database retrieval failed: {e}")
            return []

    def generate_ai_answer(self, user_query: str, spots: List[Dict], pdf_context: str) -> str:
        """Step 3: LLM synthesizes answer from both Database records and PDF guides."""
        spots_text = []
        for i, spot in enumerate(spots[:3], 1):
            details = spot.get('details_json', {})
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except:
                    details = {}

            spots_text.append(
                f"Spot {i}: {spot.get('title')} ({spot.get('category')}) - Location: {spot.get('location_name')} - Rating: {details.get('rating', 'N/A')}/5 - Price: {details.get('price_range', 'N/A')} - {spot.get('description')}"
            )

        prompt = f"""You are CoxBot, a friendly local travel guide for Cox's Bazar.
User asked: "{user_query}"

=== INFORMATION FROM DATABASE RECORDS ===
{'\n'.join(spots_text) if spots_text else "No specific database matches found."}

=== INFORMATION FROM OFFICIAL PDF GUIDES ===
{pdf_context if pdf_context else "No specific PDF matches found."}

Instructions:
- Synthesize the information from both sources naturally and warmly (3-5 sentences).
- Highlight the best matching spots or details.
- Use ৳ for prices (e.g. ৳500).
- If neither source has the answer, offer helpful general knowledge about Cox's Bazar.

Your response:"""

        try:
            response = ollama.chat(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}]
            )
            return response["message"]["content"]
        except Exception as e:
            logger.error(f"AI Answer generation failed: {e}")
            if spots:
                return f"I found {len(spots)} great matching options for you below!"
            return "I couldn't find exact matches for your request. Try asking about specific hotels, restaurants, or tourist spots in Cox's Bazar!"

    def conversational_search(self, user_query: str) -> Dict:
        """Complete Ask AI Pipeline: Intent → SQL Search + PDF RAG Retrieval → Unified LLM Answer."""
        try:
            # 1. LLM understands intent
            intent = self.understand_query(user_query)
            logger.info(f"AI Intent: {intent}")

            # 2. Retrieve from Database across columns
            raw_spots = self.search_database_by_intent(intent)
            logger.info(f"Retrieved {len(raw_spots)} spots from Database")

            # 3. Retrieve from PDF RAG vector store simultaneously
            pdf_context = ""
            try:
                retrieved_docs = rag_service.retrieve(user_query, top_k=3)
                if retrieved_docs:
                    pdf_context = "\n\n".join([f"[Source: {d['source']}, Page {d['page']}]\n{d['content']}" for d in retrieved_docs])
                    logger.info(f"Retrieved {len(retrieved_docs)} chunks from PDF RAG")
            except Exception as e:
                logger.error(f"PDF RAG retrieval failed in smart search: {e}")

            # Enrich database records for frontend card display
            enriched_spots = []
            for spot in raw_spots:
                details = spot.get('details_json')
                if isinstance(details, str):
                    try:
                        details = json.loads(details)
                    except:
                        details = {}

                enriched_spots.append({
                    "id": spot.get('id'),
                    "title": spot.get('title'),
                    "category": spot.get('category'),
                    "description": spot.get('description'),
                    "location_name": spot.get('location_name'),
                    "image_url": spot.get('image_url'),
                    "rating": details.get('rating') if isinstance(details, dict) else None,
                    "price_range": details.get('price_range') if isinstance(details, dict) else None,
                    "google_maps_url": f"https://www.google.com/maps?q={spot.get('latitude')},{spot.get('longitude')}" if spot.get('latitude') else ""
                })

            # 4. LLM generates unified answer combining Database records & PDF contents
            ai_answer = self.generate_ai_answer(user_query, raw_spots, pdf_context)

            return {
                "query": user_query,
                "intent": intent,
                "ai_answer": ai_answer,
                "matched_spots": enriched_spots,
                "total_found": len(enriched_spots)
            }
        except Exception as e:
            logger.error(f"Conversational search error: {e}")
            return {
                "query": user_query,
                "intent": {},
                "ai_answer": "Sorry, I encountered an error processing your search request.",
                "matched_spots": [],
                "total_found": 0
            }


smart_search_service = SmartSearchService()