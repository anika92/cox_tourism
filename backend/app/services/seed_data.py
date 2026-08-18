# app/services/seed_data.py

import json
from datetime import datetime
from app.core.database import SessionLocal, engine, Base
from app.models.tourist_spot import TouristSpot, HotelBooking
from app.services.ai_service import ai_service

SEED_SPOTS = [
    # --- HOTELS & RESORTS ---
    {
        "title": "Sayeman Beach Resort",
        "category": "Hotel",
        "description": "Luxury 5-star oceanfront hotel offering infinity pool, sea-view suite rooms, private beach access, and multi-cuisine fine dining.",
        "location_name": "Marine Drive, Kolatoli, Cox's Bazar",
        "latitude": 21.4172, "longitude": 91.9750,
        "image_url": "https://images.unsplash.com/photo-1566073771259-6a8506099945",
        "details_json": {"price_range": "৳9,000 - ৳25,000", "rating": 4.9,
                         "amenities": ["Pool", "Breakfast", "Sea View"]}
    },
    {
        "title": "Ocean Paradise Hotel & Resort",
        "category": "Hotel",
        "description": "Popular 4-star hotel near Kolatoli beach with rooftop pool, spa, spacious family rooms, and grand buffet breakfast.",
        "location_name": "Kolatoli Road, Cox's Bazar",
        "latitude": 21.4195, "longitude": 91.9772,
        "image_url": "https://images.unsplash.com/photo-1582719508461-905c673771fd",
        "details_json": {"price_range": "৳5,000 - ৳14,000", "rating": 4.7, "amenities": ["Rooftop Pool", "Buffet"]}
    },
    {
        "title": "Sundar Ghar",
        "category": "Food",
        "description": "A hidden gem tucked away in a quiet alley near the bustling streets of Cox's Bazar. Features traditional Bengali cuisine with modern twists like Mishti Doi, Shorshe Ilish, and Roshogolla, complete with traditional music and an impressive vintage collection.",
        "location_name": "Cox's Bazar",
        "latitude": 21.4272,
        "longitude": 91.9789,
        "image_url": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5",
        "details_json": {
            "price_range": "৳300 - ৳1,000",
            "rating": 4.9,
            "special_features": ["Traditional Music", "Vintage Collection"],
            "must_try": ["Mishti Doi", "Shorshe Ilish", "Roshogolla"]
        }
    },
    {
        "title": "Mermaid Beach Resort",
        "category": "Hotel",
        "description": "Eco-friendly luxury beach bungalow resort surrounded by nature, private cottages, and secluded calm beach front.",
        "location_name": "Pechar Dwip, Cox's Bazar",
        "latitude": 21.3120, "longitude": 92.0350,
        "image_url": "https://images.unsplash.com/photo-1540541338287-41700207dee6",
        "details_json": {"price_range": "৳12,000 - ৳30,000", "rating": 4.8,
                         "amenities": ["Eco Cottage", "Private Beach"]}
    },

    # --- FOOD & RESTAURANTS ---
    {
        "title": "Poushee Restaurant",
        "category": "Food",
        "description": "Authentic local Bengali cuisine restaurant famous for fresh Loitta Shutki Bhorta, Rupchanda fish fry, and traditional curries.",
        "location_name": "Hotel Motel Zone, Cox's Bazar",
        "latitude": 21.4272, "longitude": 91.9789,
        "image_url": "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4",
        "details_json": {"price_range": "৳300 - ৳800", "popular_item": "Shutki Bhorta", "rating": 4.8}
    },
    {
        "title": "Sugandha Beach BBQ Street Market",
        "category": "Food",
        "description": "Open night beach market serving freshly grilled seafood BBQ including red snapper, king crab, lobster, and squid.",
        "location_name": "Sugandha Beach, Cox's Bazar",
        "latitude": 21.4231, "longitude": 91.9712,
        "image_url": "https://images.unsplash.com/photo-1555396273-367ea4eb4db5",
        "details_json": {"price_range": "৳200 - ৳1,200", "popular_item": "Live Fish BBQ", "rating": 4.6}
    },
    {
        "title": "EFC - Live Fish Restaurant",
        "category": "Food",
        "description": "Family seafood dining restaurant specializing in live coral, crab, and prawn preparations right before cooking.",
        "location_name": "Kolatoli Road, Cox's Bazar",
        "latitude": 21.4210, "longitude": 91.9760,
        "image_url": "https://images.unsplash.com/photo-1534422298391-e4f8c172dddb",
        "details_json": {"price_range": "৳500 - ৳1,500", "popular_item": "Butter Garlic Prawn", "rating": 4.5}
    },

    # --- ATTRACTIONS & LOCATIONS ---
    {
        "title": "Inani Coral Beach",
        "category": "Location",
        "description": "Pristine white sand beach famous for unique black coral boulders, crystal clear calm water, and quiet sunset walks.",
        "location_name": "Inani, Ukhia",
        "latitude": 21.1908, "longitude": 92.0461,
        "image_url": "https://images.unsplash.com/photo-1600378822002-3151eb231bb8",
        "details_json": {"best_time": "Low Tide", "rating": 4.7}
    },
    {
        "title": "Marine Drive Road",
        "category": "Location",
        "description": "Breathtaking 80km scenic coastal highway running parallel to the ocean with lush green hills on the other side.",
        "location_name": "Cox's Bazar to Teknaf",
        "latitude": 21.3500, "longitude": 92.0500,
        "image_url": "https://images.unsplash.com/photo-1507525428034-b723cf961d3e",
        "details_json": {"best_time": "Sunset Drive", "rating": 4.9}
    },

    # --- ACTIVITIES & GUIDES ---
    {
        "title": "Daria Nagar Parasailing Point",
        "category": "Activity",
        "description": "Thrilling water sports point offering parasailing, sea truck rides, and jet ski adventures over the Bay of Bengal.",
        "location_name": "Daria Nagar, Marine Drive",
        "latitude": 21.3789, "longitude": 92.0123,
        "image_url": "https://images.unsplash.com/photo-1522008342704-6b265b543c46",
        "details_json": {"price_range": "৳1,500 - ৳2,500", "rating": 4.8}
    },
    {
        "title": "Master Guide Rahat",
        "category": "Tour Guide",
        "description": "Experienced local guide for personalized itineraries, hidden waterfall trekking, and Moheshkhali island trip.",
        "location_name": "Cox's Bazar Region",
        "latitude": 21.4333, "longitude": 91.9833,
        "image_url": "https://images.unsplash.com/photo-1534528741775-53994a69daeb",
        "details_json": {"daily_rate": "৳1,500", "languages": ["Bengali", "English"]}
    }
]


def seed_database(db):
    """Clears old records and populates database with fresh seed data and vector embeddings."""
    try:
        print("🧹 Clearing existing tourist spots...")
        db.query(TouristSpot).delete()
        db.commit()

        print("🌱 Seeding database with initial Cox's Bazar data and AI embeddings...")
        for data in SEED_SPOTS:
            text_to_embed = f"{data['title']} - {data['category']}: {data['description']} located at {data['location_name']}"

            # Generate AI text vector embedding
            vector = ai_service.generate_text_embedding(text_to_embed)

            spot = TouristSpot(
                title=data["title"],
                category=data["category"],
                description=data["description"],
                location_name=data["location_name"],
                latitude=data["latitude"],
                longitude=data["longitude"],
                image_url=data["image_url"],
                details_json=json.dumps(data["details_json"]),  # ⚠️ Fixed: Converted dict to JSON string for Text column
                text_vector=vector
            )
            db.add(spot)

        db.commit()
        total_spots = db.query(TouristSpot).count()
        print(f"✅ Seeding completed! Total spots in database: {total_spots}")

    except Exception as e:
        print(f"❌ Error during seeding: {e}")
        db.rollback()


def seed_database_if_empty(db):
    """Compatibility wrapper that seeds only if the database is empty."""
    if db.query(TouristSpot).count() == 0:
        print("🌱 Database is empty. Running initial seeding...")
        seed_database(db)
    else:
        print(f"📊 Database already has {db.query(TouristSpot).count()} records. Skipping automatic seeding.")


if __name__ == "__main__":
    from sqlalchemy.orm import Session
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()