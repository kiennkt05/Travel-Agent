from abc import ABC, abstractmethod
import os
from typing import Optional
from langchain_core.messages import BaseMessage
from langchain.chat_models import init_chat_model


def resolve_model_settings(
    model_name: Optional[str] = None,
    model_provider: Optional[str] = None,
    temperature: float = 0.0,
):
    """
    Resolve model settings based on env flag USE_GROQ.

    Env vars:
      MODEL_NAME
      MODEL_PROVIDER
      OPENAI_BASE_URL (used for Groq OpenAI-compatible endpoint)
    """

    name = model_name or os.getenv("MODEL_NAME", "openai/gpt-oss-120b")
    provider = model_provider or os.getenv("MODEL_PROVIDER", "openai")
    base_url = os.getenv("OPENAI_BASE_URL")

    return name, provider, temperature, base_url


class BaseAgent(ABC):
    def __init__(
        self,
        model_name: Optional[str] = None,
        model_provider: Optional[str] = None,
        temperature: float = 0.0,
    ):
        """Base Framework for all agents

        Args:
            model_name (str): name of the model used
            model_provider (str): name of the provider
            temperature (float, optional): adjust the level of creativity. Defaults to 0.
        """
        resolved_name, resolved_provider, resolved_temp, base_url = resolve_model_settings(
            model_name, model_provider, temperature
        )

        extra_kwargs = {}
        if base_url:
            extra_kwargs["base_url"] = base_url

        self.llm = init_chat_model(
            model=resolved_name,
            model_provider=resolved_provider,
            temperature=resolved_temp,
            **extra_kwargs,
        )

    @abstractmethod
    def safe_invoke(self, *args, **kwargs):
        """
        Args:
            Method for safe invoking.
        """
        pass

    @abstractmethod
    def run(self, *args, **kwargs):
        """
        Method for agent to execute the task.
        """
        pass
