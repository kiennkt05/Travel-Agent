import os
import time
import unicodedata
import uuid
from typing import Dict, List, Optional

import numpy as np
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .loader import load_documents_from_jsonl
from ..utils.common import singleton

# Get root path of project (parent directory of travel_vectorstore)
ROOT_PATH = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Module-level instance tracking for singleton
_vector_storage_instance_id = None


def _load_all_corpus_documents() -> list[Document]:
    """
    Load cả corpus gốc và corpus scrape (nếu có).
    """
    docs: list[Document] = []

    data_jsonl = os.path.join(ROOT_PATH, "data", "travel_data_scraped.jsonl")
    if not os.path.exists(data_jsonl):
        raise FileNotFoundError(
            f"Không tìm thấy file dữ liệu: {data_jsonl}\n"
            f"Vui lòng đảm bảo file travel_data_scraped.jsonl tồn tại trong thư mục data/\n"
            f"Working directory hiện tại: {os.getcwd()}"
        )
    docs.extend(load_documents_from_jsonl(data_jsonl))

    return docs


@singleton
class TravelVectorStorage(object):
    def __init__(self, cache: str = None, reset: bool = False):
        global _vector_storage_instance_id
        
        # Track instance to verify singleton behavior
        if _vector_storage_instance_id is None:
            _vector_storage_instance_id = str(uuid.uuid4())[:8]
            print(f"[TravelVectorStorage] Creating new instance (ID: {_vector_storage_instance_id})")
        else:
            print(f"[TravelVectorStorage] Using existing singleton instance (ID: {_vector_storage_instance_id})")
        
        # Default cache path in travel_vectorstore directory
        if cache is None:
            cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "faiss_cache")
        self.vectorstore = None
        self._embedding = None
        self._is_loaded = False
        self.reset = reset
        
        os.makedirs(cache, exist_ok=True)
        self.cache_path = cache
        self.index_file = os.path.join(cache, "index.faiss")
        self.pkl_file = os.path.join(cache, "index.pkl")
        self.model_cache = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_cache")
        os.makedirs(self.model_cache, exist_ok=True)

    def _ensure_loaded(self):
        """Lazy load vectorstore only when needed."""
        if self._is_loaded and self.vectorstore is not None:
            return
        
        load_start = time.time()
        print(f"[TravelVectorStorage] Loading vectorstore (first call or reset)...")
        
        # Load embedding model (cached, should be fast after first load)
        if self._embedding is None:
            embed_start = time.time()
            self._embedding = HuggingFaceEmbeddings(
                model_name="VoVanPhuc/sup-SimCSE-VietNamese-phobert-base",
                cache_folder=self.model_cache,
            )
            embed_time = time.time() - embed_start
            if embed_time > 1.0:
                print(f"[TIMING] Embedding model load took {embed_time:.2f}s")
        
        # Load or build vectorstore
        if self.reset and os.path.exists(self.cache_path):
            import shutil
            shutil.rmtree(self.cache_path)
            os.makedirs(self.cache_path, exist_ok=True)

        if (
            os.path.exists(self.index_file)
            and os.path.exists(self.pkl_file)
            and not self.reset
        ):
            print("Loading FAISS vectorstore from cache...")
            faiss_start = time.time()
            self.vectorstore = FAISS.load_local(
                self.cache_path, self._embedding, allow_dangerous_deserialization=True
            )
            faiss_time = time.time() - faiss_start
            print(f"[TIMING] FAISS load from cache took {faiss_time:.2f}s")
        else:
            print("Building new FAISS vectorstore from JSONL...")
            build_start = time.time()
            text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=300, chunk_overlap=50, separators=["\n\n", "\n", "."]
            )
            docs = _load_all_corpus_documents()
            split_docs = text_splitter.split_documents(docs)
            
            # Verify metadata is preserved after splitting
            if split_docs:
                sample_metadata = split_docs[0].metadata
                print(f"[DEBUG] Sample split doc metadata keys: {list(sample_metadata.keys())[:5]}")
                print(f"[DEBUG] Sample split doc has 'type': {'type' in sample_metadata}")
                print(f"[DEBUG] Sample split doc has 'raw': {'raw' in sample_metadata}")
            
            self.vectorstore = FAISS.from_documents(split_docs, self._embedding)
            self.vectorstore.save_local(self.cache_path)
            build_time = time.time() - build_start
            print(f"[TIMING] FAISS build took {build_time:.2f}s")
        
        self._is_loaded = True
        total_load_time = time.time() - load_start
        if total_load_time > 2.0:
            print(f"[TIMING] Total vectorstore initialization took {total_load_time:.2f}s")
        else:
            print(f"[TIMING] Vectorstore loaded in {total_load_time:.2f}s")

    @staticmethod
    def _norm_text(value: Optional[str]) -> str:
        """Normalize Vietnamese text for loose matching."""
        if value is None:
            return ""
        value = str(value).replace("Đ", "d").replace("đ", "d").lower()
        value = unicodedata.normalize("NFD", value)
        value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
        return " ".join(value.split())

    def _match_location(self, loc_norm: str, metadata: Dict, raw: Dict) -> bool:
        if not loc_norm:
            return True

        candidates = [metadata.get("location")]
        if isinstance(raw, dict):
            candidates.extend(
                [
                    raw.get("location"),
                    raw.get("place"),
                    raw.get("destination"),
                    raw.get("take_place"),
                    raw.get("trip_to"),
                ]
            )

        for cand in candidates:
            cand_norm = self._norm_text(cand)
            if cand_norm and (loc_norm in cand_norm or cand_norm in loc_norm):
                return True
        return False

    def _match_tags(self, requested: set[str], metadata: Dict, raw: Dict) -> bool:
        if not requested:
            return True

        doc_tags: set[str] = set()
        meta_tags = metadata.get("tags")
        if isinstance(meta_tags, list):
            doc_tags.update(self._norm_text(tag) for tag in meta_tags if tag)

        raw_tags = None
        if isinstance(raw, dict):
            raw_tags = raw.get("tag") or raw.get("tags")

        if isinstance(raw_tags, list):
            doc_tags.update(self._norm_text(tag) for tag in raw_tags if tag)
        elif isinstance(raw_tags, str):
            doc_tags.update(
                self._norm_text(tag) for tag in raw_tags.split(",") if tag.strip()
            )

        if not doc_tags:
            return False

        return bool(doc_tags & requested)

    def _match_meta_data(self, doc_type: str, requested_meta: Dict, metadata: Dict, raw: Dict) -> bool:
        """Match meta_data fields based on document type."""
        if not requested_meta:
            return True

        if not isinstance(raw, dict):
            return True  # If no raw data, don't filter by meta_data

        # Filter by 'name' field (for restaurant, attraction)
        if "name" in requested_meta:
            requested_name = self._norm_text(requested_meta.get("name"))
            if requested_name:
                doc_name = None
                if doc_type in ["restaurant", "attraction"]:
                    doc_name = self._norm_text(raw.get("name", ""))
                elif doc_type == "hotel":
                    doc_name = self._norm_text(raw.get("hotel_names", ""))
                
                if doc_name and requested_name not in doc_name and doc_name not in requested_name:
                    return False

        # Filter by 'tag' field (for attraction)
        if "tags" in requested_meta:
            requested_tags = {
                self._norm_text(tag)
                for tag in (requested_meta.get("tags") or [])
                if tag is not None
            }
            if requested_tags and not self._match_tags(requested_tags, metadata, raw):
                return False

        # Filter by 'price_range' (for restaurant, hotel, coach, flight)
        if "price_range" in requested_meta:
            price_range = requested_meta.get("price_range")
            if isinstance(price_range, list) and len(price_range) == 2:
                min_price, max_price = price_range[0], price_range[1]
                doc_price = None
                if isinstance(raw.get("price"), (int, float)):
                    doc_price = float(raw.get("price"))
                elif isinstance(raw.get("price"), str):
                    try:
                        # Try to extract number from price string
                        import re
                        price_str = re.sub(r'[^\d]', '', raw.get("price", ""))
                        if price_str:
                            doc_price = float(price_str)
                    except:
                        pass

                if doc_price is not None:
                    if doc_price < min_price or doc_price > max_price:
                        return False

        # Filter by 'brand' (for coach, flight)
        if "brand" in requested_meta:
            requested_brand = self._norm_text(requested_meta.get("brand"))
            if requested_brand:
                doc_brand = self._norm_text(raw.get("brand", ""))
                if doc_brand and requested_brand not in doc_brand and doc_brand not in requested_brand:
                    return False

        # Filter by 'from' and 'to' (for coach, flight)
        if "from" in requested_meta:
            requested_from = self._norm_text(requested_meta.get("from"))
            if requested_from:
                doc_from = self._norm_text(raw.get("take_place", ""))
                if doc_from and requested_from not in doc_from and doc_from not in requested_from:
                    return False

        if "to" in requested_meta:
            requested_to = self._norm_text(requested_meta.get("to"))
            if requested_to:
                doc_to = self._norm_text(raw.get("destination", "") or raw.get("trip_to", ""))
                if doc_to and requested_to not in doc_to and doc_to not in requested_to:
                    return False

        return True

    def _prefilter_candidate_indices(
        self, doc_type: Optional[str], location: Optional[str], meta_data: Dict
    ) -> List[int]:
        """Return vector indices that match fast metadata filters.
        Filter order: 1. type, 2. location, 3. meta_data fields."""
        if self.vectorstore is None:
            return []

        loc_norm = self._norm_text(location) if location else ""
        type_norm = self._norm_text(doc_type) if doc_type else ""

        candidates: List[int] = []
        for idx, doc_id in enumerate(self.vectorstore.index_to_docstore_id):
            doc = self.vectorstore.docstore._dict.get(doc_id)
            if doc is None:
                continue
            metadata = doc.metadata or {}
            raw = metadata.get("raw")
            # Handle raw if it's stored as a string (JSON)
            if isinstance(raw, str):
                try:
                    import json
                    raw = json.loads(raw)
                except:
                    raw = {}
            elif not isinstance(raw, dict):
                raw = {}

            # Step 1: Filter by type
            doc_type_norm = self._norm_text(metadata.get("type"))
            if type_norm:
                if not doc_type_norm or doc_type_norm != type_norm:
                    continue

            # Step 2: Filter by location
            if loc_norm and not self._match_location(loc_norm, metadata, raw):
                continue

            # Step 3: Filter by meta_data fields (name, tag, price_range, brand, from, to, etc.)
            # Use doc_type_norm (from metadata) or type_norm (from parameter) as fallback
            doc_type_for_meta = doc_type_norm or type_norm or ""
            if not self._match_meta_data(doc_type_for_meta, meta_data, metadata, raw):
                continue

            candidates.append(idx)

        return candidates

    def _similarity_search_on_indices(
        self, query: str, candidate_indices: List[int], k: int
    ) -> List[Document]:
        """Run similarity search on a pre-filtered subset of vectors."""
        if not candidate_indices:
            return []

        try:
            query_vec = np.asarray(self._embedding.embed_query(query), dtype="float32")
            # Reconstruct vectors for the filtered subset
            candidate_vectors = np.vstack(
                [self.vectorstore.index.reconstruct(idx) for idx in candidate_indices]
            ).astype("float32")

            # Use L2 distance (default for FAISS IndexFlatL2)
            distances = np.linalg.norm(candidate_vectors - query_vec, axis=1)
            top_indices = np.argsort(distances)[:k]

            docs: List[Document] = []
            for local_idx in top_indices:
                docstore_id = self.vectorstore.index_to_docstore_id[
                    candidate_indices[local_idx]
                ]
                doc = self.vectorstore.docstore._dict.get(docstore_id)
                if doc:
                    docs.append(doc)
            return docs
        except Exception as e:
            print(
                f"[TravelVectorStorage] Prefilter similarity failed ({type(e).__name__}): {e}. Falling back to full search."
            )
            return []

    def search(
        self,
        query: str,
        type: str,
        meta_data: Optional[dict] = None,
        location: Optional[str] = None,
        k: int = 10,
        return_raw: bool = True,
    ) -> List[Dict]:
        """Finding relevant travel info, filtered by type, location, and meta_data.
        
        Filter order:
        1. Filter by type
        2. Filter by location  
        3. Filter by meta_data fields (name, tag, price_range, brand, from, to, etc.)
        4. Run similarity search on filtered subset
        
        Args:
            query: Search query string
            type: Document type (attraction, restaurant, food, hotel, coach, flight)
            meta_data: Additional filters (name, tags, price_range, brand, from, to, etc.)
            location: Location filter
            k: Number of results to return
            return_raw: If True, return only raw data. If False, return full Document objects.
        
        Returns:
            List[Dict]: List of raw data dictionaries or Document objects
        """
        # Lazy load vectorstore on first search
        self._ensure_loaded()

        meta_data = meta_data or {}

        # Fast metadata pre-filter (type -> location -> meta_data) to shrink the candidate set
        candidate_indices = self._prefilter_candidate_indices(type, location, meta_data)
        results: List[Document] = []
        if candidate_indices:
            print(
                f"[TravelVectorStorage] Prefilter matched {len(candidate_indices)} docs; running similarity search on subset."
            )
            results = self._similarity_search_on_indices(
                query=query, candidate_indices=candidate_indices, k=k
            )

        # Fallback to full-corpus similarity search if prefilter is empty or failed
        if not results:
            print("[TravelVectorStorage] Prefilter empty, falling back to full search.")
            results = self.vectorstore.similarity_search(query, k=k)
            # Apply filters on full search results
            filtered_results = []
            type_norm = self._norm_text(type) if type else ""
            loc_norm = self._norm_text(location) if location else ""
            for doc in results:
                metadata = doc.metadata or {}
                raw = metadata.get("raw")
                # Handle raw if it's stored as a string (JSON)
                if isinstance(raw, str):
                    try:
                        import json
                        raw = json.loads(raw)
                    except:
                        raw = {}
                elif not isinstance(raw, dict):
                    raw = {}
                
                # Apply type filter
                if type_norm:
                    doc_type_norm = self._norm_text(metadata.get("type"))
                    if not doc_type_norm or doc_type_norm != type_norm:
                        continue
                
                # Apply location filter
                if loc_norm and not self._match_location(loc_norm, metadata, raw):
                    continue
                
                # Apply meta_data filter
                doc_type_for_meta = doc_type_norm or type_norm or ""
                if not self._match_meta_data(doc_type_for_meta, meta_data, metadata, raw):
                    continue
                
                filtered_results.append(doc)
            results = filtered_results[:k]

        # Return raw data if requested
        if return_raw:
            raw_results = []
            for doc in results:
                metadata = doc.metadata or {}
                raw_data = metadata.get("raw")
                # Handle raw if it's stored as a string (JSON)
                if isinstance(raw_data, str):
                    try:
                        import json
                        raw_data = json.loads(raw_data)
                    except:
                        raw_data = {}
                elif not isinstance(raw_data, dict):
                    raw_data = {}
                # Include basic metadata with raw data
                raw_results.append({
                    "raw": raw_data,
                    "type": metadata.get("type"),
                    "location": metadata.get("location"),
                    "source": metadata.get("source"),
                })
            return raw_results

        return results


def preload_vectorstore():
    """Preload vectorstore at startup to avoid first-call latency."""
    print("[TravelVectorStorage] Preloading vectorstore...")
    storage = TravelVectorStorage()
    storage._ensure_loaded()
    print("[TravelVectorStorage] Preload complete.")