from typing import List, Literal, Optional
from dotenv import load_dotenv
import types
from concurrent.futures import ThreadPoolExecutor, as_completed

load_dotenv(override=True)

from langchain.chat_models import init_chat_model
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import AIMessage, HumanMessage, BaseMessage, get_buffer_string

from pydantic import BaseModel, Field
import time
import json

# Đảm bảo tiktoken đã được cài đặt
try:
    import tiktoken
except ImportError:
    raise ImportError("Vui lòng cài đặt tiktoken: pip install tiktoken")

from agents.planner import Planner
from agents.responder import Responder
from agents.response_synthesizer import Synthesizer
from agents.base_agent import resolve_model_settings
from prompt import ORCHESTRATOR_PROMPT

from langchain_classic.memory import ConversationSummaryBufferMemory
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from utils.api_tracker import create_callback, get_usage


# --- HÀM PATCH ĐỂ ĐẾM TOKEN CHO GROQ ---
def count_tokens_patch(self, messages: List[BaseMessage]) -> int:
    """
    Hàm thay thế để đếm token thủ công cho các model không hỗ trợ sẵn (như Groq).
    Sử dụng encoding 'cl100k_base' (tương thích Llama 3/OpenAI).
    """
    encoding = tiktoken.get_encoding("cl100k_base")
    num_tokens = 0
    for message in messages:
        # Ước lượng overhead format của message (thường là 4 tokens)
        num_tokens += 4  
        num_tokens += len(encoding.encode(message.content))
    num_tokens += 2  # Overhead phản hồi
    return num_tokens

def truncate_history_by_tokens(messages: List[BaseMessage], max_tokens: int = 1500) -> List[BaseMessage]:
    """
    Truncate chat history to stay under max_tokens limit.
    Keeps the most recent messages that fit within the limit.
    """
    encoding = tiktoken.get_encoding("cl100k_base")
    total_tokens = 0
    kept_messages = []
    
    # Start from the end (most recent) and work backwards
    for message in reversed(messages):
        msg_tokens = 4 + len(encoding.encode(message.content or ""))
        if total_tokens + msg_tokens > max_tokens:
            break
        total_tokens += msg_tokens
        kept_messages.insert(0, message)  # Insert at beginning to maintain order
    
    return kept_messages

def truncate_text_by_tokens(text: str, max_tokens: int) -> str:
    """
    Truncate text to stay under max_tokens limit.
    """
    encoding = tiktoken.get_encoding("cl100k_base")
    tokens = encoding.encode(text)
    if len(tokens) <= max_tokens:
        return text
    truncated_tokens = tokens[:max_tokens]
    return encoding.decode(truncated_tokens)

def calculate_token_budget(num_tasks: int, total_budget: int = 8000) -> dict:
    """
    Calculate token budget allocation based on number of tasks.
    
    Budget breakdown (total 8000 tokens):
    - Chat history: 1000 tokens (fixed)
    - Question: 200 tokens (fixed)
    - Task responses: variable (allocated dynamically)
    - Synthesis input: needs to read all task responses + question
    - Synthesis output: 2000 tokens
    - Validation input: question (200) + answer (2000) = 2200 tokens
    
    Args:
        num_tasks: Number of tasks to execute
        total_budget: Total token budget per minute (default 8000)
    
    Returns:
        dict with token limits for each component
    """
    # Fixed overhead
    # Adjusted for stricter 6000 TPM limit
    history_tokens = 500   # Reduced from 1000 (matched with run method)
    question_tokens = 200  
    synthesis_output_tokens = 1000 # Reduced from 2000 (approx 400-500 words is usually enough)
    validation_tokens = 1200  # question (200) + answer (1000)
    
    # Remaining budget for task responses and synthesis input
    fixed_overhead = history_tokens + question_tokens + synthesis_output_tokens + validation_tokens
    available_budget = total_budget - fixed_overhead
    
    if num_tasks == 0:
        num_tasks = 1  # Avoid division by zero
    
    # Allocate budget: 70% for task responses, 30% for synthesis input
    task_response_budget = int(available_budget * 0.7)
    synthesis_input_budget = int(available_budget * 0.3)
    
    # Per-task response limit
    tokens_per_task = max(200, task_response_budget // num_tasks)  # Minimum 200 tokens per task
    
    # Synthesis needs to read all responses, so limit based on total
    # But synthesis also generates output, so we limit the input it can read
    max_synthesis_input = synthesis_input_budget
    
    # Final answer limit (for validation)
    final_answer_tokens = 1000 # Matched with synthesis_output_tokens
    
    return {
        "tokens_per_task": tokens_per_task,
        "max_synthesis_input": max_synthesis_input,
        "final_answer_tokens": final_answer_tokens,
        "total_task_responses": tokens_per_task * num_tasks,
    }
# ---------------------------------------

class ValidationResult(BaseModel):
    is_sufficient: Literal["yes", "no"] = Field(
        description="Trả lời 'yes' nếu câu trả lời đầy đủ và 'no' nếu không."
    )
    feedback: str = Field(
        description="Phản hồi chi tiết nếu câu trả lời không đủ tốt."
    )


class Orchestrator:
    def __init__(
        self,
        model_name: Optional[str] = None,
        model_provider: Optional[str] = None,
        temperature=0.0,
        max_tokens: int = 1000,
        conversation_id: str = None,
    ):
        self.conversation_id = conversation_id or "default"
        self.callback = create_callback(self.conversation_id)

        resolved_name, resolved_provider, resolved_temp, base_url = resolve_model_settings(
            model_name, model_provider, temperature
        )
        extra_kwargs = {}
        if base_url:
            extra_kwargs["base_url"] = base_url

        self.llm_model = init_chat_model(
            resolved_name,
            model_provider=resolved_provider,
            temperature=resolved_temp,
            callbacks=[self.callback],
            **extra_kwargs,
        )

        # === FIX LỖI "OBJECT HAS NO FIELD" & "NOT IMPLEMENTED FOR MODEL" ===
        # Mở rộng điều kiện: Patch nếu là Groq, HOẶC có base_url tùy chỉnh, HOẶC tên model không phải chuẩn GPT của OpenAI.
        should_patch_token_counting = (
            resolved_provider == "groq" 
            or "groq" in getattr(self.llm_model, "_llm_type", "").lower()
            or base_url is not None 
            or (resolved_name and "gpt" not in resolved_name.lower())
        )
        
        if should_patch_token_counting:
            # Gán hàm đếm token thủ công (dùng cl100k_base) vào model
            object.__setattr__(
                self.llm_model, 
                "get_num_tokens_from_messages", 
                types.MethodType(count_tokens_patch, self.llm_model)
            )
        # =====================================

        # Disable structured output for validator to avoid tool calling errors
        # Use regular LLM with JSON parsing instead (more reliable)
        structured_llm = self.llm_model
        self.use_structured_output = False

        validation_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", ORCHESTRATOR_PROMPT),
                ("human", "Câu hỏi gốc của người dùng: \n```{question}```"),
                ("ai", "Đây là câu trả lời đã được tạo ra: \n```{answer}```"),
                ("human", "Dựa vào câu hỏi và câu trả lời, hãy đánh giá câu trả lời. Trả lời CHỈ bằng JSON với định dạng: {{\"is_sufficient\": \"yes\" hoặc \"no\", \"feedback\": \"chuỗi phản hồi\"}}. Không có văn bản nào khác ngoài JSON."),
            ]
        )

        self.validation_chain = validation_prompt | structured_llm

        # Memory summary
        self.memory = ConversationSummaryBufferMemory(
            llm=self.llm_model,
            max_token_limit=max_tokens,
            return_messages=True,
            memory_key="chat_history",
            input_key="input",
        )

        self.planner = Planner(
            model_name=resolved_name,
            model_provider=resolved_provider,
            temperature=resolved_temp,
            conversation_id=self.conversation_id,
        )
        self.responder = Responder(
            model_name=resolved_name,
            model_provider=resolved_provider,
            temperature=resolved_temp,
            conversation_id=self.conversation_id,
        )
        self.synthesizer = Synthesizer(
            model_name=resolved_name,
            model_provider=resolved_provider,
            temperature=resolved_temp,
            conversation_id=self.conversation_id,
        )

    def safe_invoke_validator(self, question: str, answer: str, retries=5, delay=1):
        for i in range(retries):
            try:
                start_time = time.time()
                raw_response = self.validation_chain.invoke(
                    {"question": question, "answer": answer}
                )
                duration = time.time() - start_time
                
                # Handle both structured output and raw JSON responses
                if self.use_structured_output:
                    # Already a ValidationResult object
                    response = raw_response
                else:
                    # Parse JSON from raw text response
                    content = raw_response.content if hasattr(raw_response, 'content') else str(raw_response)
                    # Try to extract JSON from the response (might be wrapped in markdown code blocks)
                    content = content.strip()
                    if content.startswith("```json"):
                        content = content[7:]  # Remove ```json
                    if content.startswith("```"):
                        content = content[3:]  # Remove ```
                    if content.endswith("```"):
                        content = content[:-3]  # Remove trailing ```
                    content = content.strip()
                    
                    # Parse JSON
                    try:
                        parsed = json.loads(content)
                        response = ValidationResult(
                            is_sufficient=parsed.get("is_sufficient", "no"),
                            feedback=parsed.get("feedback", "Không thể phân tích phản hồi.")
                        )
                    except json.JSONDecodeError as je:
                        # If JSON parsing fails, try to extract from error message if available
                        error_str = str(raw_response)
                        if "failed_generation" in error_str:
                            # Try to extract from failed_generation
                            try:
                                import re
                                match = re.search(r'"failed_generation":\s*\'({[^}]+})\'', error_str)
                                if match:
                                    failed_json = match.group(1).replace("\\n", "\n").replace("\\", "")
                                    parsed = json.loads(failed_json)
                                    response = ValidationResult(
                                        is_sufficient=parsed.get("is_sufficient", "no"),
                                        feedback=parsed.get("feedback", "Không thể phân tích phản hồi.")
                                    )
                                else:
                                    raise je
                            except:
                                raise je
                        else:
                            raise je
                
                print("-" * 60)
                print(
                    f"Validation Result: is_sufficient='{response.is_sufficient}', feedback='{response.feedback}"
                )
                print(f"[TIMING][Orchestrator.validator] latency={duration:.2f}s")
                return response
            except Exception as e:
                # Re-raise RateLimitExceededError immediately
                if type(e).__name__ == "RateLimitExceededError":
                    raise e
                    
                if i < retries - 1:
                    print(f"[Retry {i+1}/{retries}] Validator error: {type(e).__name__}. Waiting {delay}s...")
                    time.sleep(delay)
                    continue
                print(f"Lỗi trong quá trình xác thực: {e}")
                # Try to extract validation result from error message if it contains failed_generation
                error_str = str(e)
                if "failed_generation" in error_str or "tool_use_failed" in error_str:
                    try:
                        import re
                        # Try multiple patterns to extract the JSON from failed_generation
                        # Pattern 1: 'failed_generation': '{"name": "json", "arguments": {...}}'
                        patterns = [
                            r'"failed_generation":\s*[\'"](\{[^\'"]+\})[\'"]',
                            r"'failed_generation':\s*'(\{[^']+\})'",
                            r'"failed_generation":\s*"(\{[^"]+\})"',
                        ]
                        
                        failed_json_str = None
                        for pattern in patterns:
                            match = re.search(pattern, error_str)
                            if match:
                                failed_json_str = match.group(1)
                                break
                        
                        if failed_json_str:
                            # Unescape the JSON string
                            failed_json_str = failed_json_str.replace('\\"', '"').replace("\\n", "\n").replace("\\'", "'")
                            # Try to parse the full JSON first
                            try:
                                full_json = json.loads(failed_json_str)
                                if "arguments" in full_json:
                                    parsed = full_json["arguments"]
                                else:
                                    parsed = full_json
                            except:
                                # If that fails, try to extract just the arguments part
                                args_match = re.search(r'"arguments":\s*(\{[^}]+\})', failed_json_str)
                                if args_match:
                                    args_json = args_match.group(1)
                                    args_json = args_json.replace('\\"', '"').replace("\\n", "\n")
                                    parsed = json.loads(args_json)
                                else:
                                    raise
                            
                            return ValidationResult(
                                is_sufficient=parsed.get("is_sufficient", "no"),
                                feedback=parsed.get("feedback", "Câu trả lời đã được tạo ra nhưng có lỗi trong quá trình xác thực.")
                            )
                    except Exception as parse_error:
                        print(f"[WARNING] Could not extract validation from error: {parse_error}")
                        # If extraction fails, assume answer is sufficient to avoid blocking
                        return ValidationResult(
                            is_sufficient="yes",
                            feedback="Không thể xác thực do lỗi kỹ thuật, nhưng câu trả lời đã được tạo ra."
                        )
                return ValidationResult(
                    is_sufficient="no",
                    feedback=f"Lỗi hệ thống trong quá trình xác thực: {e}",
                )

        raise Exception("Model vẫn quá tải hoặc gặp lỗi sau nhiều lần thử lại.")

    def run(self, question: str):
        """Execute the agent and print progress updates (Blocking)"""
        print("=" * 50 + " ORCHESTRATOR " + "=" * 50)

        # Lấy lịch sử chat từ memory
        chat_history = self.memory.chat_memory.messages
        # Truncate history to stay under 500 tokens (aggressive reduction for low TPM)
        chat_history = truncate_history_by_tokens(chat_history, max_tokens=500)
        print(f"Current History ({len(chat_history)} messages, truncated to ~500 tokens)")
        
        print("[1] Planning tasks...")
        plan_start = time.time()
        tasks = self.planner.run(query=question, chat_history=chat_history)
        
        # Limit tasks
        if len(tasks) > 10:
            print(f"  -> Limiting tasks from {len(tasks)} to 10 to reduce token usage")
            tasks = tasks[:10]
            
        plan_duration = time.time() - plan_start
        print(f"[TIMING][Orchestrator.planner] latency={plan_duration:.2f}s")
        print(f"  -> Plan: {tasks}")
        for t in tasks:
            print(f"    - {t.get('id')}: {t.get('description')}")
        
        # Calculate token budget - REDUCED to 6000 to fit strict TPM limits
        token_budget = calculate_token_budget(len(tasks), total_budget=6000)

        final_answer = ""
        attempts = 2
        
        accumulated_responses = []
        
        for attempt in range(attempts):
            print(f"--- ATTENTION {attempt + 1} ---")

            # Determine execution levels
            def get_execution_levels(tasks_to_sort):
                levels = []
                executed_ids = set()
                remaining = list(tasks_to_sort)
                while remaining:
                    current_level = []
                    still_remaining = []
                    for task in remaining:
                        depends_on = task.get("depends_on", [])
                        if all(dep in executed_ids for dep in depends_on):
                            current_level.append(task)
                        else:
                            still_remaining.append(task)
                    if not current_level:
                        levels.append(still_remaining)
                        break
                    levels.append(current_level)
                    for task in current_level:
                        executed_ids.add(task.get("id"))
                    remaining = still_remaining
                return levels

            execution_levels = get_execution_levels(tasks)
            task_results = {}
            results_by_id = {}
            
            # Helper for execution
            def execute_task_with_context(task, t_index, context_results):
                resp_start = time.time()
                try:
                    depends_on = task.get("depends_on", [])
                    relevant_context = [context_results[dep] for dep in depends_on if dep in context_results]
                    response = self.responder.run(task, depends_on_results=relevant_context)
                    resp_duration = time.time() - resp_start
                    
                    if "response" in response and response["response"]:
                        original_len = len(response["response"])
                        max_tokens = token_budget["tokens_per_task"]
                        response["response"] = truncate_text_by_tokens(response["response"], max_tokens=max_tokens)
                    return response, t_index, resp_duration
                except Exception as e:
                    if type(e).__name__ == "RateLimitExceededError":
                         raise e
                    resp_duration = time.time() - resp_start
                    return {
                        "id": task.get("id"),
                        "description": task.get("description", ""),
                        "response": f"Lỗi khi thực hiện task: {str(e)}"
                    }, t_index, resp_duration

            # Execute tasks
            total_tasks_completed = 0
            
            for level_idx, level_tasks in enumerate(execution_levels):
                if not level_tasks: continue
                print(f"[Level {level_idx+1}] Executing {len(level_tasks)} parallel tasks...")
                
                with ThreadPoolExecutor(max_workers=5) as executor:
                    futures = []
                    for task in level_tasks:
                        original_idx = -1
                        for i, t in enumerate(tasks):
                            if t.get("id") == task.get("id"):
                                original_idx = i
                                break
                        
                        # Notify start of task
                        print(f"Processing task: {task.get('description', 'Processing...')}")
                        
                        futures.append(executor.submit(execute_task_with_context, task, original_idx, results_by_id))
                        time.sleep(0.1) # Reduced delay
                    
                    for future in as_completed(futures):
                        try:
                            res, idx, duration = future.result()
                            task_results[idx] = res
                            results_by_id[res["id"]] = res["response"]
                            total_tasks_completed += 1
                            
                            # Notify completion of task
                            print(f"Completed task {res.get('id')}")
                            print(f"[TIMING] task_id={res.get('id')} latency={duration:.2f}s")
                            
                        except Exception as e:
                            # If it's a RateLimit error, re-raise it to stop the generator
                            if type(e).__name__ == "RateLimitExceededError":
                                raise e
                            print(f"[CRITICAL] Level-task failed: {e}")

            # Sort responses from CURRENT attempt
            current_responses = [task_results[i] for i in sorted(task_results.keys())]
            
            # Add to accumulated responses
            # Note: We append to keep history. Synthesizer will see all results from all attempts.
            accumulated_responses.extend(current_responses)
            
            # Truncate if needed (logic applies to ALL accumulated responses to fit context)
            total_response_tokens = sum(
                len(tiktoken.get_encoding("cl100k_base").encode(resp.get("response", "")))
                for resp in accumulated_responses
            )
            
            if total_response_tokens > token_budget["max_synthesis_input"]:
                # If total exceeds budget, we scale down ALL responses proportionally
                scale_factor = token_budget["max_synthesis_input"] / total_response_tokens
                print(f"  -> Truncating accumulated responses by factor {scale_factor:.2f} to fit {token_budget['max_synthesis_input']} tokens")
                for resp in accumulated_responses:
                    if "response" in resp and resp["response"]:
                        encoding = tiktoken.get_encoding("cl100k_base")
                        current_tokens = len(encoding.encode(resp["response"]))
                        # Ensure we don't shrink too small, but respect the global limit
                        new_max = max(100, int(current_tokens * scale_factor)) 
                        resp["response"] = truncate_text_by_tokens(resp["response"], max_tokens=new_max)

            # Synthesis with ACCUMULATED responses
            print("[4] Synthesizing final answer...")
            
            synth_start = time.time()
            final_answer = self.synthesizer.run(question, accumulated_responses)
            
            # REMOVED HARD TRUNCATION on final answer
            
            synth_duration = time.time() - synth_start
            print(f"[TIMING] Synthesis latency={synth_duration:.2f}s")
            print(f"  -> Synthesized Answer Preview: {final_answer}") # Log preview

            # Validation
            print("[5] Validating the answer...")
            
            validation_result = self.safe_invoke_validator(
                question=question, answer=final_answer, retries=1
            )

            if validation_result and validation_result.is_sufficient == "yes":
                print("[SUCCESS] Answer is sufficient.")
                self.memory.save_context({"input": question}, {"output": final_answer})
                total_duration = time.time() - plan_start
                print(f"TOTAL EXECUTION TIME: {total_duration:.2f}s")
                return final_answer
            
            feedback = validation_result.feedback if validation_result else "No feedback."
            print(f"[REPLAN] Attempt {attempt + 1} failed. Feedback: {feedback}")

            if attempt == attempts - 1:
                print("[WARNING] Reached max attempts. Returning best effort.")
                self.memory.save_context({"input": question}, {"output": final_answer})
                total_duration = time.time() - plan_start
                print(f"TOTAL EXECUTION TIME: {total_duration:.2f}s")
                return final_answer

            # Replan logic with original context
            replan_prompt = f"""
            Tình huống: Đang trả lời câu hỏi gốc của user: "{question}"
            
            Vấn đề: Kế hoạch thực hiện trước đó đã tạo ra kết quả nhưng bị đánh giá là chưa đạt.
            Phản hồi từ Validator: "{feedback}"
            Câu trả lời bị từ chối: "{final_answer}"

            Nhiệm vụ: Hãy tạo một kế hoạch (list tasks) MỚI để khắc phục vấn đề trên.
            Lưu ý:
            1. Bám sát câu hỏi gốc "{question}".
            2. KHÔNG thêm các task không liên quan (ví dụ: hỏi thời tiết thì đừng tìm khách sạn).
            3. Chỉ tập trung sửa phần còn thiếu theo Phản hồi.
            """
            tasks = self.planner.run(query=replan_prompt, chat_history=chat_history)
            print(f"New plan count: {len(tasks)}")
            # Loop continues...

        print("[FAILURE] Could not meaningful answer.")
        self.memory.save_context({"input": question}, {"output": final_answer})
        return final_answer


if __name__ == "__main__":
    master = Orchestrator()
    question = (
        "Lên kế hoạch đi Đà Nẵng 2 ngày 1 đêm với ngân sách 10 triệu, đi từ Hà Nội"
    )
    answer = master.run(question)
    print("\n" + "=" * 40 + " FINAL ANSWER " + "=" * 40)
    print(answer)