"""Fail-closed scanner for public repository and release material.

The scanner is deliberately offline. It reports file and category only and never
prints matched content. Unknown formats, unsafe archive members and unreadable
inputs are blocking findings.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import re
import stat
import subprocess
import tarfile
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path

SCANNER_REVISION = "privacy-001"
MAX_ARCHIVE_MEMBERS = 10_000
MAX_ARCHIVE_MEMBER_BYTES = 2 * 1024 * 1024 * 1024
MAX_ARCHIVE_EXPANDED_BYTES = 4 * 1024 * 1024 * 1024
MAX_TEXT_BYTES = 32 * 1024 * 1024

SUPPORTED_TEXT = frozenset(
    {
        ".txt",
        ".md",
        ".rst",
        ".py",
        ".sh",
        ".bash",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".ipynb",
        ".html",
        ".css",
        ".js",
        ".ts",
    }
)
SUPPORTED_ARCHIVES = frozenset({".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz"})
SUPPORTED_IMAGES = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
)
SUPPORTED_MANIFESTS = frozenset({".lock", ".csv", ".sha256", ".manifest"})

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "credential",
        re.compile(
            r"(?i)(?:hf|ghp|sk)[_-][A-Za-z0-9_-]{12,}|[\"']?(?:hf[_-]?token|api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)[\"']?\s*[:=]"
        ),
    ),
    (
        "credential",
        re.compile(
            r"(?i)\[(?:[A-Za-z0-9_-]+)\][^\n]*?(?:token|secret|oauth|client_secret)"
        ),
    ),
    (
        "account",
        re.compile(
            r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
        ),
    ),
    (
        "private_path",
        re.compile(r"(?:^|[\s\"'])/(?:home|Users|mnt|media|run/user)/[^\s\"']+"),
    ),
    (
        "private_url",
        re.compile(
            r"(?i)https?://(?:127\.0\.0\.1|localhost|192\.168\.|10\.|172\.(?:1[6-9]|2\d|3[01])\.)[^\s\"']+"
        ),
    ),
    (
        "drive_identifier",
        re.compile(
            r"(?i)[\"']?(?:drive[_ -]?id|fileId|shared[_ -]?drive)[\"']?\s*[:=]\s*[\"']?[A-Za-z0-9_-]{10,}"
        ),
    ),
    (
        "session_link",
        re.compile(r"(?i)(?:colab|tunnel|session)[^\n]{0,80}(?:token|key|https?://)"),
    ),
)


@dataclass(frozen=True)
class Finding:
    relative_path: str
    category: str
    severity: str = "block"
    redacted_locator: str = "file"


def _safe_rel(path: Path, root: Path) -> str:
    try:
        name = path.relative_to(root).as_posix()
    except ValueError:
        name = path.name
    if any(pattern.search(name) for _, pattern in PATTERNS):
        return "redacted-" + hashlib.sha256(name.encode()).hexdigest()[:16]
    return name


def _finding(
    path: Path,
    root: Path,
    category: str,
    locator: str = "file",
    severity: str = "block",
) -> Finding:
    safe_locator = (
        "file"
        if locator == "file"
        else hashlib.sha256(locator.encode()).hexdigest()[:16]
    )
    return Finding(_safe_rel(path, root), category, severity, safe_locator)


def _scan_text(path: Path, root: Path, data: bytes) -> list[Finding]:
    if len(data) > MAX_TEXT_BYTES:
        return [_finding(path, root, "oversized_text", severity="hold")]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return [_finding(path, root, "non_utf8_text", severity="hold")]
    findings: list[Finding] = []
    for category, pattern in PATTERNS:
        match = pattern.search(text)
        if match:
            line = text.count("\n", 0, match.start()) + 1
            findings.append(_finding(path, root, category, f"line-{line}"))
    return findings


def _scan_image(path: Path, root: Path, stream=None) -> list[Finding]:
    try:
        from PIL import Image

        with Image.open(stream if stream is not None else path) as image:
            metadata = image.getexif()
            extra = dict(image.info)
            if metadata or extra or getattr(image, "applist", None):
                return [_finding(path, root, "image_metadata", "metadata")]
    except (ImportError, OSError, ValueError, TypeError, SyntaxError):
        return [_finding(path, root, "unreadable_image", severity="hold")]
    return []


def _member_safe(name: str) -> bool:
    p = Path(name)
    return not p.is_absolute() and ".." not in p.parts and "\\" not in name


def _scan_notebook(path: Path, root: Path, data: bytes) -> list[Finding]:
    try:
        notebook = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError, TypeError):
        return [_finding(path, root, "invalid_notebook", severity="hold")]
    findings = _scan_text(path, root, data)
    if not isinstance(notebook, dict) or not isinstance(notebook.get("cells"), list):
        return findings + [_finding(path, root, "invalid_notebook", severity="hold")]
    for cell in [*notebook["cells"], {"metadata": notebook.get("metadata", {})}]:
        if not isinstance(cell, dict):
            return findings + [
                _finding(path, root, "invalid_notebook", severity="hold")
            ]
        # Notebook multiline strings use lists whose fragments concatenate.
        pending = [cell]
        while pending:
            value = pending.pop()
            if isinstance(value, dict):
                pending.extend(value.values())
                if any(k.startswith("image/") and k != "image/svg+xml" for k in value):
                    findings.append(
                        _finding(path, root, "embedded_image", severity="hold")
                    )
            elif isinstance(value, list):
                if all(isinstance(v, str) for v in value):
                    pending.append("".join(value))
                else:
                    pending.extend(value)
            elif isinstance(value, str):
                findings.extend(
                    _scan_text(path, root, value.encode(errors="surrogatepass"))
                )
        attachments = cell.get("attachments", {})
        if not isinstance(attachments, dict):
            return findings + [
                _finding(path, root, "invalid_notebook_attachment", severity="hold")
            ]
        for name, values in attachments.items():
            if not isinstance(values, dict):
                return findings + [
                    _finding(
                        path, root, "invalid_notebook_attachment", str(name), "hold"
                    )
                ]
            for encoding, encoded in values.items():
                if encoding not in {
                    "image/png",
                    "image/jpeg",
                    "image/gif",
                    "image/webp",
                    "image/svg+xml",
                } or not isinstance(encoded, str):
                    return findings + [
                        _finding(
                            path,
                            root,
                            "unknown_notebook_encoding",
                            str(encoding),
                            "hold",
                        )
                    ]
                try:
                    decoded = base64.b64decode("".join(encoded.split()), validate=True)
                except (ValueError, base64.binascii.Error):
                    return findings + [
                        _finding(
                            path, root, "invalid_notebook_encoding", str(name), "hold"
                        )
                    ]
                if len(decoded) > MAX_TEXT_BYTES:
                    findings.append(
                        _finding(
                            path,
                            root,
                            "oversized_notebook_attachment",
                            str(name),
                            "hold",
                        )
                    )
                elif encoding == "image/svg+xml":
                    findings.extend(_scan_text(path, root, decoded))
                else:
                    findings.append(
                        _finding(
                            path, root, "notebook_image_attachment", str(name), "hold"
                        )
                    )
    return findings


def _scan_archive_bytes(
    path: Path, root: Path, raw: bytes, suffix: str, budget: list[int], depth: int
) -> list[Finding]:
    findings: list[Finding] = []
    if depth > 4:
        return [_finding(path, root, "archive_depth_limit", severity="hold")]
    if len(raw) > MAX_ARCHIVE_MEMBER_BYTES:
        return [_finding(path, root, "oversized_archive_member")]
    budget[0] += len(raw)
    if budget[0] > MAX_ARCHIVE_EXPANDED_BYTES:
        return [_finding(path, root, "archive_expansion_limit")]
    try:
        if suffix == ".zip":
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                members = archive.infolist()
                if len(members) > MAX_ARCHIVE_MEMBERS:
                    return [_finding(path, root, "archive_member_limit")]
                expanded = 0
                for member in members:
                    mode = (member.external_attr >> 16) & 0o170000
                    if not _member_safe(member.filename) or mode not in (
                        0,
                        stat.S_IFDIR,
                        stat.S_IFREG,
                    ):
                        findings.append(
                            _finding(
                                path, root, "unsafe_archive_member", member.filename
                            )
                        )
                        continue
                    if member.file_size > MAX_ARCHIVE_MEMBER_BYTES:
                        findings.append(
                            _finding(
                                path, root, "oversized_archive_member", member.filename
                            )
                        )
                        continue
                    expanded += member.file_size
                    budget[0] += member.file_size
                    if budget[0] > MAX_ARCHIVE_EXPANDED_BYTES:
                        findings.append(_finding(path, root, "archive_expansion_limit"))
                        break
                    if member.is_dir():
                        continue
                    suffix = Path(member.filename).suffix.lower()
                    if suffix in SUPPORTED_TEXT | SUPPORTED_MANIFESTS:
                        content = archive.read(member)
                        findings.extend(
                            _scan_notebook(path, root, content)
                            if suffix == ".ipynb"
                            else _scan_text(path, root, content)
                        )
                    elif suffix in SUPPORTED_ARCHIVES:
                        findings.extend(
                            _scan_archive_bytes(
                                path,
                                root,
                                archive.read(member),
                                suffix,
                                budget,
                                depth + 1,
                            )
                        )
                    elif suffix in SUPPORTED_IMAGES:
                        findings.append(
                            _finding(
                                path,
                                root,
                                "image_metadata_member",
                                member.filename,
                                "hold",
                            )
                        )
                    else:
                        findings.append(
                            _finding(
                                path,
                                root,
                                "unknown_archive_member",
                                member.filename,
                                "hold",
                            )
                        )
        else:
            with tarfile.open(path) as archive:
                expanded = 0
                for number, member in enumerate(archive, 1):
                    if number > MAX_ARCHIVE_MEMBERS:
                        return [_finding(path, root, "archive_member_limit")]
                    if (
                        not _member_safe(member.name)
                        or member.issym()
                        or member.islnk()
                        or not (member.isfile() or member.isdir())
                    ):
                        findings.append(
                            _finding(path, root, "unsafe_archive_member", member.name)
                        )
                        continue
                    if member.size > MAX_ARCHIVE_MEMBER_BYTES:
                        findings.append(
                            _finding(
                                path, root, "oversized_archive_member", member.name
                            )
                        )
                        continue
                    expanded += member.size
                    budget[0] += member.size
                    if budget[0] > MAX_ARCHIVE_EXPANDED_BYTES:
                        findings.append(_finding(path, root, "archive_expansion_limit"))
                        break
                    suffix = Path(member.name).suffix.lower()
                    if (
                        member.isfile()
                        and suffix
                        in SUPPORTED_TEXT | SUPPORTED_MANIFESTS | SUPPORTED_ARCHIVES
                    ):
                        handle = archive.extractfile(member)
                        if handle:
                            if suffix in SUPPORTED_ARCHIVES:
                                findings.extend(
                                    _scan_archive_bytes(
                                        path,
                                        root,
                                        handle.read(),
                                        suffix,
                                        budget,
                                        depth + 1,
                                    )
                                )
                            else:
                                reader = (
                                    _scan_notebook if suffix == ".ipynb" else _scan_text
                                )
                                findings.extend(
                                    reader(path, root, handle.read(MAX_TEXT_BYTES + 1))
                                )
                    elif member.isfile():
                        findings.append(
                            _finding(
                                path,
                                root,
                                "unknown_archive_member",
                                member.name,
                                "hold",
                            )
                        )
    except (
        OSError,
        RuntimeError,
        ValueError,
        EOFError,
        tarfile.TarError,
        zipfile.BadZipFile,
    ):
        findings.append(_finding(path, root, "unreadable_archive", severity="hold"))
    return findings


def _scan_archive(path: Path, root: Path) -> list[Finding]:
    try:
        return _scan_archive_bytes(
            path, root, path.read_bytes(), path.suffix.lower(), [0], 0
        )
    except OSError:
        return [_finding(path, root, "unreadable_archive", severity="hold")]


def scan_file(path: Path, root: Path) -> list[Finding]:
    if path.is_symlink():
        return [_finding(path, root, "symlink", severity="block")]
    if not path.is_file():
        return [_finding(path, root, "unsupported_type", severity="hold")]
    suffix = path.suffix.lower()
    try:
        if suffix in SUPPORTED_ARCHIVES:
            return _scan_archive(path, root)
        if suffix in SUPPORTED_IMAGES:
            return _scan_image(path, root)
        if suffix == ".ipynb":
            return _scan_notebook(path, root, path.read_bytes())
        if suffix in SUPPORTED_TEXT or suffix in SUPPORTED_MANIFESTS:
            return _scan_text(path, root, path.read_bytes())
    except OSError:
        return [_finding(path, root, "unreadable_file", severity="hold")]
    return [_finding(path, root, "unknown_type", severity="hold")]


def scan_scope(
    root: str | Path, paths: list[str | Path] | None = None
) -> dict[str, object]:
    base = Path(root).resolve()
    selected = [
        Path(p) if Path(p).is_absolute() else base / p for p in (paths or [base])
    ]
    files: list[Path] = []
    for selected_path in selected:
        try:
            selected_path.resolve().relative_to(base)
        except ValueError:
            finding = _finding(selected_path, base, "outside_scope")
            return {
                "scanner_revision": SCANNER_REVISION,
                "scope_digest": hashlib.sha256(b"outside-scope").hexdigest(),
                "status": "blocked",
                "findings": [asdict(finding)],
            }
        if selected_path.is_symlink():
            files.append(selected_path)
        elif selected_path.is_dir():
            files.extend(
                p for p in selected_path.rglob("*") if p.is_file() or p.is_symlink()
            )
        else:
            files.append(selected_path)
    findings: list[Finding] = []
    for path in sorted(set(files), key=lambda p: str(p)):
        findings.extend(_scan_text(path, base, path.relative_to(base).as_posix().encode()))
        findings.extend(scan_file(path, base))
    scope_parts = []
    for path in sorted(set(files), key=str):
        try:
            if path.is_symlink() or not path.is_file():
                scope_parts.append(f"{path.name}:unsupported")
                continue
            scope_parts.append(
                f"{_safe_rel(path, base)}:{path.stat().st_size}:{hashlib.sha256(path.read_bytes()).hexdigest()}"
            )
        except OSError:
            findings.append(_finding(path, base, "unreadable_file", severity="hold"))
            scope_parts.append(f"{_safe_rel(path, base)}:unreadable")
    payload = {
        "scanner_revision": SCANNER_REVISION,
        "scope_digest": hashlib.sha256(
            (SCANNER_REVISION + "\n" + "\n".join(scope_parts)).encode()
        ).hexdigest(),
        "status": "blocked"
        if any(f.severity == "block" for f in findings)
        else ("held" if findings else "passed"),
        "findings": [asdict(f) for f in findings],
    }
    return payload


def _git_scan(base: Path, revisions: list[str] | None, *, index=False, outgoing=None):
    """Inspect immutable blob bytes, including tracked files ignored on disk."""
    findings = []
    manifest = []

    def git(*args):
        result = subprocess.run(
            ["git", "-C", str(base), *args], check=True, capture_output=True
        )
        if result.returncode:
            raise OSError("git inspection failed")
        return result.stdout

    try:
        if index:
            revisions = ["index"]
        elif revisions is None:
            revisions = (
                (
                    git("rev-list", "--end-of-options", *outgoing)
                    if outgoing
                    else git("rev-list", "--all")
                )
                .decode()
                .splitlines()
            )
        seen = set()
        for revision in sorted(set(revisions)):
            if index:
                listing = git("ls-files", "--stage", "-z")
            else:
                listing = git("ls-tree", "-r", "-z", revision)
            for entry in listing.split(b"\0"):
                if not entry:
                    continue
                header, name = entry.decode().split("\t", 1)
                mode, second, third = header.split()
                blob = second if index else third
                manifest.append([revision, mode, name, blob])
                path = base / name
                findings.extend(_scan_text(path, base, name.encode()))
                if mode not in {"100644", "100755"} or (index and third != "0"):
                    findings.append(
                        _finding(path, base, "unsupported_git_entry", severity="hold")
                    )
                    continue
                if (name, blob) in seen:
                    continue
                seen.add((name, blob))
                suffix = path.suffix.lower()
                if suffix in SUPPORTED_TEXT | SUPPORTED_MANIFESTS:
                    reader = _scan_notebook if suffix == ".ipynb" else _scan_text
                    findings.extend(reader(path, base, git("cat-file", "blob", blob)))
                elif suffix in SUPPORTED_ARCHIVES:
                    findings.extend(
                        _scan_archive_bytes(
                            path, base, git("cat-file", "blob", blob), suffix, [0], 0
                        )
                    )
                elif suffix in SUPPORTED_IMAGES:
                    findings.extend(
                        _scan_image(
                            path, base, io.BytesIO(git("cat-file", "blob", blob))
                        )
                    )
                else:
                    findings.append(
                        _finding(path, base, "unknown_type", severity="hold")
                    )
    except (OSError, ValueError, subprocess.SubprocessError, RecursionError):
        findings.append(_finding(base, base, "git_inspection_failed", severity="hold"))
    return {
        "scanner_revision": SCANNER_REVISION,
        "scope_digest": hashlib.sha256(
            json.dumps([SCANNER_REVISION, sorted(manifest)]).encode()
        ).hexdigest(),
        "status": "blocked"
        if any(f.severity == "block" for f in findings)
        else ("held" if findings else "passed"),
        "findings": [asdict(f) for f in findings],
    }


def scan_git_history(
    repo: str | Path, revisions: list[str] | None = None
) -> dict[str, object]:
    return _git_scan(Path(repo).resolve(), revisions)


def scan_publication(
    root: str | Path,
    *,
    staged_paths: list[str | Path] | None = None,
    release_paths: list[str | Path] | None = None,
    include_history: bool = True,
    outgoing: list[str] | None = None,
) -> dict[str, object]:
    """Scan source, staged paths, release members and local Git history.

    All inputs are explicit local paths. The function never contacts a remote,
    mutates the source tree or includes matched private values in its result.
    """
    base = Path(root).resolve()
    if (base / ".git").exists():
        results = [_git_scan(base, None, index=True)]
        if staged_paths:
            results.append(scan_scope(base, staged_paths))
    else:
        results = [scan_scope(base, staged_paths)]
    if release_paths:
        results.append(scan_scope(base, release_paths))
    if outgoing:
        results.append(_git_scan(base, None, outgoing=outgoing))
    if include_history:
        results.append(scan_git_history(base))
    findings: list[dict[str, object]] = []
    seen: set[tuple[object, ...]] = set()
    for result in results:
        for finding in result["findings"]:
            key = tuple(sorted(finding.items()))
            if key not in seen:
                seen.add(key)
                findings.append(finding)
    status = (
        "blocked"
        if any(row["severity"] == "block" for row in findings)
        else ("held" if findings else "passed")
    )
    scope_digest = hashlib.sha256(
        (
            SCANNER_REVISION
            + "\n"
            + "\n".join([row["scope_digest"] for row in results])
        ).encode()
    ).hexdigest()
    return {
        "scanner_revision": SCANNER_REVISION,
        "scope_digest": scope_digest,
        "status": status,
        "findings": findings,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--git-history", action="store_true")
    parser.add_argument("--publication", action="store_true")
    parser.add_argument("--release", action="append", type=Path)
    parser.add_argument(
        "--outgoing", action="append", help="Additional local commit or range"
    )
    args = parser.parse_args()
    if args.publication or args.outgoing or args.release:
        result = scan_publication(
            args.root, release_paths=args.release, outgoing=args.outgoing
        )
    else:
        result = (
            scan_git_history(args.root) if args.git_history else scan_scope(args.root)
        )
    print(json.dumps(result, sort_keys=True))
    return 1 if result["status"] != "passed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
