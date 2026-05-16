"""LLM 抽象层：统一不同厂商 API，支持流式输出

设计要点：
- 用 AsyncGenerator 流式输出，前端可实时显示
- 抽象成 BaseLLM 接口，新增厂商只需实现一个子类
- OpenAI 兼容协议（DeepSeek/Qwen/Moonshot 等）共用一套实现
"""
import logging
from abc import ABC, abstractmethod
from typing import AsyncGenerator, List, Dict

from openai import AsyncOpenAI
from anthropic import AsyncAnthropic

from app.core.config import settings

logger = logging.getLogger(__name__)


class BaseLLM(ABC):
    """LLM 基类，定义统一接口"""

    @abstractmethod
    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
    ) -> AsyncGenerator[str, None]:
        """流式对话：yield 出每个 token 的增量"""
        ...


class OpenAICompatibleLLM(BaseLLM):
    """OpenAI 兼容协议：覆盖 OpenAI、DeepSeek、Qwen、Moonshot 等"""

    def __init__(self, api_key: str, base_url: str, model: str):
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
    ) -> AsyncGenerator[str, None]:
        try:
            stream = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            logger.error(f"OpenAI compatible LLM error: {e}")
            yield f"\n\n[Error: {str(e)}]"


class AnthropicLLM(BaseLLM):
    """Anthropic Claude"""

    def __init__(self, api_key: str, model: str):
        self.client = AsyncAnthropic(api_key=api_key)
        self.model = model

    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
    ) -> AsyncGenerator[str, None]:
        # Anthropic 把 system 消息单独拎出来
        system = ""
        chat_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system = msg["content"]
            else:
                chat_messages.append(msg)

        try:
            async with self.client.messages.stream(
                model=self.model,
                max_tokens=4096,
                temperature=temperature,
                system=system,
                messages=chat_messages,
            ) as stream:
                async for text in stream.text_stream:
                    yield text
        except Exception as e:
            logger.error(f"Anthropic LLM error: {e}")
            yield f"\n\n[Error: {str(e)}]"


def get_llm() -> BaseLLM:
    """工厂函数：根据配置返回对应的 LLM 实例"""
    provider = settings.LLM_PROVIDER.lower()

    if provider == "openai":
        return OpenAICompatibleLLM(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
            model=settings.OPENAI_MODEL,
        )
    elif provider == "deepseek":
        return OpenAICompatibleLLM(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url=settings.DEEPSEEK_BASE_URL,
            model=settings.DEEPSEEK_MODEL,
        )
    elif provider == "anthropic":
        return AnthropicLLM(
            api_key=settings.ANTHROPIC_API_KEY,
            model=settings.ANTHROPIC_MODEL,
        )
        # ====================== 新增：阿里云百炼 ======================
    elif provider == "aliyun":
        return OpenAICompatibleLLM(
            api_key=settings.ALIYUN_API_KEY,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            model=settings.ALIYUN_MODEL,
        )
    # ============================================================
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")
