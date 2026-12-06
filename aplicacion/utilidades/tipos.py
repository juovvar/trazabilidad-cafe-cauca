"""Alias de tipos compartidos por las anotaciones (revisadas con mypy, ver pyproject.toml)."""

from typing import Any

# Un documento de MongoDB tal como lo devuelve PyMongo (por ejemplo, un usuario).
type Documento = dict[str, Any]
