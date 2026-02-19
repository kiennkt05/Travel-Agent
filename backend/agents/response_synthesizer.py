from dotenv import load_dotenv

load_dotenv(override=True)
import time
from agents.base_agent import BaseAgent
from agents.base_agent import resolve_model_settings
from prompt import SYNTHESIZER_PROMPT
from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_classic.agents import create_tool_calling_agent, AgentExecutor
from langchain_core.messages import AIMessage, HumanMessage, BaseMessage
import json
from typing import List, Optional
import sys
import os
import re
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from utils.api_tracker import create_callback


def convert_table_to_list(text: str) -> str:
    """
    Convert markdown tables to list format, especially for itinerary/schedule tables.
    """
    # Pattern to match markdown tables
    table_pattern = r'\|[^\n]+\|\n\|[-\s|:]+\|\n(?:\|[^\n]+\|\n?)+'
    
    def replace_table(match):
        table_text = match.group(0)
        lines = [line.strip() for line in table_text.split('\n') if line.strip() and not re.match(r'^\|[-:\s|]+\|$', line.strip())]
        
        if len(lines) < 2:
            return table_text  # Not a valid table, return as is
        
        # First line is header
        header_line = lines[0]
        headers = [h.strip() for h in header_line.split('|') if h.strip()]
        
        # Check if it's an itinerary table (has "Ngày", "Sáng", "Trưa", etc.)
        is_itinerary = any(keyword in ' '.join(headers).lower() for keyword in ['ngày', 'sáng', 'trưa', 'chiều', 'tối'])
        
        if is_itinerary and len(headers) >= 3:
            # Convert to itinerary list format
            result = []
            for line in lines[1:]:  # Skip header
                cells = [c.strip() for c in line.split('|') if c.strip()]
                if len(cells) >= 2:
                    day = cells[0] if cells[0] else "Ngày"
                    result.append(f"**{day}:**")
                    if len(cells) > 1 and cells[1]:
                        result.append(f"- Sáng: {cells[1]}")
                    if len(cells) > 2 and cells[2]:
                        result.append(f"- Trưa: {cells[2]}")
                    if len(cells) > 3 and cells[3]:
                        result.append(f"- Chiều/Tối: {cells[3]}")
                    result.append("")  # Empty line between days
            
            return "\n".join(result)
        else:
            # Convert to simple list format
            result = []
            for line in lines[1:]:  # Skip header
                cells = [c.strip() for c in line.split('|') if c.strip()]
                if cells:
                    result.append(f"- {': '.join(cells)}")
            return "\n".join(result)
    
    # Replace all tables in the text
    converted_text = re.sub(table_pattern, replace_table, text, flags=re.MULTILINE)
    return converted_text


class Synthesizer(BaseAgent):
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
                ("system", SYNTHESIZER_PROMPT),
                MessagesPlaceholder(variable_name="question"),
                MessagesPlaceholder(variable_name="tasks_list"),
                MessagesPlaceholder(variable_name="agent_scratchpad"),
            ]
        )

        # Create agent from prompt template
        Agent_calling = create_tool_calling_agent(
            self.llm, tools=self.tools, prompt=prompt
        )

        self.SynthesizeExecutor = AgentExecutor(
            agent=Agent_calling,
            tools=self.tools,
            verbose=False,
            handle_parsing_errors=True,
        )

    def safe_invoke(self, input, retries=5, delay=2):
        for i in range(retries):
            try:
                return self.SynthesizeExecutor.invoke(input, config={"callbacks": [self.callback]})
            except Exception as e:
                if i < retries - 1:
                    print(f"[Retry {i+1}/{retries}] Synthesizer error: {type(e).__name__}. Waiting {delay}s...")
                    time.sleep(delay)
                else:
                    raise
        raise Exception("Model vẫn quá tải sau nhiều lần thử lại.")

    def run(self, question: str, completed_tasks: list[dict]) -> str:
        """
        Tổng hợp kết quả từ các task đã hoàn thành để trả lời câu hỏi gốc.

        Args:
            question: Câu hỏi gốc của người dùng.
            completed_tasks: List các dictionary, mỗi dict là một task đã hoàn thành.

        Returns:
            Câu trả lời cuối cùng đã được tổng hợp.
        """
        print("=" * 50 + " SYNTHESIZER " + "=" * 50)

        formatted_tasks = "Dưới đây là kết quả của các tác vụ con đã được thực hiện để trả lời câu hỏi:\n\n"
        for task in completed_tasks:
            formatted_tasks += f"--- START TASK ---\n"
            formatted_tasks += f"ID Task: {task.get('id', 'N/A')}\n"
            formatted_tasks += f"Mô tả Task: {task.get('description', 'N/A')}\n"
            response_str = json.dumps(
                task.get("response", "Không có kết quả"), indent=2, ensure_ascii=False
            )
            formatted_tasks += f"Kết quả Task:\n{response_str}\n"
            formatted_tasks += f"--- END TASK ---\n\n"

        input_data = {
            "question": [
                HumanMessage(content=f'Câu hỏi gốc cần trả lời là: "{question}"')
            ],
            "tasks_list": [HumanMessage(content=formatted_tasks)],
        }

        result = self.safe_invoke(input_data)

        output = result.get(
            "output", "Rất tiếc, tôi không thể tổng hợp được câu trả lời."
        )
        
        # Convert any tables to list format
        output = convert_table_to_list(output)
        
        return output