"""
Script to rebuild the vectorstore with proper metadata preservation.
This will delete the cached vectorstore and rebuild it from JSONL.
"""
import os
import shutil
from travel_vectorstore.storage import TravelVectorStorage

def rebuild_vectorstore():
    """Rebuild the vectorstore from scratch."""
    print("=" * 80)
    print("REBUILDING VECTORSTORE")
    print("=" * 80)
    
    # Get the cache path
    cache_path = os.path.join(
        os.path.dirname(__file__), 
        "travel_vectorstore", 
        "faiss_cache"
    )
    
    # Delete existing cache
    if os.path.exists(cache_path):
        print(f"\n[1] Deleting existing cache at: {cache_path}")
        shutil.rmtree(cache_path)
        print("  ✓ Cache deleted")
    else:
        print(f"\n[1] No existing cache found at: {cache_path}")
    
    # Rebuild with reset=True
    print("\n[2] Building new vectorstore from JSONL...")
    storage = TravelVectorStorage(reset=True)
    storage._ensure_loaded()
    
    # Verify metadata is present
    print("\n[3] Verifying metadata in rebuilt vectorstore...")
    if storage.vectorstore:
        sample_count = 0
        metadata_found = 0
        type_found = 0
        raw_found = 0
        
        # Check if docstore is accessible
        print(f"  Docstore type: {type(storage.vectorstore.docstore)}")
        print(f"  Total doc IDs: {len(storage.vectorstore.index_to_docstore_id)}")
        
        # Try different ways to access documents
        print("\n  Trying to access documents...")
        
        # Method 1: Direct access via docstore
        try:
            docstore_dict = storage.vectorstore.docstore._dict
            print(f"    Docstore dict type: {type(docstore_dict)}")
            print(f"    Docstore dict length: {len(docstore_dict)}")
            if docstore_dict:
                first_key = list(docstore_dict.keys())[0]
                first_doc = docstore_dict[first_key]
                print(f"    First doc type: {type(first_doc)}")
                print(f"    First doc metadata: {first_doc.metadata if hasattr(first_doc, 'metadata') else 'No metadata attr'}")
        except Exception as e:
            print(f"    Error accessing docstore: {e}")
        
        # Method 2: Use similarity_search to get documents
        try:
            test_results = storage.vectorstore.similarity_search("test", k=5)
            print(f"    Similarity search returned {len(test_results)} docs")
            if test_results:
                for i, doc in enumerate(test_results[:3]):
                    metadata = doc.metadata or {}
                    print(f"    Result doc {i+1} metadata keys: {list(metadata.keys())}")
                    if metadata:
                        metadata_found += 1
                        if 'type' in metadata:
                            type_found += 1
                        if 'raw' in metadata:
                            raw_found += 1
        except Exception as e:
            print(f"    Error in similarity search: {e}")
        
        # Method 3: Use similarity_search (most reliable way to access documents)
        print("\n  Using similarity_search to verify metadata (most reliable)...")
        try:
            search_results = storage.vectorstore.similarity_search("địa điểm du lịch", k=20)
            print(f"    Found {len(search_results)} documents via similarity_search")
            
            for i, doc in enumerate(search_results):
                metadata = doc.metadata or {}
                if metadata:
                    metadata_found += 1
                    if 'type' in metadata:
                        type_found += 1
                    if 'raw' in metadata:
                        raw_found += 1
                
                if i < 5:
                    print(f"\n    Sample doc {i+1}:")
                    print(f"      Metadata keys: {list(metadata.keys())}")
                    print(f"      Type: {metadata.get('type')}")
                    print(f"      Location: {metadata.get('location')}")
                    print(f"      Has raw: {'raw' in metadata}")
                    if 'raw' in metadata:
                        raw = metadata.get('raw')
                        print(f"      Raw type: {type(raw).__name__}")
                        if isinstance(raw, dict):
                            print(f"      Raw keys: {list(raw.keys())[:5]}")
        except Exception as e:
            print(f"    ✗ Error in similarity_search: {e}")
            import traceback
            traceback.print_exc()
        
        print(f"\n  Summary (from similarity_search):")
        print(f"    Total checked: {len(search_results) if 'search_results' in locals() else 0}")
        print(f"    With metadata: {metadata_found}")
        print(f"    With 'type': {type_found}")
        print(f"    With 'raw': {raw_found}")
        
        if metadata_found == 0:
            print("\n  ⚠ WARNING: No metadata found! FAISS may not be preserving metadata.")
            print("  This could be a FAISS serialization issue with complex metadata.")
            print("  The metadata exists after splitting but disappears after FAISS save/load.")
        elif type_found == 0 or raw_found == 0:
            print("\n  ⚠ WARNING: Some metadata fields are missing!")
        else:
            print("\n  ✓ Metadata appears to be preserved correctly!")
    
    print("\n" + "=" * 80)
    print("REBUILD COMPLETE")
    print("=" * 80)
    print("\nYou can now run: python test_vectorstore_search.py")

if __name__ == "__main__":
    rebuild_vectorstore()

