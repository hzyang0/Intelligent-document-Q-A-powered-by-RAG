"""文档解析 v5：在每个 block 头部插入 [PAGE:N] 标记

后续 chunking 后可以从 chunk 文本里反查出页码，给前端 PDF 跳转用
"""
import os
import re
from pathlib import Path
from typing import List, Tuple
import logging

import fitz
from docx import Document as DocxDocument

logger = logging.getLogger(__name__)

PAGE_TAG_PATTERN = re.compile(r'\[PAGE:(\d+)\]')


class DocumentParser:
    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".txt"}

    @classmethod
    def parse(cls, file_path: str) -> str:
        ext = Path(file_path).suffix.lower()
        if ext not in cls.SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {ext}")

        parsers = {
            ".pdf": cls._parse_pdf,
            ".docx": cls._parse_docx,
            ".md": cls._parse_markdown,
            ".txt": cls._parse_txt,
        }
        text = parsers[ext](file_path)
        return cls._normalize_text(text)

    @staticmethod
    def _parse_pdf(file_path: str) -> str:
        """PDF 解析：每个 block 前加 [PAGE:N] 标记"""
        doc = fitz.open(file_path)
        all_parts = []

        for page_num, page in enumerate(doc):
            try:
                blocks = page.get_text("blocks", sort=True)
                page_num_1based = page_num + 1

                for block in blocks:
                    if len(block) < 5:
                        continue
                    block_text = block[4].strip()
                    if not block_text:
                        continue
                    block_text = re.sub(r'\n+', ' ', block_text)
                    # 在每个 block 前插入页码标记
                    all_parts.append(f"[PAGE:{page_num_1based}] {block_text}")
            except Exception as e:
                logger.warning(f"PDF page {page_num} parse failed: {e}")

        doc.close()
        return '\n\n'.join(all_parts)

    @staticmethod
    def _parse_docx(file_path: str) -> str:
        doc = DocxDocument(file_path)
        parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text)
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
        with open(file_path, "r", encoding="utf-8") as f:
            return f.read()

    @staticmethod
    def _parse_txt(file_path: str) -> str:
        for encoding in ["utf-8", "gbk", "latin-1"]:
            try:
                with open(file_path, "r", encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
        raise ValueError("Cannot decode file with common encodings")

    @staticmethod
    def _normalize_text(text: str) -> str:
        text = text.replace('\t', ' ')
        text = re.sub(r' {2,}', ' ', text)
        text = '\n'.join(line.strip() for line in text.split('\n'))
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'\n\s*\n', '\n\n', text)
        return text.strip()


def extract_page_number(chunk_text: str) -> int | None:
    """从 chunk 文本里提取页码（用第一个 [PAGE:N] 标记）"""
    m = PAGE_TAG_PATTERN.search(chunk_text)
    return int(m.group(1)) if m else None


class TextSplitter:
    """切分器（v5）：不再过滤 [PAGE:N] 标记，让它跟着 chunk 走"""

    SEPARATORS = ["\n\n", "\n", "。", ". ", "！", "？", "!", "?", "; ", ", ", " ", ""]

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 100):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split(self, text: str) -> List[str]:
        raw_chunks = self._split_recursive(text, self.SEPARATORS)
        raw_chunks = [c.strip() for c in raw_chunks if len(c.strip()) >= 50]
        return self._add_overlap(raw_chunks)

    def _split_recursive(self, text: str, separators: List[str]) -> List[str]:
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []

        separator = separators[0]
        remaining = separators[1:] if len(separators) > 1 else [""]

        if separator == "":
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
                if len(piece_with_sep) > self.chunk_size:
                    chunks.extend(self._split_recursive(piece_with_sep, remaining))
                    current = ""
                else:
                    current = piece_with_sep

        if current.strip():
            chunks.append(current.strip())

        return chunks

    def _force_split(self, text: str) -> List[str]:
        step = max(self.chunk_size - self.chunk_overlap, 1)
        return [text[i: i + self.chunk_size] for i in range(0, len(text), step)]

    def _add_overlap(self, chunks: List[str]) -> List[str]:
        if self.chunk_overlap <= 0 or len(chunks) <= 1:
            return chunks

        result = [chunks[0]]
        for i in range(1, len(chunks)):
            prev_chunk = chunks[i - 1]
            curr_chunk = chunks[i]
            overlap_text = prev_chunk[-self.chunk_overlap:] if len(prev_chunk) > self.chunk_overlap else prev_chunk
            check_segment = overlap_text[-30:].strip()
            if check_segment and check_segment in curr_chunk[:150]:
                result.append(curr_chunk)
            else:
                result.append(overlap_text + " " + curr_chunk)
        return result
