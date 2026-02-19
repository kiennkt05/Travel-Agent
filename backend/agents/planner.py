from dotenv import load_dotenv

load_dotenv(override=True)
import time
from agents.base_agent import BaseAgent
from agents.base_agent import resolve_model_settings
from prompt import PLANNER_PROMPT
from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_classic.agents import create_tool_calling_agent, AgentExecutor
from langchain_core.messages import AIMessage, HumanMessage, BaseMessage
from typing import List, Optional
from collections import defaultdict, deque
import json
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from utils.api_tracker import create_callback

# KHÔNG DÙNG TRONG PIPELINE


class Planner(BaseAgent):
    def __init__(self, model_name: Optional[str], model_provider: Optional[str], temperature=0.0, conversation_id: str = None):
        resolved_name, resolved_provider, resolved_temp, base_url = resolve_model_settings(
            model_name, model_provider, temperature
        )
        super().__init__(model_name=resolved_name, model_provider=resolved_provider, temperature=resolved_temp)
        self.conversation_id = conversation_id or "default"
        self.callback = create_callback(self.conversation_id)
        extra_kwargs = {}
        if base_url:
            extra_kwargs["base_url"] = base_url
        # Override LLM with callback
        self.llm = init_chat_model(
            model=resolved_name,
            model_provider=resolved_provider,
            temperature=resolved_temp,
            callbacks=[self.callback],
            **extra_kwargs,
        )
        self.tools = []

        # Create prompt template
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", PLANNER_PROMPT),
                MessagesPlaceholder(variable_name="chat_history"),
                MessagesPlaceholder(variable_name="question"),
                MessagesPlaceholder(variable_name="agent_scratchpad"),
            ]
        )

        # Create agent from prompt template
        Agent_calling = create_tool_calling_agent(
            self.llm, tools=self.tools, prompt=prompt
        )

        self.PlanExecutor = AgentExecutor(
            agent=Agent_calling,
            tools=self.tools,
            verbose=False,
            handle_parsing_errors=True,
        )

    def safe_invoke(self, input, retries=5, delay=2):
        for i in range(retries):
            try:
                return self.PlanExecutor.invoke(input, config={"callbacks": [self.callback]})
            except Exception as e:
                if i < retries - 1:
                    print(f"[Retry {i+1}/{retries}] Planner error: {type(e).__name__}. Waiting {delay}s...")
                    time.sleep(delay)
                else:
                    raise
        raise Exception("Model vẫn quá tải sau nhiều lần thử lại.")

    def run(self, query: str, chat_history: List[BaseMessage]):
        print("=" * 50 + " PLANNER " + "=" * 50)
        
        response = self.safe_invoke(
            {"question": [HumanMessage(content=query)], "chat_history": chat_history}
        )
        try:
            result = response["output"].strip()

            # Bỏ ```json và ``` nếu có
            if result.startswith("```json"):
                result = result[len("```json") :].strip()
            if result.endswith("```"):
                result = result[:-3].strip()
            tasks = json.loads(result)
            return tasks
        except Exception as e:
            print("Lỗi parse JSON:", e)
            return [
                {"id": "task_1", "description": response["output"]}
            ]

def main():
    planner = Planner(None, None)
    chat_history = [
        HumanMessage(content="Xin chào"),
        AIMessage(content="Xin chào, bạn muốn làm gì hôm nay?"),
    ]
    query = "Các địa điểm đi du lịch hay ho ở miền Bắc?"
    response = planner.run(query=query, chat_history=chat_history)
    print(response)


if __name__ == "__main__":
    main()
