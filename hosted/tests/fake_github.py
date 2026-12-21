"""A small local stand-in for GitHub: the repo answers github.py asks for and the archive.

Test code only. It binds 127.0.0.1 on a free port and serves one repo's files."""

import io
import json
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import TracebackType

SHA = "c" * 40


def tarball(files: dict[str, str], top: str) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, text in files.items():
            data = text.encode()
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


class FakeGitHub:
    """Serves `files` as the repo `full_name`, on both the API and the archive address."""

    def __init__(self, full_name: str, files: dict[str, str], commit: str = SHA):
        self.full_name = full_name
        self.files = files
        self.commit = commit
        self.requests: list[str] = []
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def __enter__(self) -> "FakeGitHub":
        self._thread.start()
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()

    def answer(self, path: str) -> tuple[int, str, bytes]:
        """The status, content type and body for one path."""
        self.requests.append(path)
        name = self.full_name
        if path == f"/repos/{name}":
            facts = {
                "full_name": name,
                "default_branch": "main",
                "private": False,
                "language": "Python",
            }
            return 200, "application/json", json.dumps(facts).encode()
        if path == f"/repos/{name}/commits/main":
            return 200, "text/plain", self.commit.encode()
        if path == f"/{name}/tar.gz/{self.commit}":
            data = tarball(self.files, f"{name.split('/')[1]}-{self.commit}")
            return 200, "application/gzip", data
        return 404, "text/plain", b"not found"

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                status, kind, body = fake.answer(self.path)
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:
                pass

        return Handler
