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
from dataclasses import dataclass, field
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
    files: int = 10_000
    total: int = 100_000_000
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
        if not self._fill():
            return False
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
            raise NoMap("too_large", limit="expanded")
        self._buffer += out
        return True

    def _fill(self) -> bool:
        """Something to inflate, or output still waiting. False at the stream's proper end."""
        while not self._input and not self._more:
            chunk = next(self._chunks, None)
            if chunk is None:
                if self._open or not self._members:  # cut off in the middle, or no gzip at all
                    raise NoMap("failed")
                return False
            self._input = chunk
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
    kept = _Kept(limits)
    named: str | None = None  # the path a pax or GNU header gave the next member
    while (info := _header(reader)) is not None:
        if info.type in (tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME):
            named = _long_name(reader, info) or named
        elif info.type == tarfile.XGLTYPE:  # a global header is never kept
            reader.skip(_padded(info.size))
        else:
            _member(reader, info, named or info.name, root, kept)
            named = None  # a long name serves one member, kept or not
    reader.finish()
    return Unpacked(files=kept.files, oversized=tuple(kept.oversized))


@dataclass(slots=True)
class _Kept:
    """The files written so far, held to the limits as each one comes."""

    limits: Limits
    files: int = 0
    total: int = 0
    oversized: list[str] = field(default_factory=list)
    folders: set[str] = field(default_factory=set)

    def file(self, relative: tuple[str, ...]) -> None:
        self.files += 1
        if self.files > self.limits.files:
            raise NoMap("too_large", files=self.files, limit="files")
        _count_folders(self.folders, relative, self.limits.files)

    def data(self, size: int) -> None:
        self.total += size
        if self.total > self.limits.total:
            raise NoMap("too_large", limit="total")


def _header(reader: _Inflater) -> tarfile.TarInfo | None:
    """The next member's header, or None at the zero block that ends the archive."""
    block = reader.read_exact(_BLOCK)
    if block.count(0) == _BLOCK:  # the zero block: the archive ends here, and only here
        return None
    info = tarfile.TarInfo.frombuf(block, "utf-8", "surrogateescape")
    if info.size < 0:  # a size field can hold a negative number; it would undo every count
        raise NoMap("failed")
    if info.type == tarfile.GNUTYPE_SPARSE:
        # Its extension blocks are not in its size, so what follows would be read as headers.
        raise NoMap("failed")
    return info


def _member(reader: _Inflater, info: tarfile.TarInfo, name: str, root: Path, kept: _Kept) -> None:
    """Write one member when it is a `.py` file to keep; otherwise read past its data."""
    relative = _wanted(name, info.type)
    dest = _inside(root, relative)
    if dest is None or relative is None:
        if info.type not in _NO_DATA:
            reader.skip(_padded(info.size))
        return
    kept.file(relative)
    if info.size > kept.limits.each:  # the module stays on the map, empty
        _write(dest, b"")
        kept.oversized.append("/".join(relative))
        reader.skip(_padded(info.size))
        return
    kept.data(info.size)
    data = reader.read_exact(info.size)
    reader.skip(-info.size % _BLOCK)
    _write(dest, data)


def _padded(size: int) -> int:
    """A member's data with the zeros that fill its last block."""
    return size + -size % _BLOCK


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
        key, value, pos = _pax_record(data, pos)
        records[key] = value
    return records


def _pax_record(data: bytes, pos: int) -> tuple[str, str, int]:
    """The key and value of the record at `pos`, and where the next record starts."""
    space, end = _pax_bounds(data, pos)
    key, equals, value = data[space + 1 : end - 1].partition(b"=")
    if not equals:
        raise NoMap("failed")
    return key.decode("utf-8", "surrogateescape"), value.decode("utf-8", "surrogateescape"), end


def _pax_bounds(data: bytes, pos: int) -> tuple[int, int]:
    """Where the record at `pos` has the space after its length, and where it ends."""
    space = data.find(b" ", pos)
    digits = data[pos:space]
    if space < 0 or not digits.isdigit() or len(digits) > 6:
        raise NoMap("failed")
    end = pos + int(digits)
    if end <= space + 1 or end > len(data) or data[end - 1] != ord("\n"):
        raise NoMap("failed")
    return space, end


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
        raise NoMap("too_large", limit="folders")


def _write(dest: Path, data: bytes) -> None:
    with _disk():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
