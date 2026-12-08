# -*- coding: utf-8 -*-
"""Integrity helpers for the global parser's import-map cache."""
import hashlib
from typing import Mapping, Optional

from .cache_io import read_text_or_none
from .compiler_params import COMPILER_PARAMS


_FOOTER_PREFIX: str = "#viola-imports-v1|"


def _digest(text: str) -> str:
    """Return the digest of normalized cache text."""
    return hashlib.sha256(text.encode(COMPILER_PARAMS["encoding"])).hexdigest()


def serialize_import_cache(imports: Mapping[str, str], symbol_table_text: str) -> str:
    """Serialize imports and bind them to both their body and symbol table generation."""
    body: str = "".join(f"{key}={value}\n" for key, value in imports.items())
    return f"{body}{_FOOTER_PREFIX}{_digest(body)}|{_digest(symbol_table_text)}\n"


def parse_import_cache(text: str, symbol_table_text: str) -> Optional[dict[str, str]]:
    """Parse a complete import cache, rejecting truncated or cross-generation tables."""
    lines: list[str] = text.splitlines(keepends=True)
    if len(lines) == 0 or not lines[-1].endswith("\n"):
        return None
    footer: str = lines[-1].rstrip("\r\n")
    if not footer.startswith(_FOOTER_PREFIX):
        return None
    digests: list[str] = footer[len(_FOOTER_PREFIX):].split("|")
    if len(digests) != 2 or any(len(value) != 64 for value in digests):
        return None
    try:
        for value in digests:
            int(value, 16)
    except ValueError:
        return None

    body: str = "".join(lines[:-1])
    if body != "" and not body.endswith("\n"):
        return None
    if digests != [_digest(body), _digest(symbol_table_text)]:
        return None

    imports: dict[str, str] = {}
    for line in body.splitlines():
        if "=" not in line:
            return None
        key, value = line.split("=", 1)
        if key == "" or value == "" or key.strip() != key or value.strip() != value or key in imports:
            return None
        imports[key] = value
    return imports


def read_import_cache(imports_path: str, symbol_table_path: str,
                     symbol_table_text: Optional[str] = None) -> Optional[dict[str, str]]:
    """Read and validate an import table against the symbol table it accompanies."""
    imports_text: Optional[str] = read_text_or_none(imports_path, COMPILER_PARAMS["encoding"])
    if symbol_table_text is None:
        symbol_table_text = read_text_or_none(
            symbol_table_path, COMPILER_PARAMS["encoding"])
    if imports_text is None or symbol_table_text is None:
        return None
    return parse_import_cache(imports_text, symbol_table_text)
