"""文档解析 v4：修复 _add_overlap 重复 bug

核心改动：
1. _split_recursive 内部不再调用 _add_overlap（避免递归中重复加 overlap）
2. _add_overlap 只在最外层 split() 调用一次
3. overlap 实现改为"取上一个 chunk 末尾 N 字符前置到当前 chunk 开头"，
   只在 chunk 本身没包含这部分内容时才加（防重复）
"""
import os
import re
from pathlib import Path
from typing import List
import logging

import fitz  # PyMuPDF
from docx import Document as DocxDocument

logger = logging.getLogger(__name__)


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
        """PDF 解析：用 PyMuPDF blocks 模式"""
        doc = fitz.open(file_path)
        all_pages = []

        for page_num, page in enumerate(doc):
            try:
                blocks = page.get_text("blocks", sort=True)

                page_parts = [f"[Page {page_num + 1}]"]
                for block in blocks:
                    if len(block) < 5:
                        continue
                    block_text = block[4].strip()
                    if not block_text:
                        continue
                    block_text = re.sub(r'\n+', ' ', block_text)
                    page_parts.append(block_text)

                all_pages.append('\n\n'.join(page_parts))
            except Exception as e:
                logger.warning(f"PDF page {page_num} parse failed: {e}")

        doc.close()
        return '\n\n'.join(all_pages)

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
        """文本归一化"""
        text = text.replace('\t', ' ')
        text = re.sub(r' {2,}', ' ', text)
        text = '\n'.join(line.strip() for line in text.split('\n'))
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'\n\s*\n', '\n\n', text)
        return text.strip()


class TextSplitter:
    """文本切分器（v4）：修复 overlap 重复 bug

    关键改动：
    - _split_recursive 只负责切分，不加 overlap
    - _add_overlap 只在最外层调用一次
    """

    SEPARATORS = ["\n\n", "\n", "。", ". ", "！", "？", "!", "?", "; ", ", ", " ", ""]

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 100):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split(self, text: str) -> List[str]:
        """主入口：先切分，再统一加 overlap"""
        # 第一步：纯切分，不加 overlap
        raw_chunks = self._split_recursive(text, self.SEPARATORS)
        # 第二步：过滤太短的 chunk
        raw_chunks = [c.strip() for c in raw_chunks if len(c.strip()) >= 50]
        # 第三步：统一加 overlap（只此一次）
        return self._add_overlap(raw_chunks)

    def _split_recursive(self, text: str, separators: List[str]) -> List[str]:
        """递归切分：不再加 overlap"""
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

        return chunks  # 注意：不再调用 _add_overlap

    def _force_split(self, text: str) -> List[str]:
        """字符级强切（极端情况兜底）"""
        step = max(self.chunk_size - self.chunk_overlap, 1)
        return [text[i: i + self.chunk_size] for i in range(0, len(text), step)]

    def _add_overlap(self, chunks: List[str]) -> List[str]:
        """在已切分好的 chunks 之间加 overlap

        策略：
        - 每个 chunk[i]（i >= 1）的开头加上 chunk[i-1] 的末尾 N 字符
        - 但要检查 chunk[i] 本身有没有已经包含这部分（避免重复）
        """
        if self.chunk_overlap <= 0 or len(chunks) <= 1:
            return chunks

        result = [chunks[0]]
        for i in range(1, len(chunks)):
            prev_chunk = chunks[i - 1]
            curr_chunk = chunks[i]

            # 取上一个 chunk 末尾的 overlap
            overlap_text = prev_chunk[-self.chunk_overlap:] if len(prev_chunk) > self.chunk_overlap else prev_chunk

            # 关键防重复检查：如果 curr_chunk 开头已经包含 overlap_text 的后半部分，就不加
            # 检查 overlap_text 的后 30 字符是否出现在 curr_chunk 的前 150 字符内
            check_segment = overlap_text[-30:].strip()
            if check_segment and check_segment in curr_chunk[:150]:
                # 已经有重叠了，不重复加
                result.append(curr_chunk)
            else:
                # 加 overlap，用 "..." 分隔表明这是衔接内容
                result.append(overlap_text + " " + curr_chunk)

        return result