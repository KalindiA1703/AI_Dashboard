"""Acceptance Test T-11: Canonical Unicode Header Disambiguation."""

from app.services.normalization import disambiguate_headers, normalize_header

def test_t11_canonical_unicode_header_disambiguation():
    """T-11: Verify exact disambiguation order for colliding and non-colliding headers."""
    input_headers = ["Role", "role", "rôle", "role__dup1", "ROLE"]
    
    canonical_headers, metadata = disambiguate_headers(input_headers)
    
    expected = ["Role", "role__dup2", "rôle", "role__dup1", "role__dup3"]
    assert canonical_headers == expected, f"Expected {expected}, got {canonical_headers}"
    
    # Check that original names are preserved in metadata
    assert [m["original_name"] for m in metadata] == input_headers
    assert metadata[0]["was_renamed"] is False
    assert metadata[1]["was_renamed"] is True
    assert metadata[2]["was_renamed"] is False  # Accent preserved in NFC
    assert metadata[3]["was_renamed"] is False  # Was originally named role__dup1
    assert metadata[4]["was_renamed"] is True   # Renamed to role__dup3 avoiding role__dup1 & role__dup2

def test_normalization_accent_preservation():
    """Verify NFC preserves distinct accents under casefold."""
    assert normalize_header("Role") == "role"
    assert normalize_header("role") == "role"
    assert normalize_header("rôle") == "rôle"
    assert normalize_header("Role") != normalize_header("rôle")
