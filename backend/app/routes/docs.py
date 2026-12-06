# Copyright (c) 2026 Король Дмитрий. All rights reserved.

import os
import re
import tempfile
from pathlib import Path
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, Query

# Относительные импорты
from ..auth import get_current_user
from ..db import DB
from ..assistant import RAGAssistant
from ..rag import ingest_text, SUPPORTED_EXTS
from ..config import settings

# ВОТ ОНА - СТРОКА, КОТОРОЙ НЕ ХВАТАЛО:
router = APIRouter()

db = DB(settings.DB_PATH)
assistant = RAGAssistant(db)

@router.get("/list")
def list_docs(user=Depends(get_current_user)):
    docs = db.list_docs_for_ui(user)
    users_cache = {u["id"]: u["name"] for u in db.list_users()} if user["role"] == "admin" else {}
    return [{
        "id": d["id"], 
        "title": d["title"], 
        "preview": (d["content"] or "")[:200],
        "owner_id": d.get("owner_id"), 
        "owner_name": users_cache.get(d.get("owner_id")) if d.get("owner_id") else None,
        "mine": d.get("owner_id") == user["id"], 
        "public": d.get("owner_id") is None,
    } for d in docs]

@router.post("/upload")
async def upload(
    file: UploadFile = File(...), 
    public: bool = Query(False), 
    user=Depends(get_current_user)
):
    # Безопасность: публичные файлы может грузить только админ
    if public and user["role"] != "admin":
        raise HTTPException(403, "Только администратор может загружать публичные файлы")
    
    if not file.filename or Path(file.filename).suffix.lower() not in SUPPORTED_EXTS:
        raise HTTPException(400, "Неподдерживаемый формат файла")

    owner_id = None if public else user["id"]
    safe_filename = re.sub(r'[^\w\s\-\.\_\u0400-\u04FF]', '', os.path.basename(file.filename))
    
    content = await file.read()
    with tempfile.NamedTemporaryFile(delete=False, suffix=Path(safe_filename).suffix) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    try:
        ids = ingest_text(db, assistant, safe_filename, file_path=tmp_path, owner_id=owner_id)
        return {"added": len(ids), "ids": ids, "public": public}
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        try: os.unlink(tmp_path)
        except: pass

@router.get("/{doc_id}")
def get_doc(doc_id: int, user=Depends(get_current_user)):
    d = db.get_doc(doc_id)
    if not d: raise HTTPException(404, "Документ не найден")
    if user["role"] != "admin" and d.get("owner_id") not in (None, user["id"]):
        raise HTTPException(403, "Нет доступа")
    return {"id": d["id"], "title": d["title"], "content": d["content"]}

@router.delete("/{doc_id}")
def delete(doc_id: int, user=Depends(get_current_user)):
    d = db.get_doc(doc_id)
    if not d: raise HTTPException(404, "Документ не найден")
    if user["role"] != "admin" and d.get("owner_id") != user["id"]:
        raise HTTPException(403, "Нет доступа")
    
    db.delete_doc(doc_id)
    
    # Удаляем физический файл, если он есть
    if d.get("file_path"):
        try:
            if os.path.exists(d["file_path"]):
                os.remove(d["file_path"])
        except OSError:
            pass
            
    return {"ok": True}