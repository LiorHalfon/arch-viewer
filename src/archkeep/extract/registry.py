"""Which extractor reads which language. The names are the ones in `LANGUAGES`."""

from __future__ import annotations

from archkeep.extract.extractor import Extractor
from archkeep.extract.python import read_python
from archkeep.extract.typescript import read_typescript
from archkeep.model.language import PYTHON, TYPESCRIPT

EXTRACTORS: dict[str, Extractor] = {
    PYTHON.name: read_python,
    TYPESCRIPT.name: read_typescript,
}
