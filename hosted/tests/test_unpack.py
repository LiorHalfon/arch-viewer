import contextlib
import gzip
import io
import logging
import random
import re
import tarfile
import tracemalloc
import zlib
from pathlib import Path

import pytest

from archview_hosted.outcomes import NoMap
from archview_hosted.unpack import DEFAULT_LIMITS, Limits, Unpacked, unpack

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


def test_the_limits_fit_the_largest_repos_the_trial_drew():
    # airflow: 8,196 files and 80 MB of Python; transformers: 86 MB.
    wanted = Limits(files=10_000, total=100_000_000, each=2_000_000, expanded=2_000_000_000)
    assert wanted == DEFAULT_LIMITS


def test_too_many_files(tmp_path):
    members = [(file_info(f"{TOP}p/{n}.py", 1), b"1") for n in range(3)]

    with pytest.raises(NoMap) as caught:
        unpack(pieces(archive(members)), tmp_path, Limits(files=2))

    assert (caught.value.case, caught.value.files, caught.value.limit) == ("too_large", 3, "files")


def test_too_many_bytes_in_all(tmp_path):
    members = [(file_info(f"{TOP}p/{n}.py", 6), b"x" * 6) for n in range(3)]

    with pytest.raises(NoMap) as caught:
        unpack(pieces(archive(members)), tmp_path, Limits(total=15))

    assert (caught.value.case, caught.value.limit) == ("too_large", "total")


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

    assert (caught.value.case, caught.value.limit) == ("too_large", "expanded")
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


def header(name: str, kind: bytes, size: int) -> bytes:
    """One raw header block; GNU format, so a size can be a number of any length."""
    info = tarfile.TarInfo(name)
    info.type = kind
    info.size = size
    return info.tobuf(tarfile.GNU_FORMAT, "utf-8", "surrogateescape")


def padded(data: bytes) -> bytes:
    return data + bytes(-len(data) % 512)


def record(key: str, value: str) -> bytes:
    """One pax record: its length counts its own digits."""
    body = f" {key}={value}\n".encode()
    length = len(body) + 1
    while len(str(length)) + len(body) != length:
        length = len(str(length)) + len(body)
    return f"{length}".encode() + body


def extended(kind: bytes, data: bytes) -> bytes:
    return header("pax", kind, len(data)) + padded(data)


def raw_archive(*parts: bytes, end: bool = True) -> bytes:
    return gzip.compress(b"".join(parts) + (bytes(1024) if end else b""))


def peak_memory(run) -> int:
    tracemalloc.start()
    with contextlib.suppress(NoMap):
        run()
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return peak


def test_a_lying_size_ends_where_the_input_ends(tmp_path):
    # 73 bytes of gzip that claim a 2**80 byte file.
    data = raw_archive(header(TOP + "notes.txt", tarfile.REGTYPE, 2**80))

    with pytest.raises(NoMap) as caught:
        unpack(pieces(data), tmp_path)

    assert caught.value.case == "failed"


def test_a_lying_size_is_stopped_by_the_expanded_limit(tmp_path):
    data = gzip.compress(header(TOP + "notes.txt", tarfile.REGTYPE, 2**80) + bytes(5_000_000))

    with pytest.raises(NoMap) as caught:
        unpack(pieces(data), tmp_path, Limits(expanded=1_000_000))

    assert (caught.value.case, caught.value.limit) == ("too_large", "expanded")


def test_a_pax_header_over_the_limit_is_refused(tmp_path):
    for kind in (tarfile.XHDTYPE, tarfile.GNUTYPE_LONGNAME):
        data = gzip.compress(header("x", kind, 1_500_000_000) + bytes(2000))

        with pytest.raises(NoMap) as caught:
            unpack(pieces(data), tmp_path)

        assert caught.value.case == "failed"


def test_a_pax_header_that_changes_the_size_or_the_layout_is_refused(tmp_path):
    # The data that follows would not be what the header says, so nothing after it is read.
    for key, value in (("size", "5"), ("GNU.sparse.major", "1"), ("GNU.sparse.map", "0,1")):
        data = raw_archive(
            extended(tarfile.XHDTYPE, record(key, value)),
            header(TOP + "p/a.py", tarfile.REGTYPE, 3),
            padded(b"abc"),
        )

        with pytest.raises(NoMap) as caught:
            unpack(pieces(data), tmp_path)

        assert caught.value.case == "failed"


@pytest.mark.parametrize(
    "bad", [b"abc", b"5 x\n", b"99 path=a\n", b"7 path=a", b"3 a=b\n", b"6 abc\n"]
)
def test_a_pax_header_that_is_not_made_of_records_is_refused(tmp_path, bad):
    data = raw_archive(extended(tarfile.XHDTYPE, bad))

    with pytest.raises(NoMap) as caught:
        unpack(pieces(data), tmp_path)

    assert caught.value.case == "failed"


def test_a_pax_path_names_the_next_member_only(tmp_path):
    data = raw_archive(
        extended(tarfile.XHDTYPE, record("path", TOP + "long/name.py") + record("mtime", "1")),
        header("short", tarfile.REGTYPE, 1),
        padded(b"1"),
        header(TOP + "other.py", tarfile.REGTYPE, 1),
        padded(b"2"),
    )

    unpack(pieces(data), tmp_path)

    assert written(tmp_path) == {"long/name.py": b"1", "other.py": b"2"}


def test_a_gnu_long_name_names_the_next_member(tmp_path):
    name = TOP + "d/" * 80 + "mod.py"
    data = raw_archive(
        extended(tarfile.GNUTYPE_LONGNAME, name.encode() + b"\0"),
        header("cut", tarfile.REGTYPE, 1),
        padded(b"1"),
    )

    unpack(pieces(data), tmp_path)

    assert list(written(tmp_path)) == ["d/" * 80 + "mod.py"]


def test_an_old_gnu_sparse_member_fails_the_archive(tmp_path):
    # Its extension blocks are not in its size, so what follows would be read as headers.
    data = raw_archive(
        header(TOP + "a.py", tarfile.REGTYPE, 1),
        padded(b"1"),
        header(TOP + "p/sparse.py", tarfile.GNUTYPE_SPARSE, 600),
        bytes(1024),
        header(TOP + "z.py", tarfile.REGTYPE, 1),
        padded(b"1"),
    )

    with pytest.raises(NoMap) as caught:
        unpack(pieces(data), tmp_path)

    assert caught.value.case == "failed"


def negative(block: bytes, how: str) -> bytes:
    """The header with a negative size field, and its checksum made right again."""
    field = b"\xff" * 12 if how == "byte" else b"-1\0".ljust(12, b"\0")
    out = bytearray(block)
    out[124:136] = field
    out[148:156] = b"        "
    out[148:156] = b"%06o\0 " % sum(out)
    return bytes(out)


@pytest.mark.parametrize("how", ["byte", "text"])
@pytest.mark.parametrize(
    ("name", "kind"),
    [
        (TOP + "a.py", tarfile.REGTYPE),
        (TOP + "notes.txt", tarfile.REGTYPE),
        ("long", tarfile.GNUTYPE_LONGNAME),
        ("pax", tarfile.XHDTYPE),
    ],
)
def test_a_negative_size_fails_the_archive(tmp_path, how, name, kind):
    data = raw_archive(
        negative(header(name, kind, 0), how),
        header(TOP + "p/z.py", tarfile.REGTYPE, 1),
        padded(b"1"),
    )

    with pytest.raises(NoMap) as caught:
        unpack(pieces(data), tmp_path)

    assert caught.value.case == "failed"


def test_a_negative_size_cannot_buy_room_under_the_total(tmp_path):
    big = [header(f"{TOP}p/{n}.py", tarfile.REGTYPE, 600) + padded(bytes(600)) for n in range(3)]
    data = raw_archive(negative(header(TOP + "a.py", tarfile.REGTYPE, 0), "text"), *big)

    with pytest.raises(NoMap):
        unpack(pieces(data), tmp_path, Limits(total=1000))

    assert written(tmp_path) == {}


def test_the_reader_is_safe_on_a_negative_size_by_itself():
    from archview_hosted.unpack import _Inflater

    reader = _Inflater(iter([gzip.compress(b"abc")]), 1000)

    with pytest.raises(NoMap):
        reader.read_exact(-1)
    with pytest.raises(NoMap):
        reader.skip(-1)


def test_what_is_not_kept_does_not_count(tmp_path):
    members = [(file_info(f"{TOP}docs/{n}.md", 1), b"1") for n in range(5)]
    members += [(file_info(TOP + "../x.py", 1), b"1"), (file_info(TOP + "a.py", 1), b"1")]

    assert unpack(pieces(archive(members)), tmp_path, Limits(files=1)).files == 1


def test_a_name_part_that_is_not_printable_is_skipped(tmp_path):
    names = ["pkg/a\u202eyp.py", "pkg/\u200bz.py", "pkg/ok.py"]
    members = [(file_info(TOP + name, 1), b"1") for name in names]

    unpack(pieces(archive(members)), tmp_path)

    assert list(written(tmp_path)) == ["pkg/ok.py"]


def test_a_very_long_path_is_skipped(tmp_path):
    members = [(file_info(TOP + "d/" * 600 + "a.py", 1), b"1")]

    assert unpack(pieces(archive(members)), tmp_path).files == 0


def test_folders_are_limited_before_they_are_made(tmp_path):
    members = [(file_info(f"{TOP}{n}/" + "d/" * 400 + "a.py", 1), b"1") for n in range(20)]

    with pytest.raises(NoMap) as caught:
        unpack(pieces(archive(members)), tmp_path, Limits(files=100))

    assert (caught.value.case, caught.value.limit) == ("too_large", "folders")
    assert [p for p in tmp_path.rglob("*")] == []


def test_folders_shared_by_files_count_once(tmp_path):
    members = [(file_info(f"{TOP}a/b/{n}.py", 1), b"1") for n in range(4)]

    assert unpack(pieces(archive(members)), tmp_path, Limits(files=6)).files == 4


@pytest.mark.parametrize(("size", "body"), [(327_680, 320_000), (655_360, 650_000)])
def test_an_archive_that_ends_on_a_full_step_is_read(tmp_path, size, body):
    # A tar is a multiple of 10,240 bytes, so some end exactly on the 64 KiB steps.
    tar = make_tar([(file_info(TOP + "a.py", body), bytes(body))])
    assert len(tar) == size

    assert unpack([gzip.compress(tar)], tmp_path).files == 1


def test_a_tar_cut_inside_a_file_is_a_failure_even_if_the_gzip_is_whole(tmp_path):
    tar = make_tar(files({"a.py": b"x" * 3000}))

    with pytest.raises(NoMap) as caught:
        unpack(pieces(gzip.compress(tar[:1000])), tmp_path)

    assert caught.value.case == "failed"


def test_an_empty_chunk_at_the_end_is_fine(tmp_path):
    data = archive(files({"a.py": b"1"}))

    assert unpack([data, b""], tmp_path).files == 1
    assert unpack([b"", data[:50], b"", data[50:], b""], tmp_path).files == 1


def test_memory_stays_small_for_global_headers(tmp_path):
    big = extended(tarfile.XGLTYPE, record("comment", "a" * 60_000))
    data = raw_archive(*[big] * 300, header(TOP + "a.py", tarfile.REGTYPE, 1), padded(b"1"))

    peak = peak_memory(lambda: unpack(pieces(data), tmp_path))

    assert peak < 3_000_000
    assert list(written(tmp_path)) == ["a.py"]


def test_memory_stays_small_for_a_chain_of_pax_headers(tmp_path):
    big = extended(tarfile.XHDTYPE, record("comment", "a" * 60_000))
    data = raw_archive(*[big] * 300, header(TOP + "a.py", tarfile.REGTYPE, 1), padded(b"1"))

    peak = peak_memory(lambda: unpack(pieces(data), tmp_path))

    assert peak < 3_000_000
    assert list(written(tmp_path)) == ["a.py"]


def test_memory_stays_small_for_pax_sparse(tmp_path):
    sparse = extended(
        tarfile.XHDTYPE, record("GNU.sparse.major", "1") + record("GNU.sparse.minor", "0")
    )
    data = raw_archive(
        sparse, header(TOP + "a.py", tarfile.REGTYPE, 20_000_000), bytes(20_000_000), end=False
    )

    peak = peak_memory(lambda: unpack(pieces(data), tmp_path))

    assert peak < 3_000_000


def test_memory_stays_small_for_a_long_run_of_skipped_members(tmp_path):
    members = [(file_info(f"{TOP}d/{n}.txt", 100_000), bytes(100_000)) for n in range(100)]
    data = archive(members)

    assert peak_memory(lambda: unpack(pieces(data), tmp_path)) < 3_000_000


def test_a_real_failure_of_the_source_is_not_hidden(tmp_path):
    def chunks():
        yield archive(files({"a.py": b"1"}))[:20]
        raise ConnectionError("the download dropped")

    with pytest.raises(ConnectionError):
        unpack(chunks(), tmp_path)


def test_a_failed_write_is_logged_without_the_name(tmp_path, caplog):
    members = [(file_info(TOP + "pkg.py", 1), b"1"), (file_info(TOP + "pkg.py/s3cret.py", 1), b"1")]

    with caplog.at_level(logging.WARNING), pytest.raises(NoMap):
        unpack(pieces(archive(members)), tmp_path)

    assert re.search(r"write failed: \w+Error, errno \d+", caplog.text)
    assert "s3cret" not in caplog.text
    assert str(tmp_path) not in caplog.text


def test_headers_made_of_noise_fail_cleanly(tmp_path):
    rng = random.Random(7)
    into = tmp_path / "into"
    outcomes = set()
    for _ in range(300):
        block = bytearray(rng.randbytes(512))
        block[148:156] = b"        "
        block[148:156] = b"%06o\0 " % sum(block)  # a valid checksum, so the rest is read
        try:  # any exception but NoMap is a failure of the test
            unpack(pieces(gzip.compress(bytes(block) + rng.randbytes(2000))), into)
        except NoMap as error:
            outcomes.add(error.case)

    assert outcomes <= {"failed", "too_large"}
    assert [p.name for p in tmp_path.iterdir()] in ([], ["into"])  # nothing written beside it


def test_a_path_over_100_characters_in_ustar_and_pax(tmp_path):
    long_ustar = "/".join(["u" * 30] * 4) + "/mod.py"  # 126 characters: the prefix field
    long_pax = "/".join(["p" * 60] * 5) + "/mod.py"  # no split fits: a pax header
    for name, style in ((long_ustar, tarfile.USTAR_FORMAT), (long_pax, tarfile.PAX_FORMAT)):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w", format=style) as tar:
            tar.addfile(file_info(TOP + name, 1), io.BytesIO(b"1"))
        into = tmp_path / name[:3]

        unpack(pieces(gzip.compress(buffer.getvalue())), into)

        assert list(written(into)) == [name]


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
    assert result.files == 0
