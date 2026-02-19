from typing import Dict, Any, List, Tuple
from collections import defaultdict, deque
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
import threading
import sys
import time
import json
import os
from contextlib import contextmanager

# Define RateLimitError
class RateLimitExceededError(Exception):
    """Exception raised when API rate limits are exceeded."""
    def __init__(self, message, retry_after=60):
        super().__init__(message)
        self.retry_after = retry_after

# Thread-safe usage store per conversation
_usage: Dict[str, Dict[str, int]] = defaultdict(
    lambda: {"api_calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
)
_lock = threading.Lock()

# Filter to suppress callback errors from LangChain's StdOutCallbackHandler
class CallbackErrorFilter:
    """Filter to suppress specific callback errors from stderr."""
    
    def __init__(self, original_stderr):
        self.original_stderr = original_stderr
    
    def write(self, text):
        # Filter out the specific callback error messages
        if "Error in StdOutCallbackHandler.on_chain_start callback" in text:
            # Suppress this error - it's a known LangChain issue with verbose mode
            return
        if "Error in StdOutCallbackHandler.on_chain_end callback" in text:
            # Suppress this error as well
            return
        # Write everything else to original stderr
        self.original_stderr.write(text)
    
    def flush(self):
        self.original_stderr.flush()


@contextmanager
def suppress_callback_errors():
    """Context manager to suppress LangChain callback errors."""
    original_stderr = sys.stderr
    try:
        sys.stderr = CallbackErrorFilter(original_stderr)
        yield
    finally:
        sys.stderr = original_stderr


class RateLimiter:
    """Manages API rate limits (requests and tokens) per minute and per day."""
    
    def __init__(self):
        self.limits = self._load_limits()
        self.request_history_min = deque()
        self.request_history_day = deque()
        self.token_history_min = deque()
        self.token_history_day = deque()
        self._lock = threading.Lock()
        
    def _load_limits(self):
        """Load limits from config file."""
        try:
            config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "limits.json")
            with open(config_path, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"Warning: Could not load limits.json: {e}. Using defaults.")
            return {
                "requests": {"minute": 30, "day": 1000},
                "tokens": {"minute": 8000, "day": 200000}
            }

    def _clean_history(self, history: deque, window_seconds: float):
        """Remove entries older than the window."""
        now = time.time()
        cutoff = now - window_seconds
        while history and history[0][0] < cutoff:
            history.popleft()

    def check_and_increment_request(self):
        """Check if a new request is allowed, and if so, record it."""
        with self._lock:
            now = time.time()
            
            # Clean histories
            self._clean_history(self.request_history_min, 60)
            self._clean_history(self.request_history_day, 86400)
            
            # Check limits
            if len(self.request_history_min) >= self.limits["requests"]["minute"]:
                raise RateLimitExceededError(f"Rate limit exceeded: Max {self.limits['requests']['minute']} requests/minute", retry_after=60)
            
            if len(self.request_history_day) >= self.limits["requests"]["day"]:
                raise RateLimitExceededError(f"Rate limit exceeded: Max {self.limits['requests']['day']} requests/day", retry_after=3600)
            
            # Additional check for token budget (if we are already over budget, stop requests)
            # Note: We can't know exact tokens of THIS request yet, but we check if we're already blocked
            self._clean_history(self.token_history_min, 60)
            self._clean_history(self.token_history_day, 86400)
            
            current_tokens_min = sum(t for _, t in self.token_history_min)
            if current_tokens_min >= self.limits["tokens"]["minute"]:
                 raise RateLimitExceededError(f"Token limit exceeded: Max {self.limits['tokens']['minute']} tokens/minute", retry_after=60)

            current_tokens_day = sum(t for _, t in self.token_history_day)
            if current_tokens_day >= self.limits["tokens"]["day"]:
                 raise RateLimitExceededError(f"Token limit exceeded: Max {self.limits['tokens']['day']} tokens/day", retry_after=3600)

            # If all checks pass, record the request
            self.request_history_min.append((now, 1))
            self.request_history_day.append((now, 1))

    def record_tokens(self, count: int):
        """Record token usage after it happens."""
        with self._lock:
            now = time.time()
            self.token_history_min.append((now, count))
            self.token_history_day.append((now, count))

# Global rate limiter instance
_global_rate_limiter = RateLimiter()

def increment_api_call(conversation_id: str):
    # Check global limits first
    _global_rate_limiter.check_and_increment_request()
    
    with _lock:
        _usage[conversation_id]["api_calls"] += 1


class GeminiUsageCallback(BaseCallbackHandler):
    """Callback to track Gemini API usage per conversation."""

    def __init__(self, conversation_id: str):
        super().__init__()
        self.conversation_id = conversation_id

    def on_chain_start(self, serialized: Dict[str, Any], inputs: Dict[str, Any], **kwargs):
        pass

    def on_chain_end(self, outputs: Dict[str, Any], **kwargs):
        pass

    def on_llm_start(self, serialized, prompts, **kwargs):
        # We allow RateLimitExceededError to propagate up (it will be caught by server.py)
        # Other exceptions are swallowed to avoid breaking the flow on minor tracking errors
        try:
            increment_api_call(self.conversation_id)
        except RateLimitExceededError:
            raise  # Re-raise to stop execution
        except Exception:
             pass

    def on_llm_end(self, response: LLMResult, **kwargs):
        try:
            with _lock:
                if response and hasattr(response, "llm_output") and response.llm_output:
                    usage = response.llm_output.get("token_usage", {}) or {}
                    prompt_tokens = usage.get("prompt_tokens", 0)
                    completion_tokens = usage.get("completion_tokens", 0)
                    total_tokens = prompt_tokens + completion_tokens
                    
                    _usage[self.conversation_id]["prompt_tokens"] += prompt_tokens
                    _usage[self.conversation_id]["completion_tokens"] += completion_tokens
                    
                    # Record to global rate limiter
                    if total_tokens > 0:
                        _global_rate_limiter.record_tokens(total_tokens)
                        
                        # Also record to legacy budget manager if needed
                        record_token_usage(total_tokens)
        except (AttributeError, TypeError, KeyError):
            # Don't let callback errors break execution
            pass


def create_callback(conversation_id: str) -> GeminiUsageCallback:
    return GeminiUsageCallback(conversation_id or "default")


def get_usage(conversation_id: str) -> Dict[str, int]:
    with _lock:
        return _usage[conversation_id].copy()


# Token budget manager for rate limiting (Legacy compatibility, mostly replaced by RateLimiter above)
# Kept because orchestrator.py might use it for planning
class TokenBudgetManager:
    """Manages token budget with sliding window (8k tokens per minute)."""
    
    def __init__(self, tokens_per_minute: int = 8000, window_seconds: int = 60):
        self.tokens_per_minute = tokens_per_minute
        self.window_seconds = window_seconds
        # Deque of (timestamp, tokens) tuples
        self.usage_history: deque = deque()
        self._lock = threading.Lock()
    
    def record_usage(self, tokens: int):
        """Record token usage at current time."""
        with self._lock:
            now = time.time()
            self.usage_history.append((now, tokens))
            # Clean up old entries outside the window
            cutoff = now - self.window_seconds
            while self.usage_history and self.usage_history[0][0] < cutoff:
                self.usage_history.popleft()
    
    def get_used_tokens(self) -> int:
        """Get total tokens used in the current window."""
        with self._lock:
            now = time.time()
            cutoff = now - self.window_seconds
            # Clean up old entries
            while self.usage_history and self.usage_history[0][0] < cutoff:
                self.usage_history.popleft()
            # Sum tokens in window
            return sum(tokens for _, tokens in self.usage_history)
    
    def get_available_budget(self) -> int:
        """Get remaining token budget in current window."""
        used = self.get_used_tokens()
        return max(0, self.tokens_per_minute - used)
    
    def can_use_tokens(self, tokens: int) -> bool:
        """Check if we can use the specified number of tokens."""
        return self.get_available_budget() >= tokens
    
    def estimate_and_reserve(self, estimated_tokens: int) -> int:
        """
        Estimate tokens needed and return the actual budget available.
        Returns the minimum of estimated_tokens and available budget.
        """
        available = self.get_available_budget()
        # Reserve 80% of available to leave buffer for other operations
        safe_budget = int(available * 0.8)
        return min(estimated_tokens, safe_budget)


# Global token budget manager (shared across all conversations)
_global_budget_manager = TokenBudgetManager(tokens_per_minute=8000, window_seconds=60)


def get_token_budget_manager() -> TokenBudgetManager:
    """Get the global token budget manager."""
    return _global_budget_manager


def record_token_usage(tokens: int):
    """Record token usage to the global budget manager."""
    _global_budget_manager.record_usage(tokens)


