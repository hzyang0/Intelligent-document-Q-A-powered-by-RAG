"""文档管理 API"""
import os
import uuid
import logging
from pathlib import Path
from typing import List

from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel

from app.core.config import settings
from app.services.document_parser import DocumentParser, TextSplitter
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentInfo(BaseModel):
    doc_id: str
    doc_name: str
    chunk_count: int


class UploadResponse(BaseModel):
    doc_id: str
    doc_name: str
    chunk_count: int
    message: str


@router.post("/upload", response_model=UploadResponse)
async def upload_document(file: UploadFile = File(...)):
    """上传文档：解析 → 切分 → 向量化 → 入库"""
    # 1. 检查文件类型
    ext = Path(file.filename).suffix.lower()
    if ext not in DocumentParser.SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type. Allowed: {DocumentParser.SUPPORTED_EXTENSIONS}",
        )

    # 2. 检查文件大小
    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.MAX_FILE_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=f"File too large ({size_mb:.1f}MB), max: {settings.MAX_FILE_SIZE_MB}MB",
        )

    # 3. 保存到磁盘
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    doc_id = str(uuid.uuid4())
    file_path = os.path.join(settings.UPLOAD_DIR, f"{doc_id}{ext}")
    with open(file_path, "wb") as f:
        f.write(content)

    try:
        # 4. 解析文档
        text = DocumentParser.parse(file_path)
        if not text.strip():
            raise HTTPException(status_code=400, detail="Document is empty or unparseable")

        # 5. 切分
        splitter = TextSplitter(
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
        )
        chunks = splitter.split(text)
        if not chunks:
            raise HTTPException(status_code=400, detail="No chunks generated")

        # 6. 向量化入库
        vector_store = get_vector_store()
        chunk_count = vector_store.add_chunks(
            chunks=chunks,
            doc_id=doc_id,
            doc_name=file.filename,
        )

        return UploadResponse(
            doc_id=doc_id,
            doc_name=file.filename,
            chunk_count=chunk_count,
            message="Document indexed successfully",
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Failed to process document: {e}")
        # 清理失败的文件
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")


@router.get("/", response_model=List[DocumentInfo])
async def list_documents():
    """列出已索引的所有文档"""
    vector_store = get_vector_store()
    return vector_store.list_documents()


@router.delete("/{doc_id}")
async def delete_document(doc_id: str):
    """删除文档（向量库 + 磁盘文件）"""
    vector_store = get_vector_store()
    vector_store.delete_document(doc_id)

    # 清理磁盘文件
    upload_dir = Path(settings.UPLOAD_DIR)
    for file_path in upload_dir.glob(f"{doc_id}.*"):
        try:
            file_path.unlink()
        except Exception as e:
            logger.warning(f"Failed to delete file {file_path}: {e}")

    return {"message": "Document deleted", "doc_id": doc_id}
