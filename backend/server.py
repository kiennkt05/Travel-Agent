from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import sys
import os
import time
from datetime import datetime

# Thêm project root và thư mục backend để import các module cục bộ
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.abspath(os.path.dirname(__file__))
sys.path.insert(0, ROOT_DIR)
sys.path.insert(0, BACKEND_DIR)
sys.path.insert(0, os.path.join(BACKEND_DIR, "tools"))
sys.path.insert(0, os.path.join(BACKEND_DIR, "utils"))

from backend.agents.orchestrator import Orchestrator
from backend.conversation import create_conversation, delete_conversation, get_all_conversations
from backend.message import add_message, get_messages, delete_messages
from backend.utils.api_tracker import get_usage

app = FastAPI()

# Preload vectorstore at startup to avoid first-call latency
@app.on_event("startup")
async def startup_event():
    print("[SERVER] Preloading vectorstore...")
    
    # try:
    #     from backend.travel_vectorstore.storage import preload_vectorstore
    #     preload_vectorstore()
    #     print("[SERVER] Vectorstore preloaded successfully.")
    # except Exception as e:
    #     print(f"Warning: Could not preload vectorstore: {e}")
    #     print("[SERVER] Vectorstore will load on first use (may cause latency).")
    
    # Preload TravelSearchEngine to avoid loading documents on first use
    print("[SERVER] Preloading TravelSearchEngine...")
    start_init = time.time()
    try:
        from tools.search_travel_info import TravelSearchEngine, _get_search_engine
        import tools.search_travel_info as search_module
        
        # Use the singleton accessor to initialize
        engine = _get_search_engine()
        
        init_time = time.time() - start_init
        print(f"✓ Engine initialized in {init_time:.2f}s")
        print(f"  Loaded {len(engine.data)} documents")
        print(f"  Model: {engine.model is not None}")
        print(f"  Embeddings pre-computed: {engine.embeddings is not None}")
    except Exception as e:
        print(f"✗ Failed to initialize engine: {e}")
        import traceback
        traceback.print_exc()
        print("[SERVER] Search engine will load on first use (may cause latency).")
    
    # Preload agents for existing conversations (optional - can be disabled if too many conversations)
    print("[SERVER] Preloading agents for existing conversations...")
    try:
        conversations = get_all_conversations()
        print(f"  Found {len(conversations)} existing conversations")
        # Limit to recent conversations to avoid loading too many agents
        def get_sort_key(conv):
            updated = conv.get("updatedAt")
            created = conv.get("createdAt")
            return updated if updated else (created if created else datetime(1970, 1, 1))
        recent_conversations = sorted(conversations, key=get_sort_key, reverse=True)[:10]
        for conv in recent_conversations:
            conv_id = str(conv["_id"])
            if conv_id not in active_agent:
                try:
                    create_agent(conv_id)
                    print(f"  ✓ Preloaded agent for conversation {conv_id}")
                except Exception as e:
                    print(f"  ✗ Failed to preload agent for {conv_id}: {e}")
        print(f"✓ Preloaded {len(active_agent)} agents")
    except Exception as e:
        print(f"✗ Failed to preload agents: {e}")
        import traceback
        traceback.print_exc()
        print("[SERVER] Agents will be created on-demand.")

# CORS cho frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -- Agent Managment --
active_agent = {}
def create_agent(conversation_id: str):
    agent = Orchestrator(None, None, temperature=0, conversation_id=conversation_id)
    chat_history = get_messages(conversation_id)
    for p in chat_history:
        agent.memory.save_context({"input": p["input"]}, {"output": p["output"]})
    active_agent[conversation_id] = agent
    print(f"Your {conversation_id} agent has been created successfully.")
    return agent

def delete_agent(conversation_id: str):
    if conversation_id in active_agent:
        del active_agent[conversation_id]

# --------- Request Models ---------
class ChatRequest(BaseModel):
    conversation_id: str
    message: str

class DeleteConversationRequest(BaseModel):
    conversation_id: str

# --------- Endpoints ---------

@app.get("/new_conversation")
def new_conversation():
    conversation_id = create_conversation()
    # Create agent immediately when conversation is created
    create_agent(conversation_id)
    return {"conversation_id": conversation_id}


@app.post("/chat")
async def chat(req: ChatRequest):
    import json
    try:
        # Agent check/creation
        if req.conversation_id not in active_agent:
            print(f"[WARNING] Agent for {req.conversation_id} not found, creating now...")
            create_agent(req.conversation_id)
        agent = active_agent[req.conversation_id]
        
        # Start timer
        start_time = time.time()
        
        # Run agent (blocking/printing instead of streaming)
        final_text = agent.run(question=req.message)
        
        # Helper to calculate and send usage stats at the end
        duration = time.time() - start_time
        usage = get_usage(req.conversation_id)
        
        # Save message to DB
        add_message(req.conversation_id, req.message, final_text)
        
        # Return final JSON
        return {
            "response": final_text,
            "usage": usage,
            "response_time": f"{duration:.2f}s"
        }
        
    except Exception as e:
        import google.api_core.exceptions
        error_msg = str(e)
        
        # Handle rate limits
        if isinstance(e, google.api_core.exceptions.ResourceExhausted) or "quota" in error_msg.lower() or "rate limit" in error_msg.lower() or "RateLimitExceeded" in type(e).__name__:
            import re
            retry_delay_match = re.search(r'retry in ([\d.]+)s', error_msg, re.IGNORECASE)
            retry_delay = retry_delay_match.group(1) if retry_delay_match else "60"
            
            friendly_message = (
                "⚠️ API Google Gemini đã vượt quá quota.\n\n"
                "**Nguyên nhân:** Free tier limits hit.\n"
                f"**Giải pháp:** Đợi {retry_delay}s rồi thử lại."
            )
            return {"error": friendly_message}
        else:
            return {"error": f"Error: {error_msg[:200]}"}

@app.get("/history")
def get_history(conversation_id: str):
    messages = get_messages(conversation_id)
    return [
        {
            "input": msg["input"],
            "output": msg["output"],
            "createdAt": msg["createdAt"].isoformat()
        }
        for msg in messages
    ]


@app.get("/all_conversations")
def get_conversations():
    conversations = get_all_conversations()
    return [
        {
            "conversation_id": str(conv["_id"]),
            "name": conv.get("name", ""),
            "createdAt": conv["createdAt"].isoformat(),
            "updatedAt": conv["updatedAt"].isoformat()
        }
        for conv in conversations
    ]



@app.delete("/conversation")
def delete_conv(req: DeleteConversationRequest):
    delete_conversation(req.conversation_id)
    delete_messages(req.conversation_id)
    delete_agent(req.conversation_id)
    return {"status": "deleted"}
