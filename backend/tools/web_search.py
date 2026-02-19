from langchain_community.tools.tavily_search import TavilySearchResults as TavilySearch
from dotenv import load_dotenv
from langchain_core.tools import tool
from typing import List, Dict
import json

load_dotenv(override=True)


@tool("web_search")
def web_search(query: str, location: str = None) -> List[Dict[str, str]]:
    """Searches for information from the web using Tavily.

    Args:
        query (str): The user's query.
        location (str, optional): The location to search for. If provided, will be combined with query.

    Returns:
        List[Dict[str, str]]: A list of search result dictionaries with title, url, and content.
    """
    print("=" * 50)
    print("Using web search tool...")
    print("=" * 50)
    try:
        # Combine query and location for better search results
        search_query = query
        if location:
            search_query = f"{query} {location}".strip()
            print(f"Searching: '{search_query}' (query: '{query}', location: '{location}')")
        
        search = TavilySearch()
        resp = search.run(search_query)
        
        # Handle both dict and list responses from Tavily
        if isinstance(resp, dict):
            results = resp.get("results", [])
        elif isinstance(resp, list):
            results = resp
        else:
            print(f"WARNING: Unexpected response type from Tavily: {type(resp)}")
            return []

        if not results:
            return []

        formatted_results = []
        for res in results[:3]:
            # Handle both dict and other formats
            if isinstance(res, dict):
                formatted_results.append(
                    {
                        "title": res.get("title", ""),
                        "url": res.get("url", ""),
                        "content": res.get("content", ""),
                    }
                )
            else:
                # Skip non-dict results
                continue

        return formatted_results
    except Exception as e:
        print(f"ERROR in web_search: {type(e).__name__}: {e}")
        return []


def main():
    print("\nKết quả JSON từ tool `web_search`:\n")
    result = web_search.invoke("Đền Trần Thái Bình")
    print(
        json.dumps(result, ensure_ascii=False, indent=2)
    )  # In đẹp JSON, hỗ trợ tiếng Việt


if __name__ == "__main__":
    main()
