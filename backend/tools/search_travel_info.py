from typing import Optional, List, Dict, Any
import unicodedata
import re
import json
import time
import threading
import hashlib
import os
from pathlib import Path
from sentence_transformers import SentenceTransformer, util
import torch
import numpy as np
from langchain_core.tools import tool
from tools.web_search import web_search as web_search_tool


class TravelSearchEngine:
    """Vietnamese travel search engine with filtering + semantic search"""
    
    def __init__(self, data_path: str = None):
        # Auto-detect data path relative to project root
        if data_path is None:
            import os
            current_dir = os.path.dirname(os.path.abspath(__file__))
            project_root = os.path.dirname(current_dir)
            data_path = os.path.join(project_root, "data", "travel_data_scraped.jsonl")
        
        self.data_path = data_path
        self.cache_path = data_path.replace(".jsonl", "_embeddings.pt")
        self.data = []
        self.model = None
        self.embeddings = None  # Pre-computed embeddings cache
        self._load_data()
        self._init_model()
        self._precompute_embeddings()  # NEW: Pre-compute all embeddings
    
    def _load_data(self):
        """Load JSONL data into memory."""
        try:
            with open(self.data_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        self.data.append(json.loads(line))
            print(f"Loaded {len(self.data)} records from {self.data_path}")
        except Exception as e:
            print(f"ERROR loading data: {e}")
            self.data = []
    
    def _init_model(self):
        """Initialize Vietnamese sentence transformer."""
        try:
            self.model = SentenceTransformer('VoVanPhuc/sup-SimCSE-VietNamese-phobert-base')
            print("Vietnamese model loaded successfully")
        except Exception as e:
            print(f"ERROR loading model: {e}")
            self.model = None
    
    def _precompute_embeddings(self):
        """Pre-compute embeddings for all documents (with caching)."""
        if not self.model or not self.data:
            return
        
        # Calculate file hash to check for changes
        try:
            with open(self.data_path, "rb") as f:
                file_hash = hashlib.md5(f.read()).hexdigest()
        except Exception as e:
            print(f"Warning: Could not calculate file hash: {e}")
            file_hash = None

        # Try to load from cache
        if file_hash and os.path.exists(self.cache_path):
            try:
                print(f"Loading embeddings from cache: {self.cache_path}")
                cache_data = torch.load(self.cache_path)
                if cache_data.get("file_hash") == file_hash:
                    self.embeddings = cache_data["embeddings"]
                    print(f"✓ Successfully loaded {len(self.embeddings)} embeddings from cache.")
                    return
                else:
                    print("Cache is outdated (file changed), re-computing...")
            except Exception as e:
                print(f"Warning: Could not load cache: {e}")

        print(f"Pre-computing embeddings for {len(self.data)} documents...")
        start = time.time()
        
        try:
            # Extract all contents
            contents = [item.get('content', '') for item in self.data]
            
            # Batch encode (much faster than one-by-one)
            self.embeddings = self.model.encode(
                contents,
                convert_to_tensor=True,
                show_progress_bar=True,
                batch_size=32
            )
            
            # Save to cache
            if file_hash:
                try:
                    torch.save({
                        "file_hash": file_hash,
                        "embeddings": self.embeddings
                    }, self.cache_path)
                    print(f"✓ Saved embeddings to cache: {self.cache_path}")
                except Exception as e:
                    print(f"Warning: Could not save cache: {e}")
            
            elapsed = time.time() - start
            print(f"✓ Pre-computed {len(self.embeddings)} embeddings in {elapsed:.2f}s")
        except Exception as e:
            print(f"ERROR pre-computing embeddings: {e}")
            self.embeddings = None
    
    # Airport code and city name mappings
    AIRPORT_CODES = {
        # Vietnamese city to airport code
        'ha noi': 'HAN',
        'hanoi': 'HAN',
        'ho chi minh': 'SGN',
        'sai gon': 'SGN',
        'saigon': 'SGN',
        'tp hcm': 'SGN',
        'thanh pho ho chi minh': 'SGN',
        'da nang': 'DAD',
        'nha trang': 'CXR',
        'cam ranh': 'CXR',
        'hue': 'HUI',
        'phu quoc': 'PQC',
        'da lat': 'DLI',
        'quy nhon': 'UIH',
        'can tho': 'VCA',
        'hai phong': 'HPH',
        'vinh': 'VII',
        'buon ma thuot': 'BMV',
        'pleiku': 'PXU',
        'tuy hoa': 'TBB',
        'rach gia': 'VKG',
        'ca mau': 'CAH',
        'con dao': 'VCS',
        'vung tau': 'VTU',  # Common coach destination
        'ba ria vung tau': 'VTU',
    }
    
    @staticmethod
    def _normalize_text(text: str) -> str:
        """Normalize Vietnamese text for matching."""
        if not text:
            return ""
        # Convert to lowercase, handle đ/Đ
        text = text.replace("Đ", "d").replace("đ", "d").lower()
        # Remove accents
        text = unicodedata.normalize("NFD", text)
        text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
        # Clean and normalize whitespace
        text = re.sub(r"[^a-z0-9 ]+", " ", text)
        return " ".join(text.split())
    
    @classmethod
    def _get_airport_code(cls, location: str) -> Optional[str]:
        """Get airport code for a location."""
        if not location:
            return None
        normalized = cls._normalize_text(location)
        return cls.AIRPORT_CODES.get(normalized)
    
    def _match_location(self, item: Dict, query_locations: List[str]) -> bool:
        """Check if item location matches any query location."""
        if not query_locations:
            return True
        
        # Check main location field
        item_location = item.get('location', '')
        item_norm = self._normalize_text(item_location)
        
        # Also check raw data for additional location fields
        raw = item.get('raw', {})
        additional_locs = []
        if isinstance(raw, dict):
            additional_locs = [
                raw.get('location', ''),
                raw.get('place', ''),
                raw.get('destination', ''),
                raw.get('take_place', ''),
                raw.get('trip_to', ''),
            ]
        
        # Normalize all locations
        all_item_locs = [item_norm] + [self._normalize_text(loc) for loc in additional_locs if loc]
        
        # Check if any query location matches any item location
        for query_loc in query_locations:
            query_norm = self._normalize_text(query_loc)
            if not query_norm:
                continue
            
            # Create variations (e.g. "da lat" -> "dalat")
            query_variations = [query_norm, query_norm.replace(" ", "")]
            
            for item_loc in all_item_locs:
                if not item_loc:
                    continue
                
                # Check all variations
                for q_var in query_variations:
                     if q_var in item_loc or q_var in item_loc.replace(" ", ""):
                         return True
                         
        return False
    
    def _match_tags(self, item_raw: Dict, query_tags: List[str]) -> bool:
        """Check if item tags match query tags."""
        if not query_tags:
            return True
        
        item_tag = item_raw.get('tag', '')
        if not item_tag:
            return False
        
        item_tag_norm = self._normalize_text(item_tag)
        for tag in query_tags:
            tag_norm = self._normalize_text(tag)
            if tag_norm in item_tag_norm or item_tag_norm in tag_norm:
                return True
        return False
    
    def _match_price(self, item_raw: Dict, price_range: List[float]) -> bool:
        """Check if item price is within range."""
        if not price_range or len(price_range) != 2:
            return True
        
        price_str = item_raw.get('price', '')
        if not price_str:
            return True  # Include items without price
        
        # Extract numeric price (handle formats like "1.000.000 VND" or "1,000,000")
        price_clean = re.sub(r'[^\d]', '', str(price_str))
        if not price_clean:
            return True
        
        try:
            price = float(price_clean)
            return price_range[0] <= price <= price_range[1]
        except:
            return True
    
    def _match_stars(self, item_raw: Dict, star_range: List[int]) -> bool:
        """Check if hotel stars are within range."""
        if not star_range or len(star_range) != 2:
            return True
        
        star_str = item_raw.get('star_number', '')
        if not star_str:
            return True
        
        # Extract numeric stars
        star_match = re.search(r'(\d+)', str(star_str))
        if not star_match:
            return True
        
        try:
            stars = int(star_match.group(1))
            return star_range[0] <= stars <= star_range[1]
        except:
            return True
    
    def _match_date(self, item_raw: Dict, query_date: str) -> bool:
        """Check if flight/coach date matches query date (handles different date formats)."""
        if not query_date:
            return True
        
        item_date = item_raw.get('start_day', '')
        if not item_date:
            return True  # No date in item, don't filter out
        
        # Normalize date formats: "21/05/2024" -> "21-05-2024", "2024-05-21" -> "21-05-2024"
        def normalize_date(date_str: str) -> str:
            if not date_str:
                return ""
            # Remove whitespace
            date_str = date_str.strip()
            # Replace slashes with dashes
            date_str = date_str.replace('/', '-')
            # Handle YYYY-MM-DD format -> DD-MM-YYYY
            parts = date_str.split('-')
            if len(parts) == 3:
                # If first part is 4 digits (year), rearrange to DD-MM-YYYY
                if len(parts[0]) == 4:
                    return f"{parts[2]}-{parts[1]}-{parts[0]}"
                # Otherwise assume DD-MM-YYYY or DD-MM-YY
                return date_str
            return date_str
        
        query_norm = normalize_date(query_date)
        item_norm = normalize_date(item_date)
        
        # Compare normalized dates
        return query_norm == item_norm
    
    def _match_route(self, item_raw: Dict, from_loc: str, to_loc: str) -> bool:
        """Check if coach/flight route matches (handles airport codes and partial matches)."""
        if not from_loc and not to_loc:
            return True
        
        # Get route fields from data
        item_from = item_raw.get('take_place', '')
        item_to = item_raw.get('destination', '') or item_raw.get('trip_to', '')
        
        # Normalize
        item_from_norm = self._normalize_text(item_from)
        item_to_norm = self._normalize_text(item_to)
        
        from_match = True
        to_match = True
        
        if from_loc:
            from_norm = self._normalize_text(from_loc)
            if from_norm:
                # Try direct substring match (for coaches with full addresses)
                # This handles cases like "VP Tân Bình 306A..." containing "tan binh"
                direct_match = from_norm in item_from_norm
                
                # Try airport code match (for flights)
                airport_code = self._get_airport_code(from_loc)
                code_match = False
                if airport_code:
                    # Check if airport code appears (case-insensitive)
                    code_match = airport_code.lower() in item_from.lower()
                
                # Also try matching individual words (for multi-word locations)
                # e.g., "TP HCM" should match addresses containing "Ho Chi Minh"
                word_match = False
                from_words = from_norm.split()
                if len(from_words) > 1:
                    # If at least 2 words from location appear in address, consider it a match
                    matches = sum(1 for word in from_words if len(word) > 2 and word in item_from_norm)
                    word_match = matches >= 2
                
                from_match = direct_match or code_match or word_match
            else:
                from_match = True
        
        if to_loc:
            to_norm = self._normalize_text(to_loc)
            if to_norm:
                # Try direct substring match
                direct_match = to_norm in item_to_norm
                
                # Try airport code match
                airport_code = self._get_airport_code(to_loc)
                code_match = False
                if airport_code:
                    code_match = airport_code.lower() in item_to.lower()
                
                # Try word matching
                word_match = False
                to_words = to_norm.split()
                if len(to_words) > 1:
                    matches = sum(1 for word in to_words if len(word) > 2 and word in item_to_norm)
                    word_match = matches >= 2
                
                to_match = direct_match or code_match or word_match
            else:
                to_match = True
        
        return from_match and to_match
    
    def _filter_by_criteria(self, data_type: str, location: Optional[str], 
                           meta_data: Dict[str, Any]) -> List[int]:
        """
        Filter data by type, location, and metadata.
        Returns indices of matching documents.
        """
        matching_indices = []
        
        # Parse location into list
        locations = []
        if location:
            if isinstance(location, list):
                locations = location
            else:
                locations = [location]
        
        # Normalize data_type for matching
        # Handle 'food' type by treating it as 'restaurant'
        search_types = [data_type]
        if data_type == 'food':
            search_types = ['food', 'restaurant']
        elif data_type == 'restaurant':
            search_types = ['restaurant', 'food']
        
        for idx, item in enumerate(self.data):
            # Filter by type (with food/restaurant equivalence)
            item_type = item.get('type', '')
            if item_type not in search_types:
                continue
            
            # Get raw data for metadata filtering
            raw = item.get('raw', {})
            if not isinstance(raw, dict):
                raw = {}
            
            # For flights/coaches: skip location filter if route (from/to) is provided
            # This fixes the issue where flights have incorrect location field
            skip_location_filter = False
            if data_type in ['coach', 'flight']:
                from_loc = meta_data.get('from', '')
                to_loc = meta_data.get('to', '')
                if from_loc or to_loc:
                    skip_location_filter = True
            
            # Filter by location (skip for flights/coaches when route is provided)
            if locations and not skip_location_filter:
                if not self._match_location(item, locations):
                    continue
            
            # Type-specific metadata filtering
            if data_type == 'attraction':
                tags = meta_data.get('tags', [])
                if tags and not self._match_tags(raw, tags):
                    continue
            
            elif data_type in ['restaurant', 'food']:
                # Filter by price
                price_range = meta_data.get('price_range', [0, 1000000000])
                if not self._match_price(raw, price_range):
                    continue
                
                # Filter by name if provided
                name = meta_data.get('name', '')
                if name:
                    item_name = self._normalize_text(raw.get('name', ''))
                    name_norm = self._normalize_text(name)
                    if name_norm and item_name and name_norm not in item_name:
                        continue
            
            elif data_type == 'hotel':
                # Filter by price
                price_range = meta_data.get('price_range', [0, 1000000000])
                if not self._match_price(raw, price_range):
                    continue
                
                # Filter by star rating
                star_range = meta_data.get('star_rating', [0, 5])
                if not self._match_stars(raw, star_range):
                    continue
            
            elif data_type in ['coach', 'flight']:
                # Filter by route
                from_loc = meta_data.get('from', '')
                to_loc = meta_data.get('to', '')
                if not self._match_route(raw, from_loc, to_loc):
                    continue
                
                # Filter by date if provided
                query_date = meta_data.get('date', '')
                if query_date and not self._match_date(raw, query_date):
                    continue
                
                # Filter by price
                price_range = meta_data.get('price_range', [0, 1000000000])
                if not self._match_price(raw, price_range):
                    continue
            
            matching_indices.append(idx)
        
        return matching_indices
    
    def _semantic_search(self, query: str, candidate_indices: List[int], k: int = 20) -> List[Dict]:
        """Perform semantic search on filtered candidates using PRE-COMPUTED embeddings."""
        if not candidate_indices:
            return []
        
        if not self.model or self.embeddings is None:
            print("Model/embeddings not available, returning first k candidates")
            return [self.data[idx] for idx in candidate_indices[:k]]
        
        try:
            # Encode query ONCE
            query_embedding = self.model.encode(query, convert_to_tensor=True)
            
            # Get PRE-COMPUTED embeddings for candidates (instant!)
            candidate_embeddings = self.embeddings[candidate_indices]
            
            # Calculate cosine similarities (fast!)
            similarities = util.cos_sim(query_embedding, candidate_embeddings)[0]
            
            # Sort by similarity
            top_indices = torch.argsort(similarities, descending=True)[:k]
            
            # Return top k results
            results = []
            for local_idx in top_indices:
                original_idx = candidate_indices[local_idx.item()]
                item = self.data[original_idx].copy()
                item['similarity_score'] = similarities[local_idx].item()
                results.append(item)
            
            return results
        
        except Exception as e:
            print(f"ERROR in semantic search: {e}")
            import traceback
            traceback.print_exc()
            return [self.data[idx] for idx in candidate_indices[:k]]
    
    def search(self, query: str, data_type: str, location: Optional[str] = None,
               meta_data: Optional[Dict] = None, k: int = 20) -> List[Dict]:
        """
        Main search function: filter by criteria then semantic search.
        
        Args:
            query: Search query in Vietnamese
            data_type: Type of data (attraction, restaurant, food, hotel, coach, flight)
            location: Location filter
            meta_data: Additional metadata filters
            k: Number of results to return
        
        Returns:
            List of matching items
        """
        if meta_data is None:
            meta_data = {}
        
        print(f"Searching: type={data_type}, location={location}, meta={meta_data}")
        
        # Step 1: Filter by type, location, and metadata
        start_filter = time.time()
        filtered_indices = self._filter_by_criteria(data_type, location, meta_data)
        filter_time = time.time() - start_filter
        
        print(f"Filtered to {len(filtered_indices)} candidates ({filter_time:.3f}s)")
        
        if len(filtered_indices) < 3 and location:
            print("Strict filtering yielded few results. Trying web search fallback...")
            try:
                # Call web search
                web_results = web_search_tool.invoke({"query": query, "location": location})
                
                if web_results and isinstance(web_results, list):
                    print(f"Fallback: Found {len(web_results)} web results.")
                    # Format web results to match internal structure
                    formatted_web_results = []
                    for item in web_results:
                        formatted_web_results.append({
                            "type": "web_result",
                            "raw": item, # contains title, url, content
                            "similarity_score": 1.0
                        })
                    
                    # If we found web results, return them immediately
                    # (Mixing with local results is complex due to Step 2 semantic search expecting indices)
                    return formatted_web_results
            except Exception as e:
                print(f"Web search fallback failed: {e}")
                # If web search fails, continue to normal flow (which might return empty or few results)
                pass

        if not filtered_indices:
            print("No results found.")
            return []
        
        # Step 2: Semantic search on filtered results (FAST with pre-computed embeddings!)
        start_search = time.time()
        results = self._semantic_search(query, filtered_indices, k)
        search_time = time.time() - start_search
        
        print(f"Returning top {len(results)} results ({search_time:.3f}s)")
        
        return results


# Global search engine instance
_search_engine = None
_engine_lock = threading.Lock()

def _get_search_engine():
    """Get or create global search engine instance."""
    global _search_engine
    with _engine_lock:
        if _search_engine is None:
            _search_engine = TravelSearchEngine()
    return _search_engine


def _format_result(item: Dict, index: int) -> str:
    """Format a single result for display."""
    raw = item.get('raw', {})
    data_type = item.get('type', '')
    
    if data_type == 'attraction':
        name = raw.get('name', 'N/A')
        description = raw.get('description', '')
        tag = raw.get('tag', '')
        result = f"{index}. {name}"
        if tag:
            result += f" (Tag: {tag})"
        if description:
            result += f"\n   {description}"
        return result
    
    elif data_type in ['restaurant', 'food']:
        name = raw.get('name', 'N/A')
        address = raw.get('address', '')
        time_info = raw.get('time', '')
        price = raw.get('price', '')
        result = f"{index}. {name}"
        if address:
            result += f"\n   Địa chỉ: {address}"
        if time_info:
            result += f"\n   Giờ mở cửa: {time_info}"
        if price:
            result += f"\n   Giá: {price}"
        return result
    
    elif data_type == 'hotel':
        hotel_names = raw.get('hotel_names', 'N/A')
        hotel_location = raw.get('location', '')
        price = raw.get('price', '')
        score = raw.get('score_hotels', '')
        stars = raw.get('star_number', '')
        description = raw.get('description', '')
        result = f"{index}. {hotel_names}"
        if hotel_location:
            result += f"\n   Địa điểm: {hotel_location}"
        if stars:
            result += f"\n   {stars} sao"
        if score:
            result += f"\n   Đánh giá: {score}"
        if price:
            result += f"\n   Giá: {price}"
        if description:
            result += f"\n   {description}"
        return result
    
    elif data_type == 'coach':
        brand = raw.get('brand', 'N/A')
        take_place = raw.get('take_place', '')
        destination = raw.get('destination', '')
        price = raw.get('price', '')
        start_day = raw.get('start_day', '')
        start_time = raw.get('start_time', '')
        result = f"{index}. {brand}"
        if take_place and destination:
            result += f"\n   Tuyến: {take_place} → {destination}"
        if start_day and start_time:
            result += f"\n   Khởi hành: {start_day} {start_time}"
        if price:
            result += f"\n   Giá: {price}"
        return result
    
    elif data_type == 'flight':
        brand = raw.get('brand', 'N/A')
        take_place = raw.get('take_place', '')
        trip_to = raw.get('trip_to', '') or raw.get('destination', '')
        price = raw.get('price', '')
        start_day = raw.get('start_day', '')
        start_time = raw.get('start_time', '')
        result = f"{index}. {brand}"
        if take_place and trip_to:
            result += f"\n   Tuyến: {take_place} → {trip_to}"
        if start_day and start_time:
            result += f"\n   Khởi hành: {start_day} {start_time}"
        if price:
            result += f"\n   Giá: {price}"
        return result
    
    elif data_type == 'web_result':
        title = raw.get('title', 'N/A')
        url = raw.get('url', '#')
        content = raw.get('content', '')
        result = f"{index}. [WEB] {title}"
        if url:
             result += f"\n   URL: {url}"
        if content:
             result += f"\n   Summary: {content[:200]}..."
        return result

    else:
        return f"{index}. {str(raw)}"


@tool("search_travel_info")
def search_travel_info(query: str, location: Optional[str] = None, 
                       type: Optional[str] = None, meta_data: Optional[dict] = None) -> str:
    """
    Tìm kiếm thông tin du lịch với filtering + semantic search.
    
    Sử dụng khi người dùng hỏi về địa điểm du lịch, địa danh nổi tiếng, 
    nơi nên đi chơi, cảnh đẹp, nghỉ dưỡng, ẩm thực, món ăn địa phương 
    hoặc bất kỳ thông tin du lịch nào.
    
    Args:
        query (str): Câu hỏi của người dùng
        location (Optional[str]): Địa điểm (có thể là string hoặc list)
        type (Optional[str]): Loại truy vấn (attraction, restaurant, food, hotel, coach, flight)
        meta_data (Optional[dict]): Metadata bổ sung (tags, price_range, etc.)
    
    Returns:
        str: Các đề xuất kết quả dựa trên truy vấn
    """
    print("=" * 50)
    print("Using search_travel_info tool...")
    print(f"Query: {query}, Location: {location}, Type: {type}, Meta Data: {meta_data}")
    print("=" * 50)
    
    # Handle parameters
    if isinstance(query, dict):
        # Legacy format support
        description = query.get("description", "")
        data_type = query.get("type", "other")
        location = query.get("location")
        meta_data = query.get("meta_data", {})
    else:
        description = query
        data_type = type or "other"
        meta_data = meta_data or {}
    
    # Validate type
    valid_types = ['attraction', 'restaurant', 'food', 'hotel', 'coach', 'flight']
    if data_type not in valid_types:
        return f"ERROR: Invalid type '{data_type}'. Must be one of: {', '.join(valid_types)}"
    
    try:
        # Get search engine
        engine = _get_search_engine()
        
        # Perform search
        results = engine.search(
            query=description,
            data_type=data_type,
            location=location,
            meta_data=meta_data,
            k=5 # Reduced from 20 to 5 to save tokens
        )
        
        if not results:
            # Return empty result message - web_search fallback is now handled by responder
            print("No results found in scraped data")
            return f"Không tìm thấy thông tin phù hợp với yêu cầu '{description}'" + \
                   (f" tại địa điểm '{location}'" if location else "")
        
        # Format results
        formatted_results = []
        for i, result in enumerate(results, 1):
            formatted_results.append(_format_result(result, i))
        
        content = "\n\n".join(formatted_results)
        print(f"SUCCESS: Returning {len(results)} results ({len(content)} chars)")
        return content
    
    except Exception as e:
        error_msg = f"Đã xảy ra lỗi khi tìm kiếm thông tin: {str(e)}"
        print(f"ERROR in search_travel_info: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return f"ERROR: {error_msg}"