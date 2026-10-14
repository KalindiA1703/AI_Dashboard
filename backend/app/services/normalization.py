"""Unicode header normalization and collision-free disambiguation (DL-020, T-11)."""

import unicodedata
from typing import List, Tuple, Dict, Any

def normalize_header(header: str) -> str:
    """Normalize a header string using Unicode NFC and casefold.
    
    Preserves accents/diacritics as distinct characters while performing
    canonical composition and case-insensitive comparison.
    """
    return unicodedata.normalize("NFC", header).casefold()

def disambiguate_headers(raw_headers: List[str]) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Resolve duplicate and case-colliding column headers deterministically.
    
    Guarantees that:
    1. Every assigned canonical identifier is unique across the schema.
    2. Assigned identifiers never collide with any original normalized header
       or previously assigned disambiguated identifier.
    3. Original display names are preserved in metadata.
    
    Example:
        ['Role', 'role', 'rôle', 'role__dup1', 'ROLE']
        -> ['Role', 'role__dup2', 'rôle', 'role__dup1', 'role__dup3']
    """
    # Pre-compute all normalized forms of the original input headers to prevent
    # synthetic names from colliding with later raw headers in the same schema.
    original_normalized_set = {normalize_header(h) for h in raw_headers}
    
    allocated_normalized_set = set()
    result_headers: List[str] = []
    metadata: List[Dict[str, Any]] = []
    
    for idx, raw_name in enumerate(raw_headers):
        norm = normalize_header(raw_name)
        
        if norm not in allocated_normalized_set:
            # First occurrence: retain exact original casing/string
            final_name = raw_name
            allocated_normalized_set.add(norm)
        else:
            # Collision detected: find smallest K >= 1 that is completely collision-free
            base = normalize_header(raw_name)
            k = 1
            while True:
                candidate = f"{base}__dup{k}"
                candidate_norm = normalize_header(candidate)
                
                # Must not collide with any original header OR any allocated name
                if (candidate_norm not in original_normalized_set and 
                    candidate_norm not in allocated_normalized_set):
                    final_name = candidate
                    allocated_normalized_set.add(candidate_norm)
                    break
                k += 1
        
        result_headers.append(final_name)
        metadata.append({
            "column_index": idx,
            "original_name": raw_name,
            "canonical_name": final_name,
            "was_renamed": final_name != raw_name
        })
        
    return result_headers, metadata
