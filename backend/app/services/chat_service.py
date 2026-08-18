import logging
import os
from sqlalchemy import text
from app.core.database import engine
from app.services.rag_service import rag_service, db_rag, detect_language, language_instruction, fix_price_symbol
from app.services.booking_service import booking_service
from app.services.gemini_service import gemini_service
from dotenv import load_dotenv

# ✅ SWITCH TO GROQ INSTEAD OF OLLAMA
from groq import Groq

# Load environment
load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

logger = logging.getLogger(__name__)

# ✅ Use Groq's fastest model (mixtral is fast and free)
LLM_MODEL = "mixtral-8x7b-32768"  # Fast, accurate, free


class ChatService:
    """Conversational chatbot - combines RAG + DB + Booking support."""

    def __init__(self):
        self.rag = rag_service
        self.db = db_rag
        self.booking = booking_service

        if not groq_client:
            logger.error("❌ GROQ_API_KEY not configured! Chat will fail.")
        else:
            logger.info("✅ Groq API initialized for fast responses")

    def generate_response(
            self,
            user_message: str,
            lang: str = "auto",
            session_id: str = "1",
            db=None
    ) -> dict:
        """
        Main entry point - returns dict with response, intent, and optional booking.
        Compatible with both chat.py and main.py endpoints.
        ✅ Now uses Groq API instead of Ollama (10x faster)
        """
        try:
            # Step 1: Detect language
            if lang == "auto":
                detected_lang = detect_language(user_message)
            else:
                detected_lang = lang

            logger.info(f"📝 User: {user_message[:80]} | Lang: {detected_lang} | Session: {session_id}")

            # Step 2: Check for booking intent
            if self._is_booking_request(user_message):
                logger.info("🎫 Detected booking intent")
                booking_response = self._handle_booking(user_message, detected_lang, db)
                if booking_response:
                    return {
                        "response": booking_response,
                        "intent": "booking",
                        "booking": None
                    }

            # Step 3: Query both sources
            logger.info("🔍 Querying RAG and database...")
            pdf_answer = None
            db_answer = None

            try:
                logger.info("📚 Searching PDF/RAG documents...")
                pdf_answer = self.rag.generate_response(user_message, lang=detected_lang)
                if pdf_answer:
                    logger.info(f"✅ PDF RAG found: {pdf_answer[:100]}...")
            except Exception as e:
                logger.warning(f"⚠️ PDF RAG failed: {e}")

            try:
                logger.info("🗄️ Searching database...")
                db_answer = self.db.generate_response(user_message, lang=detected_lang)
                if db_answer:
                    logger.info(f"✅ DB found: {db_answer[:100]}...")
            except Exception as e:
                logger.warning(f"⚠️ DB RAG failed: {e}")

            # Step 4: Decide response
            logger.info("🤖 Generating final response with Groq...")

            if pdf_answer and db_answer:
                response = self._merge_answers(user_message, pdf_answer, db_answer, detected_lang)
            elif pdf_answer:
                response = fix_price_symbol(pdf_answer)
            elif db_answer:
                response = fix_price_symbol(db_answer)
            else:
                response = self._no_info_response(user_message, detected_lang)

            logger.info(f"✅ Response generated: {response[:100]}...")

            return {
                "response": response,
                "intent": "chat",
                "booking": None
            }

        except Exception as e:
            logger.error(f"❌ Chat service error: {e}", exc_info=True)
            return {
                "response": "Sorry, I encountered an error. Please try again.",
                "intent": "error",
                "booking": None
            }

    def _is_booking_request(self, message: str) -> bool:
        """Detect if user wants to book a hotel."""
        booking_keywords = [
            "book", "booking", "reserve", "reservation",
            "বুকিং", "রিজার্ভ", "আমি বুক করতে চাই"
        ]
        msg_lower = message.lower()
        return any(kw in msg_lower for kw in booking_keywords)

    def _handle_booking(self, user_message: str, lang: str, db) -> str:
        """Handle booking request."""
        if lang == "bn":
            return "আমি আপনাকে বুকিং করতে সাহায্য করতে পারি। অনুগ্রহ করে হোটেলের নাম, চেক-ইন এবং চেক-আউটের তারিখ দিন।"
        return "I can help you with booking. Please provide the hotel name, check-in date, and check-out date."

    def _merge_answers(self, user_message: str, pdf_answer: str, db_answer: str, lang: str) -> str:
        """
        Combine PDF and DB answers using Groq.
        ✅ Now uses Groq API instead of Ollama (MUCH FASTER)
        """
        if not groq_client:
            logger.error("❌ Groq client not available")
            return f"{pdf_answer}\n\n---\n\n{db_answer}"

        lang_inst = language_instruction(lang)

        prompt = f"""You are CoxBot, a Cox's Bazar tourism assistant.

{lang_inst}

User Question: "{user_message}"

=== Information from PDF Guides ===
{pdf_answer}

=== Information from Database ===
{db_answer}

Please combine the above information into ONE clear, helpful answer:
- Use bullet points (•) for items
- Include specific names, prices (use ৳ symbol, NEVER ₹), and ratings
- Keep it to 3-7 sentences
- Be concise and helpful
- {lang_inst}

Your answer:"""

        try:
            logger.info("📤 Sending to Groq (fast)...")

            # ✅ Use Groq instead of Ollama (10x faster)
            response = groq_client.chat.completions.create(
                model=LLM_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "You are CoxBot, a helpful Cox's Bazar tourism assistant. Be concise, specific, and accurate."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.3,  # Low temperature = factual
                max_tokens=500,
                top_p=0.9
            )

            answer = response.choices[0].message.content
            logger.info(f"✅ Groq response received: {answer[:100]}...")
            return fix_price_symbol(answer)

        except Exception as e:
            logger.error(f"❌ Groq merge failed: {e}")
            # Fallback: just concatenate
            return fix_price_symbol(f"{pdf_answer}\n\n---\n\n{db_answer}")

    def _no_info_response(self, user_message: str, lang: str) -> str:
        """
        Fallback when no info found.
        ✅ Uses Groq instead of Ollama
        """
        if not groq_client:
            if lang == "bn":
                return "আমার কাছে এই তথ্য নেই। দয়া করে Cox's Bazar এর নির্দিষ্ট হোটেল, রেস্তোরাঁ বা পর্যটন স্থান সম্পর্কে জিজ্ঞাসা করুন।"
            return "I don't have that information. Please ask about specific places in Cox's Bazar."

        lang_inst = language_instruction(lang)

        if lang == "bn":
            prompt = f"""You are CoxBot.

{lang_inst}

প্রশ্ন: "{user_message}"

এই প্রশ্নের উত্তর আমার ডাটাবেস বা গাইডে নেই। ব্যবহারকারীকে Cox's Bazar এর নির্দিষ্ট হোটেল, রেস্তোরাঁ, বা পর্যটন স্থান সম্পর্কে জিজ্ঞাসা করতে বলুন।

আপনার উত্তর (বাংলায়):"""
        else:
            prompt = f"""You are CoxBot.

{lang_inst}

Question: "{user_message}"

I don't have this information. Ask the user to try asking about specific hotels, restaurants, or tourist spots in Cox's Bazar.

Your response (in English):"""

        try:
            logger.info("📤 Generating fallback with Groq...")

            response = groq_client.chat.completions.create(
                model=LLM_MODEL,
                messages=[
                    {
                        "role": "system",
                        "content": "You are CoxBot. Be helpful and direct users to ask about specific places."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.3,
                max_tokens=200,
                top_p=0.9
            )

            answer = response.choices[0].message.content
            logger.info(f"✅ Fallback response: {answer[:100]}...")
            return answer

        except Exception as e:
            logger.error(f"❌ Groq fallback failed: {e}")
            if lang == "bn":
                return "আমার কাছে এই তথ্য নেই। দয়া করে Cox's Bazar এর নির্দিষ্ট স্থান সম্পর্কে জিজ্ঞাসা করুন।"
            return "I don't have that information. Please ask about specific places in Cox's Bazar."


# ✅ Singleton instance
chat_service = ChatService()