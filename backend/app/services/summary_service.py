"""摘要 + 思维导图服务 v5

修复：
1. 思维导图根节点用合法的 ((文字)) 双括号（不是三括号）
2. _clean_mindmap 加自动修复：把误写的 ((( ))) 三括号降级为双括号
3. 一级节点也用 ((文字)) 让形状统一好看
"""
import json
import re
import logging
from typing import List, Dict, Any

from app.services.llm import get_llm
from app.services.vector_store import get_vector_store

logger = logging.getLogger(__name__)


SUMMARY_PROMPT = """你是一个专业的文档分析助手。请基于以下文档内容，生成结构化分析。

文档片段：
{content}

请严格按以下 JSON 格式输出（不要任何额外说明、不要 markdown 代码块）：

{{
  "summary": "300-500 字的整体摘要，介绍文档的主题、核心内容、贡献和结论",
  "keywords": ["关键词1", "关键词2", ... 共 8-12 个],
  "outline": "章节大纲，每行一个章节，格式：序号. 章节标题 - 简短描述"
}}

要求：
- summary 必须是连贯的段落，不要列表
- keywords 优先选专有名词、技术术语
- outline 反映文档的真实结构
- 用中文输出"""


# ⭐ v5：用合法的 mermaid mindmap 语法
MINDMAP_PROMPT = """你的任务：把一篇论文转成一张「内容型思维导图」。读者扫一眼图就要知道论文到底做了什么。

## 核心原则
**所有节点必须是具体的方法名 / 机制名 / 数字 / 对比对象，绝对不要用"系统设计"、"相关工作"、"性能评估"这种空洞章节名。**

## 论文资料
摘要：{summary}

大纲：{outline}

关键词：{keywords}

## 输出规则（严格遵守 Mermaid 语法）

### 节点形状（重要！只能用这些）
- 根节点：`root((文字))` —— 注意是【两个】圆括号，不是三个
- 一级节点：`节点名` —— 前面加 emoji，直接写文字，不要任何括号
- 二级节点：直接写文字，不要括号

### 层级（最多 3 层，用 2 空格缩进区分）

**根节点（1 个）**：论文提出的具体方法/系统名称
- ✅ `root((CAEC框架))`
- ❌ 不要写 `root(((CAEC)))` （三括号是错的！）
- ❌ 不要写 `root((论文))` （太空洞）

**一级节点（4-6 个）**：emoji + 具体内容，从这些角度选：
- 🎯 + 解决的痛点
- 💡 + 核心方法名
- 🔑 + 关键创新
- 📊 + 实验数字
- ⚖️ + 对比对象
- 🚀 + 应用/未来

**二级节点（每个一级下 2-4 个）**：具体名词、数字、机制

### 节点文字规则
- 每个节点 2-12 个汉字
- 保留专有名词英文（CSM、RMM、CCA、SEV-SNP）
- 保留数字（209x加速、68篇引用）
- 禁止字符：( ) [ ] {{ }} # < > ` " （根节点的双括号除外）

### 格式
- 直接输出 Mermaid 代码，不要 ```mermaid 围栏，不要额外说明
- 必须以 mindmap 开头

## 正确示例（注意根节点只有两个括号）

mindmap
  root((CAEC框架))
    🎯 跨CVM通信瓶颈
      hypervisor加解密开销
      缺乏首类机制
    💡 CSM共享内存机制
      RMM访问控制
      attestation绑定
    🔑 首个inter-CVM机制
      硬件级隔离
      明文直接共享
    📊 209x周期减少
      细粒度授权开销低
    ⚖️ 对比基线
      vs SEV-SNP
      vs Intel TDX
    🚀 未来工作
      device直接访问
      细粒度权限

---

现在基于上面这篇真实论文，生成 Mermaid mindmap（直接输出代码，根节点记住只用两个括号）："""


class SummaryService:
    def __init__(self):
        self.llm = get_llm()
        self.vector_store = get_vector_store()

    async def generate_summary(self, doc_id: str) -> Dict[str, Any]:
        chunks = self._get_doc_chunks(doc_id)
        if not chunks:
            raise ValueError(f"No chunks found for doc {doc_id}")

        sampled = self._sample_chunks(chunks)
        content = "\n\n---\n\n".join(sampled)
        if len(content) > 8000:
            content = content[:8000] + "..."

        messages = [{"role": "user", "content": SUMMARY_PROMPT.format(content=content)}]
        full_response = ""
        async for delta in self.llm.stream_chat(messages, temperature=0.3):
            full_response += delta

        parsed = self._parse_json(full_response)

        try:
            mindmap = await self._generate_mindmap(
                summary=parsed["summary"],
                outline=parsed["outline"],
                keywords=parsed["keywords"],
            )
            parsed["mindmap"] = mindmap
        except Exception as e:
            logger.warning(f"Mindmap generation failed: {e}")
            parsed["mindmap"] = self._fallback_mindmap(parsed)

        return parsed

    async def _generate_mindmap(self, summary, outline, keywords) -> str:
        prompt = MINDMAP_PROMPT.format(
            summary=summary[:2500],
            outline=outline[:1500],
            keywords=", ".join(keywords[:15]),
        )
        messages = [{"role": "user", "content": prompt}]
        full = ""
        async for delta in self.llm.stream_chat(messages, temperature=0.5):
            full += delta
        return self._clean_mindmap(full)

    @staticmethod
    def _clean_mindmap(text: str) -> str:
        text = re.sub(r"```(?:mermaid)?\s*\n?", "", text)
        text = re.sub(r"```\s*$", "", text, flags=re.MULTILINE)
        text = text.strip()

        if not text.lower().startswith("mindmap"):
            idx = text.lower().find("mindmap")
            if idx >= 0:
                text = text[idx:]
            else:
                logger.warning(f"Mindmap invalid: {text[:100]}")
                return "mindmap\n  root((文档核心))\n    LLM生成失败"

        fixed_lines = []
        for line in text.split("\n"):
            stripped = line.lstrip()
            indent = len(line) - len(stripped)

            # ⭐ 关键修复：把三括号（或更多）降级为双括号
            # (((文字))) -> ((文字))    [[[文字]]] -> [文字]
            stripped = re.sub(r'\(\(\(+', '((', stripped)
            stripped = re.sub(r'\)\)\)+', '))', stripped)
            stripped = re.sub(r'\[\[\[+', '[', stripped)
            stripped = re.sub(r'\]\]\]+', ']', stripped)

            # 移除危险字符（保留括号形状）
            stripped = re.sub(r'[#`<>"]', '', stripped)

            fixed_lines.append(" " * indent + stripped)

        result = "\n".join(fixed_lines).strip()

        # 兜底校验：确保根节点括号配对
        # 如果第二行 root 的括号不配对，强制改成简单形式
        lines = result.split("\n")
        if len(lines) >= 2:
            root_line = lines[1]
            open_count = root_line.count("(")
            close_count = root_line.count(")")
            if open_count != close_count:
                # 括号不配对，提取文字重建
                root_text = re.sub(r'[()]', '', root_line).strip()
                lines[1] = f"  root(({root_text}))"
                result = "\n".join(lines)

        return result

    @staticmethod
    def _fallback_mindmap(parsed: Dict[str, Any]) -> str:
        keywords = parsed.get("keywords", [])[:6]
        lines = ["mindmap", "  root((文档核心))"]
        for kw in keywords:
            kw_clean = re.sub(r'[\(\)\[\]\{\}<>#`"]', '', kw)[:20]
            lines.append(f"    {kw_clean}")
        return "\n".join(lines)

    def _get_doc_chunks(self, doc_id: str) -> List[str]:
        all_data = self.vector_store.collection.get(where={"doc_id": doc_id}, limit=10000)
        items = list(zip(all_data["documents"], all_data["metadatas"]))
        items.sort(key=lambda x: x[1].get("chunk_index", 0))
        return [doc for doc, _ in items]

    def _sample_chunks(self, chunks: List[str]) -> List[str]:
        n = len(chunks)
        if n <= 12:
            return chunks
        head = chunks[:8]
        mid_start = n // 2 - 1
        mid = chunks[mid_start:mid_start + 3]
        tail = chunks[-2:]
        return head + mid + tail

    @staticmethod
    def _parse_json(text: str) -> Dict[str, Any]:
        text = re.sub(r'```(?:json)?\s*', '', text)
        text = re.sub(r'```\s*$', '', text)
        start = text.find('{')
        end = text.rfind('}')
        if start == -1 or end == -1:
            raise ValueError(f"No JSON found: {text[:200]}")
        data = json.loads(text[start:end + 1])
        return {
            "summary": data.get("summary", "").strip(),
            "keywords": data.get("keywords", []) if isinstance(data.get("keywords"), list) else [],
            "outline": data.get("outline", "").strip(),
        }


_summary_service = None


def get_summary_service() -> SummaryService:
    global _summary_service
    if _summary_service is None:
        _summary_service = SummaryService()
    return _summary_service
