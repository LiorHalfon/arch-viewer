"""The sources grimp is given: the packages themselves, less what it cannot read.

One file grimp cannot parse or decode stops it, and it has no way to leave a file out
(3.17). So once a package turns out to hold one, grimp is sent to a stand-in for that
package instead: a temporary folder of links to the same files, where that one is empty.
Its module is still found, with no imports, and everything else resolves as it would have
(ADR 0034). Code that can be read is read where it is.
"""

from __future__ import annotations

import os
import re
import shutil
import tokenize
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from archview.extract.errors import ExtractionError

CODING = re.compile(rb"^[ \t\f]*#.*?coding[:=][ \t]*([-\w.]+)")  # PEP 263
UTF_8 = (b"utf-8", b"utf8")  # the encodings grimp gets as they are, with no name at all
QUOTED = 80  # characters of a line shown to the user


@dataclass(frozen=True, slots=True, order=True)
class Unread:
    """A file left out: `module` is in the graph, its imports are not."""

    module: str
    file: Path
    line: int
    text: str
    why: str


class Sources:
    """Where grimp finds each package in `roots`, a `{package name: source root}`.

    Opening it finds the files that cannot be decoded, before grimp does: its Rust panics
    on one, and prints a report of its own to stderr. A file that is not valid Python is
    for grimp to say, and the caller passes it on to `leave_out`.
    """

    def __init__(self, roots: Mapping[str, Path]):
        self.roots = dict(roots)
        self._real = dict(roots)
        self._unread: list[Unread] = []
        self._temporary: list[TemporaryDirectory] = []

    def __enter__(self) -> Sources:
        try:
            for name, root in sorted(self._real.items()):
                for file in list(_source_files(root / name)):
                    self._decode(name, file.relative_to(root))
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_) -> None:
        for folder in self._temporary:
            folder.cleanup()

    @property
    def unread(self) -> tuple[Unread, ...]:
        return tuple(sorted(self._unread))

    def leave_out(self, file: Path, line: int, text: str, why: str) -> None:
        """Empty `file`, one grimp was given, in what grimp is given next."""
        name = next(n for n, root in self.roots.items() if file.is_relative_to(root / n))
        self._leave_out(name, file.relative_to(self.roots[name]), line, text, why)

    def _leave_out(self, name: str, path: Path, line: int, text: str, why: str) -> None:
        module = ".".join(path.with_suffix("").parts).removesuffix(".__init__")
        self._unread.append(Unread(module, self._real[name] / path, line, _quoted(text), why))
        self._replace(name, path, b"")

    def _decode(self, name: str, path: Path) -> None:
        """Leave out a file nobody can decode, and turn one in another encoding into UTF-8."""
        try:
            data = (self._real[name] / path).read_bytes()
        except OSError as error:
            self._leave_out(name, path, 1, "", error.strerror or type(error).__name__)
            return
        try:
            converted = _converted(data)
        except (SyntaxError, LookupError, UnicodeError):  # unknown, not for text, does not fit
            line, quoted = _undecodable(data)
            why = "not UTF-8, and names no encoding that fits"
            self._leave_out(name, path, line, quoted, why)
            return
        if converted != data:
            self._replace(name, path, converted)

    def _replace(self, name: str, path: Path, content: bytes) -> None:
        try:
            if self.roots[name] == self._real[name]:
                self.roots[name] = self._stand_in(name)
            file = self.roots[name] / path
            file.unlink()  # the link, not what it leads to
            file.write_bytes(content)
        except OSError as error:
            raise ExtractionError(f"{path.as_posix()} cannot be left out: {error}") from error

    def _stand_in(self, name: str) -> Path:
        """A source root holding `name` with the files grimp would read, and no others."""
        folder = TemporaryDirectory(prefix="archview-")
        self._temporary.append(folder)
        root = Path(folder.name)
        for file in _source_files(self._real[name] / name):
            copy = root / file.relative_to(self._real[name])
            copy.parent.mkdir(parents=True, exist_ok=True)
            _link(copy, file)
        return root


def _link(link: Path, file: Path) -> None:
    try:
        os.symlink(file, link)
    except OSError:  # Windows, for most users; a file that cannot be copied is left out too
        if file.is_file() and os.access(file, os.R_OK):
            shutil.copyfile(file, link)
        else:
            link.touch()


def _source_files(package: Path) -> Iterator[Path]:
    """The files grimp will read, by its own rules: no folder an import cannot name, and
    inside a package none without an `__init__.py`. It follows links, as grimp does."""
    regular: set[Path] = set()
    for directory, subdirs, files in os.walk(package, followlinks=True):
        here = Path(directory)
        if "__init__.py" not in files and here.parent in regular:
            subdirs.clear()
            continue
        if "__init__.py" in files:
            regular.add(here)
        subdirs[:] = [name for name in subdirs if name.isidentifier()]
        yield from (here / name for name in sorted(files) if _is_module(name))


def _is_module(name: str) -> bool:
    return name.endswith(".py") and name.count(".") == 1 and name != ".py"


def _codings(data: bytes) -> list[tuple[int, re.Match[bytes]]]:
    """What grimp takes for an encoding's name: in either of the first two lines, where
    Python wants nothing but comments above it."""
    lines = enumerate(data.splitlines()[:2])
    return [(n, found) for n, line in lines if (found := CODING.match(line))]


def _converted(data: bytes) -> bytes:
    """A file's bytes in UTF-8, unless they are already, by a name grimp knows: it knows
    fewer encodings, by fewer names, than Python does."""
    encoding, _ = tokenize.detect_encoding(BytesIO(data).readline)
    text = data.decode(encoding)
    if all(found[1].lower() in UTF_8 for _, found in _codings(data)):
        return data
    return _in_utf_8(text)


def _in_utf_8(text: str) -> bytes:
    data = text.encode()
    lines = data.splitlines(keepends=True)
    for n, found in _codings(data):
        start, end = found.span(1)
        lines[n] = lines[n][:start] + b"utf-8" + lines[n][end:]
    return b"".join(lines)


def _undecodable(data: bytes) -> tuple[int, str]:
    """The first line that is not UTF-8, else the one that names an encoding that does not
    fit: its number and its text."""
    lines = data.splitlines() or [b""]
    try:
        data.decode()
        index = next((n for n, _ in _codings(data)), 0)
    except UnicodeDecodeError as error:
        index = len((data[: error.start] + b"x").splitlines()) - 1
    return index + 1, lines[index].decode(errors="replace")


def _quoted(line: str) -> str:
    """A line of the analysed code, safe to print: no control characters, not too long."""
    return "".join(c for c in line.strip() if c.isprintable())[:QUOTED]
