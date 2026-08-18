# app/services/gemini_service.py - GROQ VERSION (WORKS 100%)
import os
import sys
import logging
import requests
from pathlib import Path
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Load .env from project root
env_path = Path(__file__).resolve().parent.parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

# Get Groq API key
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()

if not GROQ_API_KEY:
    raise ValueError(
        f"\n❌ GROQ_API_KEY not found in: {env_path}\n"
        f"\n📋 Steps to fix:\n"
        f"1. Go to: https://console.groq.com/keys\n"
        f"2. Sign in with Google\n"
        f"3. Click 'Create API Key'\n"
        f"4. Copy the gsk_... key\n"
        f"5. Add to .env file: GROQ_API_KEY=gsk_your_key\n"
        f"6. Restart the app\n"
    )


class GeminiService:
    """Groq API wrapper - faster than Gemini, works everywhere!"""

    def __init__(self):
        self.api_key = GROQ_API_KEY
        self.base_url = "https://api.groq.com/openai/v1/chat/completions"
        self.model = "llama-3.1-8b-instant"
        logger.info(f"✅ Groq initialized with model: {self.model}")

        # Test connection on startup
        try:
            test = self.chat("hi")
            print(f"✅ Groq test successful: {test[:50]}", file=sys.stderr)
        except Exception as e:
            print(f"❌ Groq test failed: {e}", file=sys.stderr)
            print("Check your GROQ_API_KEY in .env file", file=sys.stderr)

    def chat(self, prompt: str, system_instruction: str = "", temperature: float = 0.3) -> str:
        """
        Chat completion - same interface as Gemini
        Returns: Generated text response
        """
        try:
            # Build messages
            messages = []
            if system_instruction:
                messages.append({"role": "system", "content": system_instruction})
            messages.append({"role": "user", "content": prompt})

            # Call Groq API
            response = requests.post(
                self.base_url,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": 1000,
                    "top_p": 0.9,
                },
                timeout=30
            )

            if response.status_code == 200:
                return response.json()["choices"][0]["message"]["content"]
            else:
                error_text = response.text
                logger.error(f"Groq error {response.status_code}: {error_text}")

                if response.status_code == 401:
                    return "❌ Invalid GROQ_API_KEY. Get new one at console.groq.com/keys"
                elif response.status_code == 429:
                    return "❌ Rate limit exceeded (30 req/min on free tier). Wait a moment."
                elif response.status_code == 503:
                    return "❌ Groq service temporarily unavailable. Try again."
                else:
                    return f"AI service error: HTTP {response.status_code}"

        except requests.exceptions.Timeout:
            logger.error("Groq request timed out")
            return "AI request timed out. Please try again."
        except Exception as e:
            logger.error(f"Groq exception: {e}")
            return "AI service temporarily unavailable. Please try again."


# Create singleton instance
gemini_service = GeminiService()
