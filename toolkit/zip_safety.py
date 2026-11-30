"""
Hardened ZIP archive validation and safe extraction helpers.

Protects against Zip Slip (absolute paths, Windows drive letters, `..` traversal,
backslashes), symbolic links / special Unix device nodes, and Zip Bombs before
writing any extracted bytes to disk.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath, PureWindowsPath
import stat
from typing import Optional
import zipfile

DEFAULT_MAX_FILE_BYTES = 20 * 1024 * 1024
DEFAULT_MAX_TOTAL_BYTES = 100 * 1024 * 1024
_CHUNK_BYTES = 64 * 1024


def _split_and_validate_parts(raw_name: str) -> tuple[str, ...]:
    if not raw_name or "\x00" in raw_name:
        raise ValueError(f"非法 ZIP 条目名: {raw_name!r}")
    if raw_name.startswith(("/", "\\")):
        raise ValueError(f"禁止绝对路径条目: {raw_name!r}")
    if PurePosixPath(raw_name).is_absolute() or PureWindowsPath(raw_name).is_absolute():
        raise ValueError(f"禁止绝对路径条目: {raw_name!r}")
    if PureWindowsPath(raw_name).drive or ":" in raw_name:
        raise ValueError(f"禁止包含盘符或冒号的路径条目: {raw_name!r}")

    normalized = raw_name.replace("\\", "/")
    parts = [p for p in normalized.split("/") if p]
    if not parts:
        raise ValueError(f"非法空路径条目: {raw_name!r}")
    for seg in parts:
        if seg in (".", ".."):
            raise ValueError(f"禁止路径穿越段 ({seg}): {raw_name!r}")
    return tuple(parts)


def validate_zip_info(
    info: zipfile.ZipInfo,
    dest_root: Optional[Path] = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> Optional[Path]:
    """
    Validate a single ZipInfo entry against path traversal, symlinks, special nodes,
    oversized entries, and destination boundary escape.

    Returns resolved target Path if `dest_root` is given (or None for skipped metadata
    / directory entries after validating their path & mode).
    """
    parts = _split_and_validate_parts(info.filename)

    mode = (info.external_attr >> 16) & 0xFFFF
    fmt = stat.S_IFMT(mode)
    if fmt != 0:
        if stat.S_ISLNK(mode):
            raise ValueError(f"禁止符号链接条目: {info.filename!r}")
        if stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode) or stat.S_ISBLK(mode) or stat.S_ISCHR(mode):
            raise ValueError(f"禁止特殊设备/管道/套接字条目: {info.filename!r}")
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            raise ValueError(f"禁止未知文件类型 (mode={oct(mode)}): {info.filename!r}")

    if info.file_size < 0 or info.file_size > max_file_bytes:
        raise ValueError(
            f"条目 {info.filename!r} 解压大小 ({info.file_size} bytes) 超出上限 ({max_file_bytes} bytes)"
        )

    is_dir = info.is_dir() or info.filename.endswith(("/", "\\")) or (fmt != 0 and stat.S_ISDIR(mode))
    is_macos_meta = parts[0] == "__MACOSX"

    if dest_root is not None:
        root_resolved = dest_root.resolve()
        target = (root_resolved / Path(*parts)).resolve()
        if target != root_resolved and root_resolved not in target.parents:
            raise ValueError(f"条目路径越界目标目录: {info.filename!r}")
        if is_dir or is_macos_meta:
            return None
        return target

    if is_dir or is_macos_meta:
        return None
    return Path(*parts)


def validate_zip_archive(
    zf: zipfile.ZipFile,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
) -> list[zipfile.ZipInfo]:
    """Validate all entries in an open ZipFile and return safe regular-file entries."""
    safe_infos: list[zipfile.ZipInfo] = []
    total_declared = 0
    for info in zf.infolist():
        rel_path = validate_zip_info(info, dest_root=None, max_file_bytes=max_file_bytes)
        if rel_path is None:
            continue
        total_declared += info.file_size
        if total_declared > max_total_bytes:
            raise ValueError(f"ZIP 声明总解压大小超出安全上限 ({max_total_bytes} bytes)")
        safe_infos.append(info)
    return safe_infos


def safe_extract_zip(
    zip_path: Path | str,
    dest_dir: Path | str,
    allowed_suffixes: Optional[tuple[str, ...]] = None,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
) -> list[Path]:
    """
    Fail-closed safe ZIP extraction:
    1. Validates every archive entry (paths, symlinks, file modes, sizes, dest boundary)
       before writing any file.
    2. Streams file contents directly within `dest_dir` with cumulative byte enforcement.
    """
    dest_root = Path(dest_dir).resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    suffix_filter = tuple(s.lower() for s in allowed_suffixes) if allowed_suffixes else None

    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        planned: list[tuple[zipfile.ZipInfo, Path]] = []
        total_declared = 0
        for info in zf.infolist():
            target = validate_zip_info(info, dest_root=dest_root, max_file_bytes=max_file_bytes)
            if target is None:
                continue
            total_declared += info.file_size
            if total_declared > max_total_bytes:
                raise ValueError(f"ZIP 声明总解压大小超出安全上限 ({max_total_bytes} bytes)")
            if suffix_filter is not None and target.suffix.lower() not in suffix_filter:
                continue
            planned.append((info, target))

        total_written = 0
        for info, target in planned:
            # Verify no intermediate component inside dest_root is a symlink
            rel = target.relative_to(dest_root)
            cur = dest_root
            for part in rel.parts[:-1]:
                cur = cur / part
                if cur.exists() and cur.is_symlink():
                    raise ValueError(f"目标目录内存在符号链接，已阻断写入: {cur}")
                cur.mkdir(exist_ok=True)
            if target.exists() and target.is_symlink():
                raise ValueError(f"目标路径存在符号链接，已阻断写入: {target}")

            written_this = 0
            with zf.open(info, "r") as src, target.open("wb") as dst:
                while True:
                    chunk = src.read(_CHUNK_BYTES)
                    if not chunk:
                        break
                    written_this += len(chunk)
                    total_written += len(chunk)
                    if written_this > max_file_bytes:
                        raise ValueError(f"条目 {info.filename!r} 实际解压体积超出上限 ({max_file_bytes} bytes)")
                    if total_written > max_total_bytes:
                        raise ValueError(f"ZIP 实际总解压体积超出安全上限 ({max_total_bytes} bytes)")
                    dst.write(chunk)
            extracted.append(target)

    return sorted(extracted)
