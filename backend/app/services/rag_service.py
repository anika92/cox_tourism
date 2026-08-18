# app/services/rag_service.py

import os
import re
import json
import logging
from pypdf import PdfReader
import chromadb
from chromadb.utils import embedding_functions
from typing import List, Dict, Optional
from sqlalchemy import text
from app.core.database import engine
from app.services.gemini_service import gemini_service  # ✅ Gemini imported

# ⚠️ Removed: import ollama (no longer needed for LLM calls)
# Keep ollama only if you use it for embeddings or vision

logger = logging.getLogger(__name__)

CHROMA_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "chroma_db")
DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")
COLLECTION_NAME = "coxsbazar_docs"
EMBED_MODEL = "nomic-embed-text"  # Used for PDF embeddings via Ollama
LLM_MODEL = "qwen2.5:1.5b"  # No longer used, but kept for reference


def fix_price_symbol(text: str) -> str:
    """Force convert ₹ to ৳ everywhere in text."""
    if not text:
        return text
    text = text.replace("₹", "৳")
    text = re.sub(r"\b(Rs\.?|rupee|rupees|INR)\b", "Taka", text, flags=re.IGNORECASE)
    text = re.sub(r"(\d+)\s*Rs\.?", r"\1 ৳", text)
    text = re.sub(r"Rs\.?\s*(\d+)", r"৳\1", text)
    return text


def detect_language(text: str) -> str:
    """Detect Bengali or English from user message."""
    bengali_pattern = re.compile(r'[\u0980-\u09FF]')
    if bengali_pattern.search(text):
        return 'bn'

    banglish_words = {
        'ami', 'tumi', 'apni', 'amar', 'tomar', 'apnar', 'kemon', 'kob',
        'kotha', 'keno', 'chai', 'chay', 'jani', 'bolo', 'bolun', 'darun',
        'bhalo', 'khabar', 'khawar', 'grih', 'ghor', 'bari', 'jabo', 'jabe',
        'jete', 'sob', 'shob', 'kichu', 'aro', 'ektu', 'onek', 'lagbe',
        'dorkar', 'vai', 'bhai', 'apa', 'ma', 'baba', 'sundor', 'mitha',
        'mach', 'aj', 'kal', 'kheye', 'khete', 'darun', 'shundor',
        'cox\'s bazar', 'coxsbazar', 'hotel ta', 'resturant', 'kemon acho',
        'chai', 'jodi', 'tahole', 'ar', 'to', 'na', 'hobe', 'parbe',
        'pari', 'paros', 'dao', 'den', 'neo', 'nen',
    }

    text_lower = text.lower()
    words = set(text_lower.split())
    banglish_count = len(banglish_words & words)

    if banglish_count >= 2:
        return 'bn'

    return 'en'

def language_instruction(lang: str) -> str:
    """Clean language instruction for the LLM."""
    if lang == 'bn':
        return "Instruction: Respond entirely in the Bengali language using Bengali script."
    else:
        return "Instruction: Respond entirely in English."
# ============================================================
# PDF RAG SERVICE
# ============================================================
class RAGService:
    def __init__(self):
        os.makedirs(CHROMA_PATH, exist_ok=True)
        self.client = chromadb.PersistentClient(path=CHROMA_PATH)
        # ✅ Keep Ollama only for embeddings (PDF vector search)
        self.embed_fn = embedding_functions.OllamaEmbeddingFunction(
            model_name=EMBED_MODEL,
            url="http://localhost:11434/api/embeddings"
        )
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self.embed_fn,
            metadata={"hnsw:space": "cosine"}
        )
        if self.collection.count() == 0:
            logger.info("Vector store empty. Ingesting PDFs...")
            self.ingest_pdfs()

    def ingest_pdfs(self) -> int:
        if not os.path.exists(DATA_DIR):
            logger.error(f"Data dir not found: {DATA_DIR}")
            return 0

        pdf_files = [f for f in os.listdir(DATA_DIR) if f.lower().endswith(".pdf")]
        if not pdf_files:
            logger.warning(f"No PDFs found in {DATA_DIR}")
            return 0

        documents, metadatas, ids, doc_id = [], [], [], 0

        for pdf in pdf_files:
            path = os.path.join(DATA_DIR, pdf)
            try:
                reader = PdfReader(path)
                for page_num, page in enumerate(reader.pages):
                    text_content = page.extract_text() or ""
                    if not text_content.strip():
                        continue
                    chunks = self._chunk_text(text_content, chunk_size=500, overlap=100)
                    for chunk in chunks:
                        if chunk.strip():
                            documents.append(chunk)
                            metadatas.append({"source": pdf, "page": page_num + 1})
                            ids.append(f"doc_{doc_id}")
                            doc_id += 1
                logger.info(f"Ingested {pdf}")
            except Exception as e:
                logger.error(f"Failed to read {pdf}: {e}")

        if documents:
            batch_size = 100
            for i in range(0, len(documents), batch_size):
                self.collection.add(
                    documents=documents[i:i + batch_size],
                    metadatas=metadatas[i:i + batch_size],
                    ids=ids[i:i + batch_size]
                )
            logger.info(f"Total chunks stored: {len(documents)}")
        return len(documents)

    @staticmethod
    def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 100) -> List[str]:
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunks.append(text[start:end].strip())
            start += chunk_size - overlap
        return [c for c in chunks if c]

    def retrieve(self, query: str, top_k: int = 4) -> List[Dict]:
        try:
            count = self.collection.count()
            if count == 0:
                logger.warning("Vector store is empty!")
                return []

            results = self.collection.query(query_texts=[query], n_results=top_k)
            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            distances = results.get("distances", [[]])[0]

            retrieved = []
            for doc, meta, dist in zip(docs, metas, distances):
                retrieved.append({
                    "content": doc,
                    "source": meta.get("source", "unknown"),
                    "page": meta.get("page", "?"),
                    "score": 1 - dist
                })
            return retrieved
        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            return []

    def generate_response(self, user_message: str, lang: str = "en") -> str:
        """Generate response using PDF context + Gemini (fast!)"""
        retrieved = self.retrieve(user_message, top_k=4)
        if not retrieved:
            return None

        context_blocks = [
            f"[Source {i + 1}: {r['source']}, Page {r['page']}]\n{r['content']}"
            for i, r in enumerate(retrieved)
        ]
        context = "\n\n".join(context_blocks)

        lang_inst = language_instruction(lang)

        system_prompt = f"""You are CoxBot, an expert Cox's Bazar travel assistant.

{lang_inst}

Answer using ONLY the context below.

Rules:
- Quote exact names, prices, contact info from the context
- If answer not in context, say: "I could not find that information in the provided documents."
- ALWAYS use ৳ (Bangladeshi Taka symbol) for prices. Never use ₹ or "Rs."
- If you see ₹ in context, replace with ৳

CONTEXT:
{context}
"""
        try:
            # ✅ USING GEMINI (10x faster than Ollama)
            answer = gemini_service.chat(
                prompt=user_message,
                system_instruction=system_prompt
            )
            return fix_price_symbol(answer)
        except Exception as e:
            logger.error(f"Gemini error: {e}")
            return None


rag_service = RAGService()


# ============================================================
# DATABASE RAG SERVICE - NOW WITH GEMINI!
# ============================================================
class DatabaseRAG:
    SCHEMA_DESCRIPTION = """
Database: coxtour_db
Table: tourist_spots (11 rows)

Columns:
- id (serial, primary key)
- title (varchar 255) - name like 'Sundar Ghar', 'Sayeman Beach Resort'
- category (varchar 50) - exactly: 'Hotel', 'Food', 'Activity', 'Location', 'Tour Guide'
- description (text) - detailed info (may include menu items, features)
- location_name (varchar 255) - area like "Marine Drive, Kolatoli"
- latitude (double precision)
- longitude (double precision)
- image_url (varchar 500)
- details_json (json or text) - contains: price_range, rating, must_try, special_features

⚠️ IMPORTANT: details_json may be TEXT (not jsonb). DO NOT use ->> operator!
✅ Use: details_json::text ILIKE '%keyword%' instead
"""

    ALLOWED_TABLES = ["tourist_spots"]
    FORBIDDEN_KEYWORDS = ["drop", "delete", "update", "insert", "alter", "truncate", "grant", "revoke", "create"]

    # ============================================================
    # MAIN METHOD - Called by chat_service.py
    # ============================================================
    def answer_from_db(self, user_message: str, lang: str = "en") -> str:
        """Main entry point - generates response by querying database."""
        try:
            # Step 1: Generate SQL
            sql = self.generate_sql(user_message)
            if not sql:
                return "I couldn't understand your query."

            logger.info(f"Generated SQL: {sql}")

            # Step 2: Execute SQL
            rows = self.query_database(sql)
            logger.info(f"Rows found: {len(rows)}")

            if not rows:
                return "I couldn't find that information in our database."

            # Step 3: Format results
            results_text = self.format_results(rows)

            # Step 4: Generate natural language answer using GEMINI
            lang_inst = language_instruction(lang)

            prompt = f"""You are CoxBot, a friendly Cox's Bazar travel assistant.

{lang_inst}

The user asked: "{user_message}"

Here is information from our database:

{results_text}

CRITICAL FORMATTING RULES:
- For all prices, use EXACTLY "৳" (Bangladeshi Taka symbol). NEVER use "₹" or "Rs."
- Include details: name, category, location, rating, price
- Use bullet points (•) for clarity
- 3-6 sentences, warm and informative

Write your answer now:"""

            # ✅ USING GEMINI (was ollama.chat before)
            answer = gemini_service.chat(
                prompt=prompt,
                temperature=0.3
            )
            return fix_price_symbol(answer)

        except Exception as e:
            logger.error(f"Answer generation failed: {e}")
            return "I couldn't generate an answer. Please try again."

    # ============================================================
    # SQL GENERATION - Now using Gemini!
    # ============================================================
    def generate_sql(self, user_question: str) -> Optional[str]:
        """Generate SQL using Gemini (fast + smart)."""
        prompt = f"""Generate ONE PostgreSQL SELECT query. Output ONLY the SQL (no markdown, no explanation).

{self.SCHEMA_DESCRIPTION}

⚠️ CRITICAL SQL RULES ⚠️
- NEVER use the `->>` operator (it fails if details_json is stored as text)
- NEVER use: details_json->>'rating', details_json->>'price_range'
- For details_json queries, ALWAYS use: details_json::text ILIKE '%keyword%'
- For details_json sorting/filtering by rating, use: details_json::text ILIKE '%"rating"%'

SAFE PATTERNS FOR details_json:
✅ details_json::text ILIKE '%seafood%'         -- Find keyword in JSON
✅ details_json::text ILIKE '%"rating"%'        -- Find rating field
✅ details_json::text ILIKE '%"price_range"%'   -- Find price field
❌ details_json->>'rating'                      -- WILL FAIL
❌ (details_json->>'rating')::float             -- WILL FAIL

OTHER COLUMNS:
- title: title ILIKE '%keyword%'
- category: category ILIKE '%keyword%'
- description: description ILIKE '%keyword%'
- location_name: location_name ILIKE '%keyword%'

OUTPUT FORMAT:
- Must start with: SELECT title, category, description, location_name, image_url, details_json
- Must include: FROM tourist_spots
- Must end with: LIMIT 10

EXAMPLE QUERIES:
1. "best hotels":
SELECT title, category, description, location_name, image_url, details_json
FROM tourist_spots
WHERE category ILIKE '%hotel%'
ORDER BY details_json::text ILIKE '%"rating"%' DESC
LIMIT 10

2. "Sundar Ghar details":
SELECT title, category, description, location_name, image_url, details_json
FROM tourist_spots
WHERE title ILIKE '%sundar%' OR description ILIKE '%sundar%'
LIMIT 10

3. "top rated restaurants":
SELECT title, category, description, location_name, image_url, details_json
FROM tourist_spots
WHERE category ILIKE '%food%'
ORDER BY details_json::text ILIKE '%"rating"%' DESC
LIMIT 10

User question: "{user_question}"

Output ONLY the SQL query, nothing else:"""

        try:
            # ✅ USING GEMINI (was ollama.chat before)
            sql = gemini_service.chat(
                prompt=prompt,
                temperature=0.1  # Low temp for precise SQL
            ).strip()

            # Clean markdown formatting
            sql = sql.replace("```sql", "").replace("```", "").strip()
            sql = sql.replace("\n", " ").replace("\r", "")

            # Extract just the SELECT part
            sql_lower = sql.lower()
            if "select" in sql_lower:
                idx = sql_lower.find("select")
                sql = sql[idx:]
            sql = sql.rstrip(";").strip().strip('"').strip("'")

            # ✅ SAFETY NET: Remove any ->> operators
            sql = re.sub(r"details_json->>'([^']+)'\s*::\s*float", r"details_json::text", sql, flags=re.IGNORECASE)
            sql = re.sub(r"details_json->>'([^']+)'", r"details_json::text", sql, flags=re.IGNORECASE)
            sql = re.sub(r"\(details_json::text\)\s*::\s*float", r"details_json::text", sql, flags=re.IGNORECASE)

            logger.info(f"Cleaned SQL: {sql}")
            return sql
        except Exception as e:
            logger.error(f"SQL generation failed: {e}")
            return None

    # ============================================================
    # SQL SAFETY CHECK
    # ============================================================
    def is_safe_sql(self, sql: str) -> bool:
        """Validate SQL is safe to execute."""
        if not sql:
            return False
        sql_lower = sql.lower().strip()
        if not sql_lower.startswith("select"):
            return False
        for kw in self.FORBIDDEN_KEYWORDS:
            if kw in sql_lower:
                logger.warning(f"Blocked dangerous SQL keyword: {kw}")
                return False
        return any(table in sql_lower for table in self.ALLOWED_TABLES)

    # ============================================================
    # DATABASE EXECUTION
    # ============================================================
    def query_database(self, sql: str) -> List[Dict]:
        """Execute SQL query and return results as list of dicts."""
        if not self.is_safe_sql(sql):
            logger.warning(f"Unsafe SQL blocked: {sql}")
            return []
        try:
            with engine.connect() as conn:
                result = conn.execute(text(sql))
                return [dict(row._mapping) for row in result]
        except Exception as e:
            logger.error(f"SQL execution failed: {e}")
            return []

    # ============================================================
    # GET FULL SPOT DATA
    # ============================================================
    def get_full_spot_data(self, spot_id: int) -> Dict:
        """Get complete data for a specific spot by ID."""
        try:
            with engine.connect() as conn:
                result = conn.execute(
                    text(
                        "SELECT id, title, category, description, location_name, image_url, details_json "
                        "FROM tourist_spots WHERE id = :id"
                    ),
                    {"id": spot_id}
                )
                row = result.first()
                if row:
                    return dict(row._mapping)
        except Exception as e:
            logger.error(f"Failed to fetch full data: {e}")
        return {}

    # ============================================================
    # FORMAT RESULTS FOR LLM
    # ============================================================
    def format_results(self, rows: List[Dict]) -> str:
        """Format DB rows into readable text for LLM."""
        if not rows:
            return "(no data)"

        formatted = []
        for i, row in enumerate(rows, 1):
            # If details_json is missing but we have an id, fetch full data
            if ('description' not in row or 'details_json' not in row) and 'id' in row:
                full = self.get_full_spot_data(row['id'])
                for k, v in full.items():
                    if k not in row or not row.get(k):
                        row[k] = v

            lines = [f"=== SPOT {i} ==="]
            lines.append(f"Name: {row.get('title', 'N/A')}")
            lines.append(f"Category: {row.get('category', 'N/A')}")
            lines.append(f"Location: {row.get('location_name', 'N/A')}")

            desc = row.get('description', '')
            if desc:
                lines.append(f"Description: {desc}")

            details = row.get('details_json')
            if isinstance(details, str):
                try:
                    details = json.loads(details)
                except:
                    details = {}

            if isinstance(details, dict):
                if details.get('price_range'):
                    lines.append(f"Price Range: {details['price_range']}")
                if details.get('rating'):
                    lines.append(f"Rating: {details['rating']}/5")
                if details.get('must_try'):
                    mt = details['must_try']
                    if isinstance(mt, list):
                        lines.append(f"Must-Try Dishes: {', '.join(mt)}")
                if details.get('special_features'):
                    sf = details['special_features']
                    if isinstance(sf, list):
                        lines.append(f"Special Features: {', '.join(sf)}")
                if details.get('contact'):
                    lines.append(f"Contact: {details['contact']}")

            if row.get('image_url'):
                lines.append(f"Image URL: {row['image_url']}")

            formatted.append("\n".join(lines))

        return "\n\n".join(formatted)

    # ============================================================
    # LEGACY METHOD - Kept for backward compatibility
    # ============================================================
    def generate_response(self, user_question: str, lang: str = "en") -> str:
        """Legacy method - calls answer_from_db internally."""
        return self.answer_from_db(user_question, lang)


# Create singleton instance
db_rag = DatabaseRAG()
