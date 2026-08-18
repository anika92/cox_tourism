from fastapi import APIRouter, Request, Query
from app.services.chat_service import chat_service

router = APIRouter(prefix="/api/v1/chat", tags=["Chatbot"])


@router.post("")
@router.post("/")
@router.post("/query")
async def query_chatbot(
    request: Request,
    lang: str = Query("auto", description="Language: 'en', 'bn', or 'auto'")
):
    user_message = "Hello"
    session_id = "1"

    try:
        body = await request.json()
        if isinstance(body, dict):
            user_message = (
                body.get("message") or
                body.get("query") or
                body.get("question") or
                body.get("prompt") or
                "Hello"
            )
            session_id = str(body.get("session_id", "1"))
            lang = body.get("lang", lang)
    except Exception:
        try:
            form = await request.form()
            user_message = (
                form.get("message") or
                form.get("query") or
                form.get("question") or
                "Hello"
            )
            session_id = str(form.get("session_id", "1"))
            lang = form.get("lang", lang)
        except Exception:
            pass

    # Call the service to get the response dictionary
    result = chat_service.generate_response(str(user_message), lang=lang, session_id=session_id)

    # Handle dictionary vs string returns safely
    if isinstance(result, dict):
        reply_text = result.get("response") or result.get("ai_answer") or "Hello"
        return {
            "ai_answer": reply_text,  # Supports frontends looking for ai_answer
            "response": reply_text,   # Supports frontends looking for response
            "intent": result.get("intent", "chat"),
            "booking": result.get("booking"),
            "session_id": str(session_id)
        }
    else:
        reply_text = str(result)
        return {
            "ai_answer": reply_text,
            "response": reply_text,
            "intent": "chat",
            "booking": None,
            "session_id": str(session_id)
        }