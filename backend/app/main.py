import base64
import io
import json
import logging
from datetime import datetime
from typing import Any, Dict, List

import ollama
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

# Database & Internal Imports
from app.core.database import Base, engine, get_db
from app.models.tourist_spot import TouristSpot, HotelBooking
from app.routers import chat
from app.schemas.spot import TouristSpotResponse
from app.services.ai_service import ai_service
from app.services.booking_service import booking_service
from app.services.chat_service import chat_service
from app.services.rag_service import rag_service
from app.services.seed_data import seed_database_if_empty
from app.services.smart_search_service import smart_search_service
from app.services.vision_service import vision_service

Base.metadata.create_all(bind=engine)
# Configure Logger
logger = logging.getLogger(__name__)

# Create Routers
booking_router = APIRouter(prefix="/api/v1/bookings", tags=["bookings"])

# Create Main FastAPI App
app = FastAPI(
    title="Cox's Bazar AI Tourism System",
    description="Smart Hybrid Category Search, Image Upload Vector Matching, GPS Proximity, and Ollama AI Engine",
    version="2.3.0"
)

# ------------------------------------------------------------------
# 1. CORS Middleware Configuration
# ------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------
# 2. Register Routers
# ------------------------------------------------------------------
app.include_router(chat.router)
app.include_router(booking_router)


@app.get("/")
def read_root():
    return {"message": "Welcome to Cox's Bazar AI Tourism System. Chatbot and RAG are active!"}


# ------------------------------------------------------------------
# 3. Startup Tasks (Pgvector & Table Initialization)
# ------------------------------------------------------------------
@app.on_event("startup")
def startup_event():
    try:
        with engine.connect() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
            conn.commit()

        Base.metadata.create_all(bind=engine)

        db = next(get_db())
        seed_database_if_empty(db)
        print("✅ Startup tasks completed successfully: Pgvector active & DB seeded.")
    except Exception as e:
        print(f"⚠️ Startup Warning: {e}")


# ------------------------------------------------------------------
# 4. Enhanced Bilingual Category Mapping
# ------------------------------------------------------------------
CATEGORY_MAP = {
    "hotel": ["Hotel", "Resort"],
    "resort": ["Hotel", "Resort"],
    "stay": ["Hotel", "Resort"],
    "accommodation": ["Hotel", "Resort"],
    "room": ["Hotel", "Resort"],
    "food": ["Food", "Restaurant"],
    "eat": ["Food", "Restaurant"],
    "restaurant": ["Food", "Restaurant"],
    "bbq": ["Food", "Restaurant"],
    "seafood": ["Food", "Restaurant"],
    "dinner": ["Food", "Restaurant"],
    "lunch": ["Food", "Restaurant"],
    "entertainment": ["Activity", "Location"],
    "activity": ["Activity"],
    "fun": ["Activity", "Location"],
    "sports": ["Activity"],
    "beach": ["Location", "Activity"],
    "sea": ["Location", "Activity"],
    "waterfall": ["Location", "Activity"],
    "guide": ["Tour Guide"],
    "tour guide": ["Tour Guide"],
    "person": ["Tour Guide"]
}


# ------------------------------------------------------------------
# 5. API ENDPOINTS - CLEANED & OPTIMIZED
# ------------------------------------------------------------------

# ===== GET ENDPOINTS =====

@app.get("/api/v1/spots")
def get_all_spots(db: Session = Depends(get_db)):
    """Get all tourist spots"""
    try:
        spots = db.query(TouristSpot).all()
        return [TouristSpotResponse.model_validate(s).model_dump() for s in spots]
    except Exception as e:
        logger.error(f"Get all spots error: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch spots")


@app.get("/api/v1/spots/by-category")
def get_spots_by_category(
    category: str = Query(..., description="Category: Hotel, Food, Location, Activity"),
    limit: int = Query(12, description="Max results"),
    db: Session = Depends(get_db)
) -> List[Dict[str, Any]]:
    """Filter tourist spots by category"""
    try:
        results = db.query(TouristSpot).filter(
            TouristSpot.category.ilike(f"%{category}%")
        ).order_by(TouristSpot.title).limit(limit).all()

        if results:
            return [TouristSpotResponse.model_validate(s).model_dump() for s in results]

        results = db.query(TouristSpot).filter(
            or_(
                TouristSpot.title.ilike(f"%{category}%"),
                TouristSpot.description.ilike(f"%{category}%")
            )
        ).limit(limit).all()

        return [TouristSpotResponse.model_validate(s).model_dump() for s in results]

    except Exception as e:
        logger.error(f"Category search error: {e}")
        raise HTTPException(status_code=500, detail=f"Category search failed: {str(e)}")


@app.get("/api/v1/spots/nearby")
def get_nearby_spots(
    lat: float = Query(..., description="User's Latitude"),
    lon: float = Query(..., description="User's Longitude"),
    radius_km: float = Query(5.0, description="Search radius in kilometers"),
    db: Session = Depends(get_db)
) -> List[Dict[str, Any]]:
    """Get nearby spots within specified radius"""
    try:
        raw_query = text("""
            SELECT * FROM (
                SELECT *, 
                    ( 6371 * acos( 
                        least(1.0, greatest(-1.0, 
                            cos( radians(:lat) ) * cos( radians(latitude) ) * 
                            cos( radians(longitude) - radians(:lon) ) + 
                            sin( radians(:lat) ) * sin( radians(latitude) )
                        ))
                    ) ) AS distance 
                FROM tourist_spots
            ) AS spots_with_distance
            WHERE distance <= :radius
            ORDER BY distance ASC
            LIMIT 10;
        """)

        results = db.execute(raw_query, {"lat": lat, "lon": lon, "radius": radius_km}).mappings().all()
        return [dict(row) for row in results]
    except Exception as e:
        logger.error(f"Nearby search error: {e}")
        raise HTTPException(status_code=500, detail="Failed to fetch nearby spots")


@app.get("/api/v1/stats/categories")
def get_category_stats(db: Session = Depends(get_db)) -> Dict[str, int]:
    """Get count of spots per category"""
    try:
        stats = db.query(
            TouristSpot.category,
            func.count(TouristSpot.id).label('count')
        ).group_by(TouristSpot.category).all()

        return {category: count for category, count in stats if category}

    except Exception as e:
        logger.error(f"Stats error: {e}")
        return {}


@app.get("/api/v1/ask-ai")
async def ask_ai_fast(
    question: str = Query(..., description="User's question"),
    lang: str = Query("auto", description="Language: en, bn, or auto")
):
    """Fast AI assistant - reads from RAG PDFs + PostgreSQL database"""
    try:
        answer = chat_service.generate_response(
            user_message=question,
            lang=lang
        )
        return {
            "question": question,
            "ai_answer": answer,
            "success": True
        }
    except Exception as e:
        logger.error(f"AI Assistant error: {e}")
        return {
            "question": question,
            "ai_answer": "Sorry, I encountered an error. Please try asking about specific places in Cox's Bazar.",
            "success": False
        }


@app.get("/api/v1/search/conversational")
async def conversational_search(
    query: str = Query(..., description="Natural language query")
):
    """AI-powered conversational search"""
    try:
        result = smart_search_service.conversational_search(query)
        return result
    except Exception as e:
        logger.error(f"Conversational search failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/filter-search")
def filter_search_v1(q: str = Query("", description="Search query")):
    """Simple text search - returns matching spots with images"""
    try:
        results = smart_search_service.direct_filter_search(q)
        return {
            "matched_spots": results,
            "total_found": len(results),
            "success": True
        }
    except Exception as e:
        logger.error(f"Filter search error: {e}")
        return {
            "matched_spots": [],
            "total_found": 0,
            "success": False,
            "error": str(e)
        }


# ===== POST ENDPOINTS =====

@app.post("/api/v1/ingest")
def ingest_pdfs():
    """Force re-ingestion of all PDFs"""
    try:
        count = rag_service.ingest_pdfs()
        return {"message": f"Ingested {count} chunks from PDFs", "success": True}
    except Exception as e:
        logger.error(f"Ingestion error: {e}")
        raise HTTPException(status_code=500, detail="PDF ingestion failed")


@app.post("/api/v1/search/image/smart")
async def smart_image_search(
    file: UploadFile = File(...),
    question: str = Query("", description="Your question about the image"),
    limit: int = Query(5, description="Max matches to return")
):
    """Enhanced AI Vision search using neural networks"""
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    contents = await file.read()

    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 10MB)")

    try:
        result = vision_service.analyze_image(
            image_bytes=contents,
            user_question=question
        )
        return result
    except Exception as e:
        logger.error(f"Vision search failed: {e}")
        raise HTTPException(status_code=500, detail=f"Vision search failed: {str(e)}")


@app.post("/api/v1/upload/analyze")
async def analyze_only(
    file: UploadFile = File(...),
    question: str = Query("", description="Optional question")
):
    """Analyze image with AI vision - no DB search"""
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    contents = await file.read()

    try:
        result = ai_service.analyze_image(contents, question)
        return result
    except Exception as e:
        logger.error(f"Image analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/search/image")
async def search_by_image(
    file: UploadFile = File(...),
    limit: int = 3,
    db: Session = Depends(get_db)
):
    """Legacy image search endpoint with vision analysis"""
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File uploaded must be an image.")

    contents = await file.read()

    vision_description = "AI Vision analysis unavailable."
    try:
        image_base64 = base64.b64encode(contents).decode('utf-8')
        vision_response = ollama.chat(
            model="llava",
            messages=[
                {
                    "role": "user",

                   "content": "Describe this image in detail within the context of Cox's Bazar tourism.",
                    "images": [image_base64]
                }
            ]
        )
        vision_description = vision_response["message"]["content"]
    except Exception as e:
        logger.error(f"AI Vision error: {e}")

    try:
        image = Image.open(io.BytesIO(contents)).convert("RGB")
        detected_category = ai_service.predict_image_category(image)
        image_vector = ai_service.generate_image_embedding(image)
        distance_expr = TouristSpot.image_vector.cosine_distance(image_vector)

        category_matches = (
            db.query(TouristSpot)
            .filter(TouristSpot.category.ilike(f"%{detected_category}%"))
            .order_by(distance_expr)
            .limit(limit)
            .all()
        )

        matched_spots = category_matches if category_matches else db.query(TouristSpot).order_by(distance_expr).limit(limit).all()
        spot_responses = [TouristSpotResponse.model_validate(s).model_dump() for s in matched_spots]
    except Exception as e:
        logger.error(f"Database matching error: {e}")
        spot_responses = []

    return {
        "ai_vision_details": vision_description,
        "matched_spots": spot_responses
    }


@app.post("/api/v1/ask-ai")
def ask_ai_post(payload: dict):
    """POST endpoint for Ask AI"""
    try:
        query = payload.get("query", "")
        response = smart_search_service.conversational_search(query)
        return response
    except Exception as e:
        logger.error(f"Ask AI error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/chat")
async def chat_endpoint(
    message: str = Query(..., description="User message"),
    lang: str = Query("auto", description="Language: en, bn, or auto"),
    db: Session = Depends(get_db)
):
    """💬 Chat endpoint with booking support"""
    try:
        result = chat_service.generate_response(message, lang, db=db)
        return result
    except Exception as e:
        logger.error(f"Chat error: {e}")
        return {
            "response": "Sorry, I encountered an error.",
            "intent": "error",
            "booking": None
        }


@app.post("/api/v1/chat/booking-confirm")
async def confirm_booking(
    hotel_id: int = Query(...),
    guest_name: str = Query(...),
    guest_email: str = Query(...),
    guest_phone: str = Query(...),
    check_in: str = Query(...),
    check_out: str = Query(...),
    num_rooms: int = Query(1),
    num_guests: int = Query(1),
    special_requests: str = Query(""),
    lang: str = Query("en"),
    db: Session = Depends(get_db)
):
    """🏨 Confirm booking from chatbot"""
    try:
        check_in_dt = datetime.strptime(check_in, "%Y-%m-%d")
        check_out_dt = datetime.strptime(check_out, "%Y-%m-%d")

        result = booking_service.create_booking(
            hotel_id=hotel_id,
            guest_name=guest_name,
            guest_email=guest_email,
            guest_phone=guest_phone,
            check_in=check_in_dt,
            check_out=check_out_dt,
            num_rooms=num_rooms,
            num_guests=num_guests,
            special_requests=special_requests,
            db=db
        )

        if isinstance(result, dict) and result.get("success"):
            booking_id = result.get("booking_id")
            if lang == "bn":
                return {
                    "response": f"✅ আপনার বুকিং নিশ্চিত হয়েছে! বুকিং আইডি: #{booking_id}",
                    "booking_id": booking_id,
                    "success": True
                }
            else:
                return {
                    "response": f"✅ Your booking is confirmed! Booking ID: #{booking_id}",
                    "booking_id": booking_id,
                    "success": True
                }
        return result

    except Exception as e:
        logger.error(f"Booking confirm error: {e}")
        return {"success": False, "error": str(e)}


# ===== LEGACY ENDPOINTS =====

@app.get("/api/filter-search")
def filter_search(q: str = ""):
    """Legacy endpoint - use /api/v1/filter-search instead"""
    try:
        results = smart_search_service.direct_filter_search(q)
        return {"matched_spots": results}
    except Exception as e:
        logger.error(f"Filter search error: {e}")
        return {"matched_spots": []}


# ==================================================================
# BOOKING ROUTER ENDPOINTS
# ==================================================================

@booking_router.post("/create")
async def create_booking(
    hotel_id: int = Query(..., description="Hotel ID"),
    guest_name: str = Query(..., description="Guest full name"),
    guest_email: str = Query(..., description="Guest email"),
    guest_phone: str = Query(..., description="Guest phone (+880...)"),
    check_in: str = Query(..., description="Check-in date (YYYY-MM-DD)"),
    check_out: str = Query(..., description="Check-out date (YYYY-MM-DD)"),
    num_rooms: int = Query(1, description="Number of rooms"),
    num_guests: int = Query(1, description="Number of guests"),
    special_requests: str = Query("", description="Special requests"),
    db: Session = Depends(get_db)
):
    """🏨 Create hotel booking through chatbot"""
    try:
        check_in_dt = datetime.strptime(check_in, "%Y-%m-%d")
        check_out_dt = datetime.strptime(check_out, "%Y-%m-%d")

        result = booking_service.create_booking(
            hotel_id=hotel_id,
            guest_name=guest_name,
            guest_email=guest_email,
            guest_phone=guest_phone,
            check_in=check_in_dt,
            check_out=check_out_dt,
            num_rooms=num_rooms,
            num_guests=num_guests,
            special_requests=special_requests,
            db=db
        )
        return result
    except ValueError as e:
        logger.error(f"Invalid date format: {e}")
        return {"success": False, "error": "Invalid date format. Use YYYY-MM-DD"}
    except Exception as e:
        logger.error(f"Booking creation error: {e}")
        return {"success": False, "error": str(e)}


@booking_router.get("/{booking_id}")
async def get_booking(booking_id: int, db: Session = Depends(get_db)):
    """📋 Get booking details by ID"""
    try:
        result = booking_service.get_booking(booking_id, db)
        return result
    except Exception as e:
        logger.error(f"Get booking error: {e}")
        return {"error": str(e)}


@booking_router.get("/user/{guest_email}")
async def get_user_bookings(guest_email: str, db: Session = Depends(get_db)):
    """📋 Get all bookings for a user by email"""
    try:
        bookings = db.query(HotelBooking).filter(
            HotelBooking.guest_email == guest_email
        ).all()

        return {
            "bookings": [
                {
                    "id": b.id,
                    "hotel_name": b.hotel.title if b.hotel else "Unknown",
                    "check_in": b.check_in.strftime("%Y-%m-%d"),
                    "check_out": b.check_out.strftime("%Y-%m-%d"),
                    "total_price": b.total_price,
                    "status": getattr(b, 'status', 'confirmed')
                }
                for b in bookings
            ],
            "total": len(bookings)
        }
    except Exception as e:
        logger.error(f"Get user bookings error: {e}")
        return {"error": str(e)}


@booking_router.put("/{booking_id}/cancel")
async def cancel_booking(booking_id: int, db: Session = Depends(get_db)):
    """❌ Cancel a booking"""
    try:
        result = booking_service.cancel_booking(booking_id, db)
        return result
    except Exception as e:
        logger.error(f"Cancel booking error: {e}")
        return {"error": str(e)}


@booking_router.get("/stats/summary")
async def booking_stats(db: Session = Depends(get_db)):
    """📊 Get booking statistics"""
    try:
        total = db.query(HotelBooking).count()
        confirmed = db.query(HotelBooking).filter(
            HotelBooking.status == "confirmed"
        ).count() if hasattr(HotelBooking, 'status') else total
        cancelled = db.query(HotelBooking).filter(
            HotelBooking.status == "cancelled"
        ).count() if hasattr(HotelBooking, 'status') else 0

        total_revenue = db.query(HotelBooking).filter(
            HotelBooking.status == "confirmed" if hasattr(HotelBooking, 'status') else True
        ).with_entities(func.sum(HotelBooking.total_price)).scalar() or 0

        return {
            "total_bookings": total,
            "confirmed": confirmed,
            "cancelled": cancelled,
            "total_revenue": total_revenue
        }
    except Exception as e:
        logger.error(f"Booking stats error: {e}")
        return {"error": str(e)}

    @app.get("/api/v1/search/simple")
    def simple_text_search(
            query: str = Query(...),
            limit: int = Query(12),
            db: Session = Depends(get_db)
    ) -> Dict[str, Any]:
        """
        Simple search without complex AI processing
        Just returns filtered results with images
        """
        try:
            if not query or len(query.strip()) == 0:
                spots = db.query(TouristSpot).limit(limit).all()
            else:
                search_term = f"%{query.lower()}%"

                # Search in title first
                spots = db.query(TouristSpot).filter(
                    or_(
                        TouristSpot.title.ilike(search_term),
                        TouristSpot.description.ilike(search_term),
                        TouristSpot.category.ilike(search_term),
                        TouristSpot.location_name.ilike(search_term)
                    )
                ).limit(limit).all()

            matched_spots = [TouristSpotResponse.model_validate(s).model_dump() for s in spots]

            return {
                "query": query,
                "matched_spots": matched_spots,
                "total_found": len(matched_spots),
                "success": True
            }

        except Exception as e:
            logger.error(f"Simple search error: {e}")
            raise HTTPException(status_code=500, detail=str(e))