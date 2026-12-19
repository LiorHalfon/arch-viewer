import gzip
import io
import random
import tarfile
import zlib
from pathlib import Path

import pytest

from archview_hosted.outcomes import NoMap
from archview_hosted.unpack import Limits, Unpacked, unpack

TOP = "x-sha/"


def file_info(name: str, size: int) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.size = size
    return info


def make_tar(members: list[tuple[tarfile.TarInfo, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", errors="surrogateescape") as tar:
        for info, data in members:
            tar.addfile(info, io.BytesIO(data) if data else None)
    return buffer.getvalue()


def files(named: dict[str, bytes]) -> list[tuple[tarfile.TarInfo, bytes]]:
    """Plain files below the archive's top folder."""
    return [(file_info(TOP + name, len(data)), data) for name, data in named.items()]


def archive(members: list[tuple[tarfile.TarInfo, bytes]]) -> bytes:
    return gzip.compress(make_tar(members))


def pieces(data: bytes, size: int = 1000):
    return (data[start : start + size] for start in range(0, len(data), size))


def written(into: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(into)): p.read_bytes() for p in sorted(into.rglob("*")) if p.is_file()
    }


def test_keeps_only_ordinary_python_files(tmp_path):
    def special(name: str, kind: bytes, link: str = "") -> tuple[tarfile.TarInfo, bytes]:
        info = tarfile.TarInfo(TOP + name)
        info.type = kind
        info.linkname = link
        return info, b""

    members = files(
        {
            "pkg/a.py": b"A = 1\n",
            "README.md": b"hello",
            "pkg/b.pyc": b"\0",
            "archview.toml": b"abc",
        }
    )
    members += [
        special("pkg/link.py", tarfile.SYMTYPE, "a.py"),
        special("pkg/hard.py", tarfile.LNKTYPE, TOP + "pkg/a.py"),
        special("pkg/fifo.py", tarfile.FIFOTYPE),
        special("pkg/dir.py", tarfile.DIRTYPE),
    ]
    into = tmp_path / "into"
    into.mkdir()

    result = unpack(pieces(archive(members)), into)

    assert written(into) == {"pkg/a.py": b"A = 1\n"}
    assert result == Unpacked(files=1, oversized=())


def test_names_that_climb_out_are_never_written(tmp_path):
    names = [
        "../evil.py",
        "/evil.py",
        "x-sha/../../evil.py",
        "x-sha/a\\..\\evil.py",
        "x-sha/./b.py",
    ]
    members = [(file_info(name, 1), b"1") for name in names]
    into = tmp_path / "deep" / "into"
    into.mkdir(parents=True)

    result = unpack(pieces(archive(members)), into)

    assert result.files == 0
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_names_with_odd_characters_are_skipped(tmp_path):
    members = [
        (file_info(TOP + "pkg/\udcff.py", 1), b"1"),  # bytes that are not UTF-8
        (file_info(TOP + "pkg/tab\t.py", 1), b"1"),
        (file_info(TOP + "pkg/ok.py", 1), b"1"),
    ]

    unpack(pieces(archive(members)), tmp_path)

    assert list(written(tmp_path)) == ["pkg/ok.py"]


def test_a_file_over_the_limit_stays_as_an_empty_module(tmp_path):
    members = files({"pkg/big.py": b"x" * 11, "pkg/small.py": b"y" * 10})

    result = unpack(pieces(archive(members)), tmp_path, Limits(each=10))

    assert written(tmp_path) == {"pkg/big.py": b"", "pkg/small.py": b"y" * 10}
    assert result == Unpacked(files=2, oversized=("pkg/big.py",))


def test_too_many_files(tmp_path):
    members = [(file_info(f"{TOP}p/{n}.py", 1), b"1") for n in range(3)]

    with pytest.raises(NoMap) as caught:
        unpack(pieces(archive(members)), tmp_path, Limits(files=2))

    assert (caught.value.case, caught.value.files) == ("too_large", 3)


def test_too_many_bytes_in_all(tmp_path):
    members = [(file_info(f"{TOP}p/{n}.py", 6), b"x" * 6) for n in range(3)]

    with pytest.raises(NoMap) as caught:
        unpack(pieces(archive(members)), tmp_path, Limits(total=15))

    assert caught.value.case == "too_large"


def test_sizes_are_counted_not_believed(tmp_path):
    # 3 MB of zeros is a few KB of gzip: a small download that expands a lot.
    bomb = archive([(file_info(TOP + "p/zeros.txt", 3_000_000), bytes(3_000_000))])
    taken = []

    def chunks():
        for piece in pieces(bomb, 50):
            taken.append(piece)
            yield piece

    with pytest.raises(NoMap) as caught:
        unpack(chunks(), tmp_path, Limits(expanded=100_000))

    assert caught.value.case == "too_large"
    assert len(taken) < len(bomb) // 50 // 2  # it did not read the rest


def test_a_gzip_made_of_many_members_is_read_whole(tmp_path):
    data = make_tar(files({"a.py": b"1"}))
    halves = gzip.compress(data[:512]) + gzip.compress(data[512:])

    assert unpack(pieces(halves, 7), tmp_path).files == 1
    assert written(tmp_path) == {"a.py": b"1"}


def test_an_empty_archive_is_fine(tmp_path):
    assert unpack(pieces(archive([])), tmp_path) == Unpacked(files=0, oversized=())


@pytest.mark.parametrize("cut", [30, 700, -10])
def test_a_broken_archive(tmp_path, cut):
    noise = random.Random(1).randbytes(3000)  # does not compress
    whole = archive(files({"pkg/a.py": noise}))

    with pytest.raises(NoMap) as caught:
        unpack(pieces(whole[:cut], 100), tmp_path)

    assert caught.value.case == "failed"


@pytest.mark.parametrize(
    "data", [b"", b"not a gzip at all" * 20, gzip.compress(b"not a tar" * 100)]
)
def test_not_an_archive(tmp_path, data):
    with pytest.raises(NoMap) as caught:
        unpack(pieces(data), tmp_path)

    assert caught.value.case == "failed"


def test_garbage_after_the_archive(tmp_path):
    whole = archive(files({"a.py": b"1"})) + b"\x00" * 20

    with pytest.raises(NoMap) as caught:
        unpack(pieces(whole), tmp_path)

    assert caught.value.case == "failed"


def test_what_the_archive_hides_in_a_failure_stays_out_of_it(tmp_path):
    members = [(file_info(TOP + "pkg.py", 1), b"1"), (file_info(TOP + "pkg.py/s3cret.py", 1), b"1")]

    with pytest.raises(NoMap) as caught:
        unpack(pieces(archive(members)), tmp_path)

    assert caught.value.__suppress_context__ and caught.value.__cause__ is None
    assert "s3cret" not in str(caught.value)


def test_a_header_that_asks_for_a_huge_buffer_is_refused(tmp_path):
    # tarfile reads a pax or GNU long-name header whole, however big it says it is.
    for kind in (tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME):
        info = tarfile.TarInfo("x")
        info.type = kind
        info.size = 1_500_000_000
        header = info.tobuf(tarfile.GNU_FORMAT)

        with pytest.raises(NoMap) as caught:
            unpack(pieces(gzip.compress(header + bytes(2000))), tmp_path)

        assert caught.value.case == "failed"


def test_sparse_members_are_refused(tmp_path):
    info = tarfile.TarInfo(TOP + "p/a.py")
    info.type = tarfile.GNUTYPE_SPARSE
    header = info.tobuf(tarfile.GNU_FORMAT)

    with pytest.raises(NoMap) as caught:
        unpack(pieces(gzip.compress(header + bytes(2000))), tmp_path)

    assert caught.value.case == "failed"


def test_a_name_the_file_system_refuses_is_a_failure(tmp_path):
    long_part = "n" * 300 + ".py"
    for members in (
        [(file_info(f"{TOP}{long_part}", 1), b"1")],
        [(file_info(TOP + "pkg.py", 1), b"1"), (file_info(TOP + "pkg.py/a.py", 1), b"1")],
    ):
        with pytest.raises(NoMap) as caught:
            unpack(pieces(archive(members)), tmp_path)

        assert caught.value.case == "failed"


def test_many_members_do_not_pile_up_in_memory(tmp_path):
    members = [(file_info(f"{TOP}docs/{n}.txt", 0), b"") for n in range(300)]
    members += files({"a.py": b"1"})

    assert unpack(pieces(archive(members)), tmp_path).files == 1


def test_a_chunk_is_expanded_in_small_steps():
    from archview_hosted.unpack import _Inflater

    reader = _Inflater(iter([zlib.compress(bytes(5_000_000), wbits=31)]), 10_000_000)

    assert len(reader.read(10)) == 10
    assert len(reader._buffer) <= 70_000


@pytest.mark.parametrize("style", [tarfile.PAX_FORMAT, tarfile.GNU_FORMAT])
def test_long_names_are_read(tmp_path, style):
    name = "/".join(["d" * 40] * 5) + "/mod.py"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=style) as tar:
        tar.addfile(file_info(TOP + name, 1), io.BytesIO(b"1"))

    unpack(pieces(gzip.compress(buffer.getvalue())), tmp_path)

    assert list(written(tmp_path)) == [name]


def test_a_link_already_in_the_folder_cannot_lead_out_of_it(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    into = tmp_path / "into"
    into.mkdir()
    (into / "pkg").symlink_to(outside)

    result = unpack(pieces(archive(files({"pkg/a.py": b"1"}))), into)

    assert list(outside.iterdir()) == []
    assert result.files == 1
