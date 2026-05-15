"""文档解析：把各种格式的文件转成纯文本"""
import os
from pathlib import Path
from typing import List
import logging

from pypdf import PdfReader
from docx import Document as DocxDocument
import markdown

logger = logging.getLogger(__name__)


class DocumentParser:
    """统一的文档解析器，按文件后缀分发到对应解析方法"""

    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}

    @classmethod
    def parse(cls, file_path: str) -> str:
        """解析文档，返回纯文本"""
        ext = Path(file_path).suffix.lower()
        if ext not in cls.SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {ext}")

        parsers = {
            ".pdf": cls._parse_pdf,
            ".docx": cls._parse_docx,
            ".md": cls._parse_markdown,
            ".txt": cls._parse_txt,
        }
        return parsers[ext](file_path)

    @staticmethod
    def _parse_pdf(file_path: str) -> str:
        """PDF 解析：逐页提取文本"""
        reader = PdfReader(file_path)
        texts = []
        for i, page in enumerate(reader.pages):
            try:
                text = page.extract_text()
                if text and text.strip():
                    texts.append(f"[Page {i + 1}]\n{text}")
            except Exception as e:
                logger.warning(f"PDF page {i} parse failed: {e}")
        return "\n\n".join(texts)

    @staticmethod
    def _parse_docx(file_path: str) -> str:
        """Word 解析：段落 + 表格"""
        doc = DocxDocument(file_path)
        parts = []

        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text)

        # 处理表格：转成 Markdown 表格格式，便于 LLM 理解
        for table in doc.tables:
            table_text = []
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                table_text.append(" | ".join(cells))
            if table_text:
                parts.append("\n".join(table_text))

        return "\n\n".join(parts)

    @staticmethod
    def _parse_markdown(file_path: str) -> str:
        """Markdown：保留原始内容，LLM 对 MD 格式理解很好"""
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def _parse_txt(file_path: str) -> str:
        """纯文本：尝试多种编码"""
        for encoding in ["utf-8", "gbk", "latin-1"]:
            try:
                with open(file_path, "r", encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("Cannot decode file with common encodings")


class TextSplitter:
    """文本切分：递归字符切分，保留语义边界"""

    SEPARATORS = ["\n\n", "\n", "。", "！", "？", ".", "!", "?", " ", ""]

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split(self, text: str) -> List[str]:
        """递归切分：优先在大粒度分隔符处切，保持语义完整"""
        return self._split_recursive(text, self.SEPARATORS)

    def _split_recursive(self, text: str, separators: List[str]) -> List[str]:
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []

        separator = separators[0]
        remaining = separators[1:] if len(separators) > 1 else [""]

        if separator == "":
            # 兜底：按字符强制切分
            return self._force_split(text)

        splits = text.split(separator)
        chunks = []
        current = ""

        for piece in splits:
            piece_with_sep = piece + separator if separator else piece

            if len(current) + len(piece_with_sep) <= self.chunk_size:
                current += piece_with_sep
            else:
                if current:
                    chunks.append(current.strip())
                # 当前片段过大,递归用更细的分隔符
                if len(piece_with_sep) > self.chunk_size:
                    chunks.extend(self._split_recursive(piece_with_sep, remaining))
                    current = ""
                else:
                    current = piece_with_sep

        if current.strip():
            chunks.append(current.strip())

        return self._add_overlap(chunks)

    def _force_split(self, text: str) -> List[str]:
        """字符级强切（极端情况兜底）"""
        return [
            text[i : i + self.chunk_size]
            for i in range(0, len(text), self.chunk_size - self.chunk_overlap)
        ]

    def _add_overlap(self, chunks: List[str]) -> List[str]:
        """相邻 chunk 间添加重叠，避免语义割裂"""
        if self.chunk_overlap <= 0 or len(chunks) <= 1:
            return chunks

        result = [chunks[0]]
        for i in range(1, len(chunks)):
            prev_tail = chunks[i - 1][-self.chunk_overlap :]
            result.append(prev_tail + chunks[i])
        return result
