"""LLM 抽象层 v2：支持 OpenAI / DeepSeek / Aliyun / Moonshot / Anthropic"""
import logging
from abc import ABC, abstractmethod
from typing import AsyncGenerator, List, Dict

from openai import AsyncOpenAI
from anthropic import AsyncAnthropic

from app.core.config import settings

logger = logging.getLogger(__name__)


class BaseLLM(ABC):
    @abstractmethod
    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
    ) -> AsyncGenerator[str, None]:
        ...


class OpenAICompatibleLLM(BaseLLM):
    """OpenAI 兼容协议：覆盖 OpenAI、DeepSeek、阿里云、Moonshot、Qwen 等"""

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
            logger.error(f"LLM error: {e}")
            yield f"\n\n[Error: {str(e)}]"


class AnthropicLLM(BaseLLM):
    def __init__(self, api_key: str, model: str):
        self.client = AsyncAnthropic(api_key=api_key)
        self.model = model

    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.3,
    ) -> AsyncGenerator[str, None]:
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
    """工厂函数"""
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
    elif provider in ("aliyun", "dashscope"):
        return OpenAICompatibleLLM(
            api_key=settings.ALIYUN_API_KEY,
            base_url=settings.ALIYUN_BASE_URL,
            model=settings.ALIYUN_MODEL,
        )
    elif provider == "moonshot":
        return OpenAICompatibleLLM(
            api_key=settings.MOONSHOT_API_KEY,
            base_url=settings.MOONSHOT_BASE_URL,
            model=settings.MOONSHOT_MODEL,
        )
    elif provider == "anthropic":
        return AnthropicLLM(
            api_key=settings.ANTHROPIC_API_KEY,
            model=settings.ANTHROPIC_MODEL,
        )
    else:
        logger.warning(f"未知 provider '{provider}', 回退 OPENAI_* 配置")
        return OpenAICompatibleLLM(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
            model=settings.OPENAI_MODEL,
        )
