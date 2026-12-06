# Copyright (c) 2026 Король Дмитрий. All rights reserved.

import json
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from ..auth import get_current_user
from ..assistant import RAGAssistant
from ..db import DB
from ..config import settings

router = APIRouter()
db = DB(settings.DB_PATH)
assistant = RAGAssistant(db)

class ChatIn(BaseModel):
    message: str

@router.get("/history")
def get_history(user=Depends(get_current_user)):
    return db.get_user_history(user["id"])

@router.delete("/history")
def clear_history(user=Depends(get_current_user)):
    db.set_user_history(user["id"], [])
    return {"ok": True}

@router.post("/edit")
def edit_history(index: int = Query(...), user=Depends(get_current_user)):
    # Обрезаем историю до указанного индекса (удаляем сообщение и всё после него)
    history = db.get_user_history(user["id"])
    if 0 <= index < len(history):
        db.set_user_history(user["id"], history[:index])
    return {"ok": True}

@router.post("/stream")
async def stream(payload: ChatIn, user=Depends(get_current_user)):
    docs = db.list_docs_for_rag(user)
    
    # Сохраняем сообщение пользователя
    history = db.get_user_history(user["id"])
    history.append({"role": "user", "content": payload.message})
    db.set_user_history(user["id"], history)

    async def gen():
        full_response = ""
        sources = []
        async for event in assistant.ask_stream(payload.message, user["id"], user["role"], docs=docs):
            if event["type"] == "sources": sources = event["docs"]
            if event["type"] == "chunk": full_response += event["text"]
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            
        # Сохраняем ответ ассистента
        history.append({"role": "assistant", "content": full_response, "sources": sources})
        db.set_user_history(user["id"], history)
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")