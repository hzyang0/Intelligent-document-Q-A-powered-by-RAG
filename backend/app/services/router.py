"""智能问题路由：判断问题类型走不同链路

类型：
- summary: 宏观问题 → 用预生成摘要回答
- detail: 细节问题 → 走 RAG
- chitchat: 闲聊 → 直接拒答
"""
import json
import logging
from typing import Literal

from app.services.llm import get_llm

logger = logging.getLogger(__name__)

RouteType = Literal["summary", "detail", "chitchat"]


ROUTER_PROMPT = """你是一个问题分类器。判断用户问题属于哪种类型：

【summary】宏观/总结类问题
示例：
- 这篇论文讲了什么
- 总结一下这个文档
- 主要内容是什么
- 核心贡献有哪些
- 文章的研究方向

【detail】细节/具体内容类问题
示例：
- 第 3 章具体讲了什么
- Arm CCA 的实现细节
- 实验结果如何
- 这个算法的复杂度
- 公式 X 怎么推导的

【chitchat】闲聊/无关问题
示例：
- 你好
- 今天天气怎么样
- 你是谁
- 帮我写首诗

用户问题：{query}

请严格输出 JSON（不要任何额外说明）：
{{"type": "summary|detail|chitchat", "reason": "一句话说明判断依据"}}"""


class QuestionRouter:
    def __init__(self):
        self.llm = get_llm()

    async def route(self, query: str) -> RouteType:
        try:
            messages = [
                {"role": "user", "content": ROUTER_PROMPT.format(query=query)}
            ]

            full_response = ""
            async for delta in self.llm.stream_chat(messages, temperature=0.0):
                full_response += delta

            start = full_response.find('{')
            end = full_response.rfind('}')
            if start == -1 or end == -1:
                logger.warning(f"Router LLM no JSON: {full_response[:200]}")
                return "detail"

            data = json.loads(full_response[start:end + 1])
            route_type = data.get("type", "detail")

            if route_type not in ("summary", "detail", "chitchat"):
                logger.warning(f"Router invalid type: {route_type}")
                return "detail"

            logger.info(f"路由结果: 「{query}」 → {route_type} ({data.get('reason', '')})")
            return route_type

        except Exception as e:
            logger.exception(f"Router failed: {e}")
            return "detail"  # 失败时降级到 detail


_router = None


def get_router() -> QuestionRouter:
    global _router
    if _router is None:
        _router = QuestionRouter()
    return _router
