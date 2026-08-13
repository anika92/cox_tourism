# 🤖 CoxBot: AI-Powered Travel Assistant
<img width="1250" height="587" alt="Screenshot_1" src="https://github.com/user-attachments/assets/a49260a7-d500-4ca0-b45b-14108e7e9099" />
<img width="1261" height="597" alt="Screenshot_2" src="https://github.com/user-attachments/assets/1843e098-2750-4965-a86f-a22ea0f7a45a" />

<img width="440" height="533" alt="Screenshot_3" src="https://github.com/user-attachments/assets/87cbf6ae-82b3-42b3-89ed-eb18b9ee4911" />



CoxBot is an intelligent, AI-driven travel assistant for Cox's Bazar, Bangladesh. It bridges the gap between static travel guides and interactive AI, allowing users to search tourist spots, interact with local PDF guidebooks, and even use image-based AI vision to identify locations.

---

## 🚀 Key Features

*   **Smart Database Search**: Query your database using natural language (powered by Gemini).
*   **PDF RAG (Retrieval-Augmented Generation)**: Chat with your custom PDF guidebooks.
*   **AI Vision Search**: Upload an image of a spot to identify it and get details.
*   **Nearby Discovery**: Find attractions based on real-time user location.
*   **Multilingual Support**: Intelligent handling of English queries.
*   **Favorites & History**: Personalized user experience.

---

## 🛠️ Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React, Tailwind CSS, Axios |
| **Backend** | FastAPI, SQLAlchemy |
| **AI Models** | Google Gemini API, Groq API |
| **Embeddings** | Ollama (nomic-embed-text) |
| **Vector DB** | ChromaDB |
| **Database** | PostgreSQL |

---

## 📋 Prerequisites

*   **Python 3.10+**
*   **Node.js 18+**
*   **PostgreSQL**
*   **Ollama** (Required for RAG embeddings)

---

## 💻 Quick Start

### 1. Setup Backend
```bash
# Clone the repository
git clone [https://github.com/anika92/cox_tourism.git]([https://github.com/yourusername/coxbot.git](https://github.com/anika92/cox_tourism.git))
cd coxbot/app

# Install dependencies
pip install -r requirements.txt

# Create .env file
touch .env
# Add the following:
# DATABASE_URL=postgresql://<user>:<password>@localhost/coxtour_db
# GEMINI_API_KEY=<your_key>
# GROQ_API_KEY=<your_key>
