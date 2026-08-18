# app/s/tourist_spot.py

from datetime import datetime
from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from app.core.database import Base


class TouristSpot(Base):
    """Tourist spot  for Cox's Bazar with AI vector support"""

    __tablename__ = "tourist_spots"

    # Primary Key
    id = Column(Integer, primary_key=True, index=True)

    # Basic Information
    title = Column(String(255), nullable=False, index=True)
    category = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=True)
    location_name = Column(String(255), nullable=True, index=True)

    # Geographic Coordinates
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    # Media & Links
    image_url = Column(String(500), nullable=True)

    # Structured Data - Stored as Text (JSON string)
    details_json = Column(Text, nullable=True)

    # Vector Embeddings for AI Search
    text_vector = Column(Vector(384), nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)

    # Relationship to bookings
    bookings = relationship("HotelBooking", back_populates="hotel", cascade="all, delete-orphan")

    # Indexes
    __table_args__ = (
        Index('idx_category', 'category'),
        Index('idx_title', 'title'),
        Index('idx_location', 'location_name'),
    )

    def __repr__(self):
        return f"<TouristSpot {self.id}: {self.title}>"


class HotelBooking(Base):
    """Hotel booking """

    __tablename__ = "hotel_bookings"

    id = Column(Integer, primary_key=True, index=True)
    hotel_id = Column(Integer, ForeignKey("tourist_spots.id", ondelete="CASCADE"), nullable=False, index=True)
    guest_name = Column(String(255), nullable=False)
    guest_email = Column(String(255), nullable=False, index=True)
    guest_phone = Column(String(20), nullable=False)
    check_in = Column(DateTime, nullable=False)
    check_out = Column(DateTime, nullable=False)
    num_rooms = Column(Integer, default=1, nullable=False)
    num_guests = Column(Integer, default=1, nullable=False)
    total_price = Column(Float, nullable=False)
    status = Column(String(50), default="pending", nullable=False, index=True)
    special_requests = Column(String(1000), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    hotel = relationship("TouristSpot", back_populates="bookings")

    def __repr__(self):
        return f"<HotelBooking #{self.id}: {self.guest_name}>"