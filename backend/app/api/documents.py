"""文档管理 API v4：加 PDF 原文件下载 + mindmap 支持"""
import os
import uuid
import logging
from pathlib import Path
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks, Depends
from fastapi.responses import FileResponse
from sqlmodel import Session as DBSession, select
from pydantic import BaseModel

from app.core.config import settings
from app.services.document_parser import DocumentParser, TextSplitter
from app.services.vector_store import get_vector_store
from app.services.summary_service import get_summary_service
from app.models.chat import Document, get_engine, get_db_session

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentInfo(BaseModel):
    doc_id: str
    doc_name: str
    chunk_count: int
    summary_status: str = "pending"
    summary: Optional[str] = None
    keywords: list = []
    outline: Optional[str] = None
    mindmap: Optional[str] = None


class UploadResponse(BaseModel):
    doc_id: str
    doc_name: str
    chunk_count: int
    message: str


async def generate_summary_task(doc_id: str):
    logger.info(f"开始生成摘要+思维导图: {doc_id}")
    with DBSession(get_engine()) as db:
        doc = db.get(Document, doc_id)
        if doc:
            doc.summary_status = "generating"
            doc.updated_at = datetime.now()
            db.add(doc)
            db.commit()

    try:
        service = get_summary_service()
        result = await service.generate_summary(doc_id)

        with DBSession(get_engine()) as db:
            doc = db.get(Document, doc_id)
            if doc:
                doc.summary = result["summary"]
                doc.keywords = result["keywords"]
                doc.outline = result["outline"]
                doc.mindmap = result.get("mindmap")
                doc.summary_status = "done"
                doc.summary_error = None
                doc.updated_at = datetime.now()
                db.add(doc)
                db.commit()
        logger.info(f"摘要+思维导图生成完成: {doc_id}")

    except Exception as e:
        logger.exception(f"摘要生成失败 {doc_id}: {e}")
        with DBSession(get_engine()) as db:
            doc = db.get(Document, doc_id)
            if doc:
                doc.summary_status = "failed"
                doc.summary_error = str(e)[:500]
                doc.updated_at = datetime.now()
                db.add(doc)
                db.commit()


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: DBSession = Depends(get_db_session),
):
    ext = Path(file.filename).suffix.lower()
    if ext not in DocumentParser.SUPPORTED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type")

    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.MAX_FILE_SIZE_MB:
        raise HTTPException(400, f"File too large ({size_mb:.1f}MB)")

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    doc_id = str(uuid.uuid4())
    file_path = os.path.join(settings.UPLOAD_DIR, f"{doc_id}{ext}")
    with open(file_path, "wb") as f:
        f.write(content)

    try:
        text = DocumentParser.parse(file_path)
        if not text.strip():
            raise HTTPException(400, "Document is empty or unparseable")

        splitter = TextSplitter(
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
        )
        chunks = splitter.split(text)
        if not chunks:
            raise HTTPException(400, "No chunks generated")

        vector_store = get_vector_store()
        chunk_count = vector_store.add_chunks(
            chunks=chunks,
            doc_id=doc_id,
            doc_name=file.filename,
        )

        doc = Document(
            doc_id=doc_id,
            doc_name=file.filename,
            chunk_count=chunk_count,
            summary_status="pending",
        )
        db.add(doc)
        db.commit()

        background_tasks.add_task(generate_summary_task, doc_id)

        return UploadResponse(
            doc_id=doc_id,
            doc_name=file.filename,
            chunk_count=chunk_count,
            message="Document indexed; summary being generated",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to process document: {e}")
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(500, f"Processing failed: {str(e)}")


def _doc_to_info(d: Document) -> DocumentInfo:
    return DocumentInfo(
        doc_id=d.doc_id,
        doc_name=d.doc_name,
        chunk_count=d.chunk_count,
        summary_status=d.summary_status,
        summary=d.summary,
        keywords=d.keywords,
        outline=d.outline,
        mindmap=d.mindmap,
    )


@router.get("/", response_model=List[DocumentInfo])
async def list_documents(db: DBSession = Depends(get_db_session)):
    docs = db.exec(select(Document)).all()
    return [_doc_to_info(d) for d in docs]


@router.get("/{doc_id}", response_model=DocumentInfo)
async def get_document(doc_id: str, db: DBSession = Depends(get_db_session)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    return _doc_to_info(doc)


@router.get("/{doc_id}/file")
async def download_document(doc_id: str, db: DBSession = Depends(get_db_session)):
    """返回 PDF 原文件，前端 react-pdf 用这个 URL 渲染"""
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    upload_dir = Path(settings.UPLOAD_DIR)
    matches = list(upload_dir.glob(f"{doc_id}.*"))
    if not matches:
        raise HTTPException(404, "File not found on disk")

    file_path = matches[0]
    media_type = "application/pdf" if file_path.suffix.lower() == ".pdf" else "application/octet-stream"

    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        filename=doc.doc_name,
        headers={
            "Content-Disposition": f'inline; filename="{doc.doc_name}"',
        },
    )


@router.post("/{doc_id}/regenerate-summary")
async def regenerate_summary(
    doc_id: str,
    background_tasks: BackgroundTasks,
    db: DBSession = Depends(get_db_session),
):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")

    doc.summary_status = "pending"
    db.add(doc)
    db.commit()

    background_tasks.add_task(generate_summary_task, doc_id)
    return {"message": "Summary regeneration started"}


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, db: DBSession = Depends(get_db_session)):
    vector_store = get_vector_store()
    vector_store.delete_document(doc_id)

    doc = db.get(Document, doc_id)
    if doc:
        db.delete(doc)
        db.commit()

    upload_dir = Path(settings.UPLOAD_DIR)
    for file_path in upload_dir.glob(f"{doc_id}.*"):
        try:
            file_path.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete file {file_path}: {e}")

    return {"message": "Document deleted", "doc_id": doc_id}
