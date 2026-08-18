# app/services/booking_service.py - IMPROVED VERSION
# Better booking intent detection

import logging
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.tourist_spot import HotelBooking, TouristSpot
import json
import re

logger = logging.getLogger(__name__)


class HotelBookingService:
    """Handle hotel bookings from chatbot"""

    def __init__(self):
        pass

    def detect_booking_intent(self, message: str) -> bool:
        """
        Check if user wants to book a hotel

        ✅ IMPROVED: Now also detects booking data patterns!

        Keywords: book, booking, reserve, reservation, check in,
        check out, room, stay, accommodation, available, when

        Also detects: name + email + phone + dates pattern
        """
        # === METHOD 1: Keyword detection ===
        keywords = [
            "book", "booking", "reserve", "reservation",
            "check in", "check out", "room", "stay",
            "accommodation", "available", "when", "how many",
            "need room", "want room", "looking for", "need hotel"
        ]
        if any(kw in message.lower() for kw in keywords):
            return True

        # === METHOD 2: Pattern detection (NEW!) ===
        # If message contains: name + email + phone + dates
        # Then it's probably booking data!

        # Check for email
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        has_email = bool(re.search(email_pattern, message))

        # Check for phone (Bangladesh format)
        phone_pattern = r'\+?88\d{10,11}|01\d{9}'
        has_phone = bool(re.search(phone_pattern, message))

        # Check for date pattern (YYYY-MM-DD)
        date_pattern = r'\d{4}-\d{2}-\d{2}'
        dates = re.findall(date_pattern, message)
        has_dates = len(dates) >= 2  # Need at least 2 dates (check-in, check-out)

        # Check for name-like pattern (words with capital letters)
        name_pattern = r'[A-Z][a-z]+(?:\s[A-Z][a-z]+)*'
        has_name = bool(re.search(name_pattern, message))

        # ✅ If has email + phone + dates (+ optional name), it's booking data!
        if has_email and has_phone and has_dates:
            logger.info("🏨 Booking data pattern detected!")
            return True

        # ✅ Strict version: Need at least 3 of the 4
        booking_signals = sum([has_email, has_phone, has_dates, has_name])
        if booking_signals >= 3:
            logger.info(f"🏨 Booking data detected ({booking_signals}/4 signals)")
            return True

        return False

    def extract_booking_info(self, message: str) -> dict:
        """
        Extract booking information from user message

        Looks for: dates, number of rooms, guest count, email, phone
        """
        info = {
            "check_in": None,
            "check_out": None,
            "num_rooms": 1,
            "num_guests": 1,
            "guest_name": None,
            "guest_email": None,
            "guest_phone": None,
        }

        # Extract email
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        email_match = re.search(email_pattern, message)
        if email_match:
            info["guest_email"] = email_match.group(0)

        # Extract phone (Bangladesh format)
        phone_pattern = r'\+?88\d{10,11}|01\d{9}'
        phone_match = re.search(phone_pattern, message)
        if phone_match:
            info["guest_phone"] = phone_match.group(0)

        # Extract name (words before @, or capital words at start)
        name_pattern = r'([A-Z][a-z]+(?:\s[A-Z][a-z]+)*)'
        name_match = re.search(name_pattern, message)
        if name_match:
            potential_name = name_match.group(0)
            # Make sure it's not part of a sentence
            if len(potential_name.split()) <= 3:
                info["guest_name"] = potential_name

        # Extract dates (YYYY-MM-DD format)
        date_pattern = r'\d{4}-\d{2}-\d{2}'
        dates = re.findall(date_pattern, message)
        if len(dates) > 0:
            info["check_in"] = dates[0]
        if len(dates) > 1:
            info["check_out"] = dates[1]

        # Extract number of rooms
        if "2 room" in message or "two room" in message:
            info["num_rooms"] = 2
        elif "3 room" in message or "three room" in message:
            info["num_rooms"] = 3

        # Extract number of guests
        if "2 guest" in message or "2 person" in message:
            info["num_guests"] = 2
        elif "3 guest" in message or "3 person" in message:
            info["num_guests"] = 3
        elif "4 guest" in message or "family" in message.lower():
            info["num_guests"] = 4

        return info

    def create_booking(
            self,
            hotel_id: int,
            guest_name: str,
            guest_email: str,
            guest_phone: str,
            check_in: datetime,
            check_out: datetime,
            num_rooms: int = 1,
            num_guests: int = 1,
            special_requests: str = "",
            db: Session = None
    ) -> dict:
        """
        Create a hotel booking

        Returns: Dict with booking details or error
        """
        try:
            if not db:
                from app.core.database import get_db
                db = next(get_db())

            # Get hotel details
            hotel = db.query(TouristSpot).filter(
                TouristSpot.id == hotel_id
            ).first()

            if not hotel:
                return {"success": False, "error": "Hotel not found"}

            # Validate dates
            if check_in >= check_out:
                return {"success": False, "error": "Check-out date must be after check-in date"}

            # Calculate nights and price
            nights = (check_out - check_in).days

            # Get price per night from hotel details
            price_per_night = 5000  # Default: 5000 Taka

            if hotel.details_json:
                try:
                    details = json.loads(hotel.details_json) if isinstance(hotel.details_json,
                                                                           str) else hotel.details_json
                    price_range = details.get("price_range", "")

                    # Extract first price from range like "৳2500 - ৳5000"
                    if "৳" in price_range:
                        price_text = price_range.split("৳")[1].split()[0]
                        try:
                            price_per_night = int(price_text)
                        except:
                            pass
                except:
                    pass

            total_price = price_per_night * nights * num_rooms

            # Create booking
            booking = HotelBooking(
                hotel_id=hotel_id,
                guest_name=guest_name,
                guest_email=guest_email,
                guest_phone=guest_phone,
                check_in=check_in,
                check_out=check_out,
                num_rooms=num_rooms,
                num_guests=num_guests,
                total_price=total_price,
                special_requests=special_requests,
                status="confirmed"
            )

            db.add(booking)
            db.commit()
            db.refresh(booking)

            logger.info(f"✅ Booking created: #{booking.id}")

            return {
                "success": True,
                "booking_id": booking.id,
                "hotel_name": hotel.title,
                "check_in": check_in.strftime("%Y-%m-%d"),
                "check_out": check_out.strftime("%Y-%m-%d"),
                "num_rooms": num_rooms,
                "num_guests": num_guests,
                "nights": nights,
                "total_price": total_price,
                "message": f"✅ Booking confirmed! Booking ID: #{booking.id}\n Hotel: {hotel.title}\n Dates: {check_in.strftime('%Y-%m-%d')} to {check_out.strftime('%Y-%m-%d')}\n Total: ৳{total_price}"
            }

        except Exception as e:
            logger.error(f"Booking creation failed: {e}")
            return {"success": False, "error": str(e)}

    def get_booking(self, booking_id: int, db: Session = None) -> dict:
        """Get booking details"""
        try:
            if not db:
                from app.core.database import get_db
                db = next(get_db())

            booking = db.query(HotelBooking).filter(
                HotelBooking.id == booking_id
            ).first()

            if not booking:
                return {"error": "Booking not found"}

            return {
                "id": booking.id,
                "hotel_name": booking.hotel.title,
                "guest_name": booking.guest_name,
                "guest_email": booking.guest_email,
                "check_in": booking.check_in.strftime("%Y-%m-%d"),
                "check_out": booking.check_out.strftime("%Y-%m-%d"),
                "num_rooms": booking.num_rooms,
                "num_guests": booking.num_guests,
                "total_price": booking.total_price,
                "status": booking.status,
                "created_at": booking.created_at.strftime("%Y-%m-%d %H:%M:%S")
            }
        except Exception as e:
            logger.error(f"Get booking failed: {e}")
            return {"error": str(e)}

    def cancel_booking(self, booking_id: int, db: Session = None) -> dict:
        """Cancel a booking"""
        try:
            if not db:
                from app.core.database import get_db
                db = next(get_db())

            booking = db.query(HotelBooking).filter(
                HotelBooking.id == booking_id
            ).first()

            if not booking:
                return {"error": "Booking not found"}

            booking.status = "cancelled"
            db.commit()

            return {"success": True, "message": f"Booking #{booking_id} cancelled"}
        except Exception as e:
            logger.error(f"Cancel booking failed: {e}")
            return {"error": str(e)}


# Initialize global service
booking_service = HotelBookingService()

__all__ = ['booking_service', 'HotelBookingService']