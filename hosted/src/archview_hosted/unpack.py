"""An archive made by a stranger, to a folder of .py files, within the limits.

Every byte is hostile. Nothing is trusted but what was counted: the archive is inflated
here, in small steps, so the size of what comes out is known as it comes. Only ordinary
files whose names end in `.py` are written, under names checked part by part. Nothing
is ever extracted by `tarfile`; file contents are copied by hand.
"""

import re
import tarfile
import zlib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any, cast

from archview_hosted.outcomes import NoMap

_STEP = 64 * 1024  # most that one step of inflating may produce
_HEADER_LIMIT = 64 * 1024  # a pax or GNU long-name header is read whole; real ones are tiny
# Control characters, DEL, a backslash, or bytes that were not UTF-8 (tarfile keeps those
# as lone surrogates): the file system may refuse them or read them as something else.
_BAD_CHARACTER = re.compile(r"[\x00-\x1f\x7f\\\ud800-\udfff]")


@dataclass(frozen=True, slots=True)
class Limits:
    files: int = 5_000
    total: int = 50_000_000
    each: int = 2_000_000
    expanded: int = 2_000_000_000  # everything in the archive, kept or not


@dataclass(frozen=True, slots=True)
class Unpacked:
    files: int
    oversized: tuple[str, ...]  # over `each`: written empty, so the module stays on the map


DEFAULT_LIMITS = Limits()


class _Inflater:
    """The gunzipped bytes of a stream of chunks, counted as they are made."""

    def __init__(self, chunks: Iterator[bytes], limit: int):
        self._chunks = chunks
        self._limit = limit
        self._made = 0
        self._inflater = zlib.decompressobj(wbits=31)
        self._input = b""
        self._more = False  # the last step filled its quota, so there may be output waiting
        self._buffer = bytearray()

    def read(self, size: int | None = -1) -> bytes:
        want = _STEP if size is None or size < 0 else size
        while len(self._buffer) < want and self._step():
            pass
        out = bytes(self._buffer[:want])
        del self._buffer[:want]
        return out

    def finish(self) -> None:
        """Read to the end, so a cut-off or bad trailer is seen, still within the limit."""
        while self._step():
            self._buffer.clear()

    def _step(self) -> bool:
        """Inflate one small step. False when the stream is over."""
        if not self._input and not self._more:
            chunk = next(self._chunks, None)
            if chunk is None:
                if not self._inflater.eof:  # cut off in the middle, or never a gzip at all
                    raise NoMap("failed")
                return False
            self._input = chunk
        if self._inflater.eof:  # a gzip file may hold several members
            self._inflater = zlib.decompressobj(wbits=31)
        out = self._inflater.decompress(self._input, _STEP)
        self._input = (
            self._inflater.unused_data if self._inflater.eof else (self._inflater.unconsumed_tail)
        )
        self._more = len(out) == _STEP
        self._made += len(out)
        if self._made > self._limit:
            raise NoMap("too_large")
        self._buffer += out
        return True


class _Info(tarfile.TarInfo):
    """A header that cannot make `tarfile` read or keep more than a small amount."""

    def _proc_gnulong(self, tarfile: Any) -> Any:
        self._check_size()
        return super()._proc_gnulong(tarfile)  # type: ignore[misc]

    def _proc_pax(self, tarfile: Any) -> Any:
        self._check_size()
        return super()._proc_pax(tarfile)  # type: ignore[misc]

    def _proc_sparse(self, tarfile: Any) -> Any:
        # A sparse map grows with the archive; no repo needs one.
        raise NoMap("failed")

    def _check_size(self) -> None:
        if self.size > _HEADER_LIMIT:
            raise NoMap("failed")


def unpack(chunks: Iterable[bytes], into: Path, limits: Limits = DEFAULT_LIMITS) -> Unpacked:
    """Write the `.py` files of a gzipped tar into `into`, without its top folder.

    `into` is left as it is on a failure; the caller deletes it. Raises NoMap, nothing else.
    """
    try:
        return _unpack(_Inflater(iter(chunks), limits.expanded), into.resolve(), limits)
    except NoMap:
        raise
    except Exception:
        # Whatever the archive did to the readers, it is not a bug in the service. `from None`
        # keeps text from the archive out of a logged traceback.
        raise NoMap("failed") from None


def _unpack(reader: _Inflater, root: Path, limits: Limits) -> Unpacked:
    kept = total = 0
    oversized: list[str] = []
    # The reader has only what a stream needs, not the seek and write of typeshed's protocol.
    with tarfile.open(fileobj=cast(Any, reader), mode="r|", tarinfo=_Info) as tar:
        while (member := tar.next()) is not None:
            cast(Any, tar).members.clear()  # a stream would otherwise keep every header it has seen
            relative = _wanted(member)
            if relative is None:
                continue
            kept += 1
            if kept > limits.files:
                raise NoMap("too_large", files=kept)
            dest = root.joinpath(*relative)
            if not dest.resolve().is_relative_to(root):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            if member.size > limits.each:
                dest.write_bytes(b"")
                oversized.append("/".join(relative))
            else:
                total += _copy(tar.extractfile(member), dest, limits.each, limits.total - total)
    reader.finish()
    return Unpacked(files=kept, oversized=tuple(oversized))


def _wanted(member: tarfile.TarInfo) -> tuple[str, ...] | None:
    """The path of an ordinary `.py` file below the archive's top folder, else None."""
    if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or not member.name.endswith(".py"):
        return None
    parts = member.name.split("/")
    if len(parts) < 2 or any(_odd(part) for part in parts):
        return None
    return tuple(parts[1:])


def _odd(part: str) -> bool:
    return part in ("", ".", "..") or _BAD_CHARACTER.search(part) is not None


def _copy(source: IO[bytes] | None, dest: Path, each: int, room: int) -> int:
    """Copy by hand, counting what is really read. Returns the bytes written."""
    assert source is not None  # _wanted lets only regular files through
    count = 0
    with dest.open("wb") as out:
        while block := source.read(_STEP):
            count += len(block)
            if count > each or count > room:
                raise NoMap("too_large")
            out.write(block)
    return count
