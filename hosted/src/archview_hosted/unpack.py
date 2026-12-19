"""An archive made by a stranger, to a folder of .py files, within the limits.

Every byte is hostile. Nothing is trusted but what was counted: the archive is inflated
here, in small steps, so the size of what comes out is known as it comes. The tar format
is read by a small loop of our own, one 512-byte header at a time, because the standard
reader keeps whatever headers ask it to keep. Only ordinary files whose names end in
`.py` are written, under names checked part by part.

What goes wrong, and who hears of it: whatever an archive can cause (a bad header, a
broken gzip, a file system that refuses a name) is `NoMap`, the only exception raised
for it. A failed write is logged with its type and errno, never its message, which holds
a path. Errors from `chunks` and mistakes of ours pass through unchanged.
"""

import logging
import tarfile
import zlib
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from archview_hosted.outcomes import NoMap

log = logging.getLogger(__name__)

_STEP = 64 * 1024  # most that one step of inflating or skipping may handle
_BLOCK = 512
_HEADER_LIMIT = 64 * 1024  # a pax or GNU long-name header is read whole; real ones are tiny
_NAME_LIMIT = 1024  # characters in a path we keep; longer is never a Python package
# These carry no data after their header, whatever their size field says.
_NO_DATA = (
    tarfile.LNKTYPE,
    tarfile.SYMTYPE,
    tarfile.DIRTYPE,
    tarfile.FIFOTYPE,
    tarfile.CHRTYPE,
    tarfile.BLKTYPE,
)


@dataclass(frozen=True, slots=True)
class Limits:
    files: int = 5_000
    total: int = 50_000_000
    each: int = 2_000_000
    expanded: int = 2_000_000_000  # everything in the archive, kept or not


DEFAULT_LIMITS = Limits()


@dataclass(frozen=True, slots=True)
class Unpacked:
    files: int
    oversized: tuple[str, ...]  # over `each`: written empty, so the module stays on the map


class _Inflater:
    """The gunzipped bytes of a stream of chunks, counted as they are made."""

    def __init__(self, chunks: Iterator[bytes], limit: int):
        self._chunks = chunks
        self._limit = limit
        self._made = 0
        self._members = 0
        self._inflater = zlib.decompressobj(wbits=31)
        self._open = False  # inside a gzip member
        self._input = b""
        self._more = False  # the last step filled its quota, so output may be waiting
        self._buffer = bytearray()

    def read(self, size: int) -> bytes:
        """Up to `size` bytes; fewer only at the end of the stream."""
        while len(self._buffer) < size and self._step():
            pass
        out = bytes(self._buffer[:size])
        del self._buffer[:size]
        return out

    def read_exact(self, size: int) -> bytes:
        out = self.read(size)
        if size < 0 or len(out) < size:
            raise NoMap("failed")  # the archive ends in the middle of something
        return out

    def skip(self, size: int) -> None:
        """Read and drop `size` bytes, in small steps, so a size that lies ends with the input."""
        if size < 0:
            raise NoMap("failed")
        while size > 0:
            got = len(self.read(min(size, _STEP)))
            if not got:
                raise NoMap("failed")
            size -= got

    def finish(self) -> None:
        """Read to the end, so a cut-off or bad trailer is seen, still within the limit."""
        while self._step():
            self._buffer.clear()

    def _step(self) -> bool:
        """Inflate one small step. False when the stream is over."""
        while not self._input and not self._more:
            chunk = next(self._chunks, None)
            if chunk is None:
                if self._open or not self._members:  # cut off in the middle, or no gzip at all
                    raise NoMap("failed")
                return False
            self._input = chunk
        if not self._open:  # a gzip file may hold several members
            self._inflater = zlib.decompressobj(wbits=31)
            self._open = True
            self._members += 1
        out = self._inflater.decompress(self._input, _STEP)
        if self._inflater.eof:
            self._input, self._more, self._open = self._inflater.unused_data, False, False
        else:
            self._input, self._more = self._inflater.unconsumed_tail, len(out) == _STEP
        self._made += len(out)
        if self._made > self._limit:
            raise NoMap("too_large")
        self._buffer += out
        return True


def unpack(chunks: Iterable[bytes], into: Path, limits: Limits = DEFAULT_LIMITS) -> Unpacked:
    """Write the `.py` files of a gzipped tar into `into`, without its top folder.

    `into` is left as it is on a failure; the caller deletes it. Raises NoMap for anything
    the archive or the disk caused; an error raised by `chunks` passes through.
    """
    try:
        return _unpack(_Inflater(iter(chunks), limits.expanded), into.resolve(), limits)
    except (tarfile.TarError, zlib.error):
        # `from None` keeps text from the archive out of a logged traceback.
        raise NoMap("failed") from None


@contextmanager
def _disk() -> Iterator[None]:
    """A failing write is not the archive's fault, but it is the repo's problem: no map."""
    try:
        yield
    except OSError as err:
        log.warning("unpack: write failed: %s, errno %s", type(err).__name__, err.errno)
        raise NoMap("failed") from None


def _unpack(reader: _Inflater, root: Path, limits: Limits) -> Unpacked:
    kept = total = 0
    oversized: list[str] = []
    folders: set[str] = set()
    named: str | None = None  # the path a pax or GNU header gave the next member
    while True:
        block = reader.read_exact(_BLOCK)
        if block.count(0) == _BLOCK:  # the zero block: the archive ends here, and only here
            break
        info = tarfile.TarInfo.frombuf(block, "utf-8", "surrogateescape")
        if info.size < 0:  # a size field can hold a negative number; it would undo every count
            raise NoMap("failed")
        if info.type == tarfile.GNUTYPE_SPARSE:
            # Its extension blocks are not in its size, so what follows would be read as headers.
            raise NoMap("failed")
        size, padding = info.size, -info.size % _BLOCK
        if info.type in (tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME):
            named = _long_name(reader, info) or named
            continue
        if info.type == tarfile.XGLTYPE:  # a global header is never kept
            reader.skip(size + padding)
            continue
        name, named = named or info.name, None  # a long name serves one member, kept or not
        has_data = info.type not in _NO_DATA
        relative = _wanted(name, info.type)
        dest = _inside(root, relative)
        if dest is None or relative is None:
            if has_data:
                reader.skip(size + padding)
            continue
        kept += 1
        if kept > limits.files:
            raise NoMap("too_large", files=kept)
        _count_folders(folders, relative, limits.files)
        if size > limits.each:  # the module stays on the map, empty
            _write(dest, b"")
            oversized.append("/".join(relative))
            reader.skip(size + padding)
            continue
        total += size
        if total > limits.total:
            raise NoMap("too_large")
        data = reader.read_exact(size)
        reader.skip(padding)
        _write(dest, data)
    reader.finish()
    return Unpacked(files=kept, oversized=tuple(oversized))


def _long_name(reader: _Inflater, info: tarfile.TarInfo) -> str | None:
    """The path a pax (`x`) or GNU long-name (`L`) header gives the next member, if any."""
    if info.size > _HEADER_LIMIT:
        raise NoMap("failed")
    data = reader.read_exact(info.size)
    reader.skip(-info.size % _BLOCK)
    if info.type == tarfile.GNUTYPE_LONGNAME:
        return data.split(b"\0", 1)[0].decode("utf-8", "surrogateescape")
    records = _pax_records(data)
    # A `size` record, or any sparse record, changes how much data follows the next header,
    # and a stream that guesses wrong reads data as headers. So the archive fails, not just
    # that member.
    if "size" in records or any(key.startswith("GNU.sparse") for key in records):
        raise NoMap("failed")
    return records.get("path")


def _pax_records(data: bytes) -> dict[str, str]:
    """`<length> <key>=<value>\\n`, repeated; a later record replaces an earlier one."""
    records: dict[str, str] = {}
    pos = 0
    while pos < len(data):
        space = data.find(b" ", pos)
        digits = data[pos:space]
        if space < 0 or not digits.isdigit() or len(digits) > 6:
            raise NoMap("failed")
        end = pos + int(digits)
        if end <= space + 1 or end > len(data) or data[end - 1] != ord("\n"):
            raise NoMap("failed")
        key, equals, value = data[space + 1 : end - 1].partition(b"=")
        if not equals:
            raise NoMap("failed")
        records[key.decode("utf-8", "surrogateescape")] = value.decode("utf-8", "surrogateescape")
        pos = end
    return records


def _wanted(name: str, kind: bytes) -> tuple[str, ...] | None:
    """The path of an ordinary `.py` file below the archive's top folder, else None."""
    if kind not in (tarfile.REGTYPE, tarfile.AREGTYPE) or not name.endswith(".py"):
        return None
    parts = name.split("/")
    if len(name) > _NAME_LIMIT or len(parts) < 2 or any(_odd(part) for part in parts):
        return None
    return tuple(parts[1:])


def _odd(part: str) -> bool:
    """Empty, a dot, or anything the file system may read as something else. isprintable()
    refuses control characters, lone surrogates (bytes that were not UTF-8) and text
    direction marks."""
    return part in ("", ".", "..") or "\\" in part or not part.isprintable()


def _inside(root: Path, relative: tuple[str, ...] | None) -> Path | None:
    """Where a file goes, unless it would land outside `root` (a link already there)."""
    if relative is None:
        return None
    dest = root.joinpath(*relative)
    with _disk():
        return dest if dest.resolve().is_relative_to(root) else None


def _count_folders(folders: set[str], relative: tuple[str, ...], most: int) -> None:
    """Folders are limited like files, and before they are made."""
    for depth in range(1, len(relative)):
        folders.add("/".join(relative[:depth]))
    if len(folders) > most:
        raise NoMap("too_large")


def _write(dest: Path, data: bytes) -> None:
    with _disk():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
