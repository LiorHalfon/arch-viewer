"""Which extractor reads which language. The names are the ones in `LANGUAGES`."""

from __future__ import annotations

from archview.extract.extractor import Extractor
from archview.extract.python import read_python
from archview.extract.typescript import read_typescript
from archview.model.language import PYTHON, TYPESCRIPT

EXTRACTORS: dict[str, Extractor] = {
    PYTHON.name: read_python,
    TYPESCRIPT.name: read_typescript,
}
