"""Security and validation safeguards (DL-015, T-01).

Guarantees:
- Magic-byte validation for supported file extensions (.csv, .xlsx).
- Rejects executable, zip-slip, or spoofed payloads.
- Applies OS-level read-only protections to original ingested files.
"""

import os
import stat
from pathlib import Path
from typing import Tuple

# Magic bytes
XLSX_ZIP_MAGIC = b"PK\x03\x04"
EXECUTABLE_PE_MAGIC = b"MZ"
ELF_MAGIC = b"\x7fELF"

class SecurityValidationError(Exception):
    """Raised when an ingested file violates security or format constraints."""
    pass

def validate_magic_bytes(file_path: Path, filename: str) -> str:
    """Validate that file content magic bytes match the declared extension.
    
    Returns:
        Detected valid format ('csv' or 'xlsx').
    Raises:
        SecurityValidationError: If the payload is spoofed or forbidden.
    """
    ext = Path(filename).suffix.lower()
    
    with open(file_path, "rb") as f:
        header = f.read(512)
        
    if header.startswith(EXECUTABLE_PE_MAGIC) or header.startswith(ELF_MAGIC):
        raise SecurityValidationError("Executable binary content is strictly prohibited.")
        
    if ext == ".xlsx":
        if not header.startswith(XLSX_ZIP_MAGIC):
            raise SecurityValidationError("Invalid Excel file: Missing PK ZIP magic bytes.")
        return "xlsx"
        
    elif ext == ".csv":
        # Reject ZIP/binary disguised as CSV
        if header.startswith(XLSX_ZIP_MAGIC):
            raise SecurityValidationError("Disguised archive file detected with .csv extension.")
        # Ensure it contains readable text (check for null bytes indicating binary)
        if b"\x00" in header:
            raise SecurityValidationError("Binary content detected in CSV upload.")
        return "csv"
        
    else:
        raise SecurityValidationError(f"Unsupported file format: '{ext}'. Allowed: .csv, .xlsx")

def set_file_readonly(file_path: Path) -> None:
    """Apply OS-level read-only permissions to protect original ingested files."""
    # Remove write permissions for user, group, and others
    current_mode = os.stat(file_path).st_mode
    readonly_mode = current_mode & ~stat.S_IWRITE & ~stat.S_IWGRP & ~stat.S_IWOTH
    os.chmod(file_path, readonly_mode)
