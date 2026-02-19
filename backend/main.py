
import sys
import os

# Add project root to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.agents.orchestrator import Orchestrator

def main():
    travel_agent = Orchestrator(None, None, temperature=0)

    print("Chatbot du lịch khởi động! Gõ 'exit' để thoát.\n")

    while True:
        user_input = input("Bạn: ")
        if user_input.lower() in ["exit", "quit"]:
            print("Tạm biệt! Hẹn gặp lại chuyến sau.")
            break

        response = travel_agent.run(question=user_input)
        print(f"Bot: {response}\n")

        # Manual memory management:
        # print(f"Tokens: {travel_agent.total_tokens}")
        # print("-" * 50)


if __name__ == "__main__":
    main()