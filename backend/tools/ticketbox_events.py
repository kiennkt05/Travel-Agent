from dotenv import load_dotenv

load_dotenv(override=True)
import unicodedata
import requests
import time
from typing import List, Dict, Any, Optional

from langchain_core.tools import tool


API_BASE_URL = "https://api-v2.ticketbox.vn"

# Tạm thời ánh xạ các thành phố phổ biến sang cityId Ticketbox (theo mã tỉnh Việt Nam)
CITY_ID_ALIASES = {
    "ho chi minh": 79,
    "tp ho chi minh": 79,
    "tp hcm": 79,
    "hcm": 79,
    "sai gon": 79,
    "ha noi": 1,
    "hanoi": 1,
    "ha noi capital": 1,
}


def _normalize_city_name(city: str) -> str:
    if not city:
        return ""
    normalized = unicodedata.normalize("NFD", city)
    ascii_only = "".join(ch for ch in normalized if ord(ch) < 128)
    return ascii_only.lower().strip()


def _resolve_city_id(city_name: Optional[str], fallback_id: Optional[int] = None) -> Optional[int]:
    if fallback_id is not None:
        return fallback_id
    if not city_name:
        return None
    normalized = _normalize_city_name(city_name)
    return CITY_ID_ALIASES.get(normalized)


def _search_events_api(
    query: str = "",
    city_id: Optional[int] = None,
    city_name: Optional[str] = None,
    categories: Optional[list[str]] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    limit: int = 10,
    max_pages: int = 11,
) -> List[Dict[str, Any]]:
    """
    Gọi trực tiếp API search chính thức của Ticketbox:
    https://api-v2.ticketbox.vn/search/v2/events
    """
    # Use a session to maintain cookies and connection pooling
    session = requests.Session()
    
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Referer": "https://ticketbox.vn/",
        "Origin": "https://ticketbox.vn",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-site",
        "Connection": "keep-alive",
        "Cache-Control": "no-cache",
    }
    session.headers.update(headers)

    resolved_city_id = _resolve_city_id(city_name, city_id)
    all_events: List[Dict[str, Any]] = []
    categories_param = ",".join(categories) if categories else ""
    city_param = str(resolved_city_id) if resolved_city_id is not None else ""

    for page in range(1, max_pages + 1):
        params = {
            "q": query,
            "from": from_date,
            "to": to_date,
            "limit": limit,
            "page": page,
            "categories": categories_param,
            "cityId": city_param,
        }

        url = f"{API_BASE_URL}/search/v2/events"
        # print api request
        print(f"[DEBUG] API Request: {url}")
        print(f"[DEBUG] Params: {params}")
        
        try:
            # Add small delay to avoid rate limiting (only after first page)
            if page > 1:
                time.sleep(0.5)
            
            resp = session.get(url, params=params, timeout=15, allow_redirects=True)
            
            # Check for 403 before raising
            if resp.status_code == 403:
                print(f"[WARNING] 403 Forbidden - API may be blocking requests")
                print(f"[WARNING] Response preview: {resp.text[:200] if resp.text else 'N/A'}")
                # Try to get a fresh session for retry (only on first page)
                if page == 1:
                    # Only retry once on first page
                    session.close()
                    session = requests.Session()
                    session.headers.update(headers)
                    time.sleep(1)
                    resp = session.get(url, params=params, timeout=15, allow_redirects=True)
                    if resp.status_code == 403:
                        print(f"[ERROR] 403 persists after retry - returning empty results")
                        session.close()
                        return []
                else:
                    # For subsequent pages, just return what we have so far
                    session.close()
                    return all_events
            
            resp.raise_for_status()
            payload = resp.json()
        except requests.exceptions.HTTPError as e:
            if hasattr(e, 'response') and e.response is not None:
                status_code = e.response.status_code
                if status_code == 403:
                    print(f"[ERROR] 403 Forbidden - API is blocking requests")
                    print(f"[ERROR] Response: {e.response.text[:200] if hasattr(e.response, 'text') else 'N/A'}")
                    session.close()
                    # Return what we have so far instead of empty list
                    return all_events if all_events else []
                elif status_code == 429:
                    print(f"[ERROR] 429 Too Many Requests - Rate limited")
                    session.close()
                    return all_events if all_events else []
            session.close()
            raise
        except requests.exceptions.RequestException as e:
            print(f"[ERROR] Request failed: {type(e).__name__}: {e}")
            session.close()
            return all_events if all_events else []

        data = payload.get("data") or {}
        results = data.get("results") or data.get("events") or []
        if not results:
            break

        for ev in results:
            # Since we're already filtering by cityId in the API request params,
            # all returned events should be for the requested city.
            # Only do additional filtering if cityId is present in the event AND doesn't match
            event_city = ev.get("cityId")
            if resolved_city_id is not None and event_city is not None:
                try:
                    if int(event_city) != int(resolved_city_id):
                        # Event is for a different city, skip it
                        continue
                except (TypeError, ValueError):
                    # If cityId can't be compared, trust the API filtering and include the event
                    pass

            all_events.append(
                {
                    "id": ev.get("id") or ev.get("eventId"),
                    "name": ev.get("name") or ev.get("title"),
                    "image_url": ev.get("imageUrl"),
                    "day": ev.get("day") or ev.get("startTime"),
                    "price_from": ev.get("minPrice") or ev.get("price"),
                    "city_id": ev.get("cityId"),
                    "categories": ev.get("categories") or ev.get("category"),
                    "deeplink": ev.get("deeplink"),
                    "raw": ev,
                }
            )

        # Nếu trả về ít hơn limit thì có thể đã hết trang
        if len(results) < limit:
            break
    
    # Close session when done
    session.close()
    return all_events


@tool("search_events")
def search_events(city: str = "", query: str = "", meta_data: dict = {}, top_k: int = 10) -> List[Dict[str, Any]]:
    """
    Tìm sự kiện đang được bán vé trên Ticketbox (mức độ realtime, read-only)
    bằng API chính thức của Ticketbox.

    Returns:
        Danh sách sự kiện dạng JSON với các trường:
        - id, name, image_url, day, price_from, city_id, categories, deeplink, raw.
    """
    try:
        # Dùng API chính thức với tham số q theo đúng cách Ticketbox làm:
        # https://api-v2.ticketbox.vn/search/v2/events?limit=20&page=1&q=...
        if city not in query:
            query += f" ở {city}"
        api_events = _search_events_api(
            query=query,
            city_name=city,
            categories=meta_data.get("tags", None),
            limit=min(20, max(1, top_k)),
            max_pages=1,
        )

        if api_events:
            return api_events[: max(1, top_k)]
    except Exception as e:
        return [
            {
                "error": True,
                "message": (
                    "Không lấy được danh sách sự kiện từ Ticketbox. "
                    f"Lỗi kỹ thuật: {str(e)[:200]}"
                ),
                "query_tried": query,
            }
        ]


@tool("search_events_api")
def search_events_api(
    query: str = "",
    city: str = "",
    city_id: int | None = None,
    categories: str = "music,sport,theatersandart,others",
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    limit: int = 20,
    max_pages: int = 3,
) -> List[Dict[str, Any]]:
    """
    Tìm kiếm sự kiện qua API chính thức của Ticketbox (ổn định hơn HTML scraping).

    Args:
        query: Từ khoá tìm kiếm (tên sự kiện / venue / city text).
        city: Tên thành phố (ví dụ: "Hà Nội", "Hồ Chí Minh"). Hệ thống sẽ cố gắng suy ra cityId tương ứng.
        city_id: ID thành phố (nếu bạn biết chính xác, truyền trực tiếp để bỏ qua bước suy luận).
        categories: Chuỗi code category, phân tách bởi dấu phẩy (VD: "music,sport").
        from_date: Ngày bắt đầu (VD: "01/01/2025").
        to_date: Ngày kết thúc (VD: "31/12/2025").
        limit: Số sự kiện mỗi trang (tối đa 20 như ví dụ).
        max_pages: Số trang tối đa muốn đi qua.

    Returns:
        Danh sách sự kiện (mỗi phần tử đã được normalize nhẹ, kèm field "raw" là JSON gốc).
    """
    cats = [c.strip() for c in categories.split(",") if c.strip()]
    return _search_events_api(
        query=query,
        city_id=city_id,
        city_name=city,
        categories=cats,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        max_pages=max_pages,
    )


def main():
    # Quick manual tests
    print("HTML-based search_events:")
    print(search_events.invoke({"city": "Hồ Chí Minh", "query": "music"}))

    print("\nAPI-based search_events_api:")
    print(
        search_events_api.invoke(
            {
                "query": "music",
                "categories": "music,sport,theatersandart,others",
                "from_date": "01/01/2025",
                "to_date": "31/12/2025",
                "limit": 10,
                "max_pages": 1,
            }
        )
    )


if __name__ == "__main__":
    main()


