from __future__ import annotations

import hashlib
import os
import platform
import shutil
import stat
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import PACKAGE_NAME, __version__

_YTDLP_RELEASE_BASE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download"
_YTDLP_ASSETS: dict[tuple[str, str], str] = {
    ("windows", "amd64"): "yt-dlp.exe",
    ("linux", "amd64"): "yt-dlp_linux",
    ("linux", "arm64"): "yt-dlp_linux_aarch64",
    ("macos", "arm64"): "yt-dlp_macos",
}

_BTBN_RELEASE_BASE = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest"
_FFMPEG_ASSETS: dict[tuple[str, str], str] = {
    ("windows", "amd64"): "ffmpeg-master-latest-win64-gpl.zip",
    ("linux", "amd64"): "ffmpeg-master-latest-linux64-gpl.tar.xz",
    ("linux", "arm64"): "ffmpeg-master-latest-linuxarm64-gpl.tar.xz",
}

_INSTALL_HINTS: dict[str, str] = {
    "windows": "winget install yt-dlp.yt-dlp Gyan.FFmpeg",
    "macos": "brew install yt-dlp ffmpeg",
    "linux": "Install yt-dlp and ffmpeg via your distro package manager or GitHub releases.",
}


class DependencyError(Exception):
    """Raised when required external binaries cannot be located or fetched."""


@dataclass(frozen=True)
class Dependencies:
    yt_dlp_path: Path | None
    yt_dlp_managed: bool
    ffmpeg_dir: Path | None
    ffmpeg_managed: bool


def _exe_name(base: str) -> str:
    return f"{base}.exe" if os.name == "nt" else base


def _has_ffmpeg_pair(directory: Path) -> bool:
    return (directory / _exe_name("ffmpeg")).is_file() and (
        directory / _exe_name("ffprobe")
    ).is_file()


def _download_file(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": f"{PACKAGE_NAME}/{__version__}"})
    with urllib.request.urlopen(req, timeout=120) as resp, dest.open("wb") as out:
        while chunk := resp.read(65536):
            out.write(chunk)


def _lookup_sha256(sums_url: str, filename: str) -> str:
    req = urllib.request.Request(sums_url, headers={"User-Agent": f"{PACKAGE_NAME}/{__version__}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        text = resp.read().decode("utf-8")
    for line in text.splitlines():
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        digest, name = parts[0].lower(), parts[-1].lstrip("*")
        if name == filename:
            return digest
    raise DependencyError(f"Checksum entry for '{filename}' not found at {sums_url}.")


def _verify_sha256(path: Path, expected: str) -> None:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(65536):
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected.lower():
        raise DependencyError(
            f"SHA-256 mismatch for {path.name}: expected {expected}, got {actual}."
        )


def _make_executable(path: Path) -> None:
    if os.name == "nt":
        return
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    if platform.system() == "Darwin":
        subprocess.run(
            ["xattr", "-d", "com.apple.quarantine", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )


def resolve_dependencies(
    *,
    need_yt_dlp: bool,
    need_ffmpeg: bool,
    explicit_yt_dlp: Path | None,
    explicit_ffmpeg_dir: Path | None,
) -> Dependencies:
    """Locate required binaries (explicit -> PATH -> app bin dir) and prompt once if missing."""
    if os.name == "nt":
        data_base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        data_base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    bin_dir = data_base / PACKAGE_NAME / "bin"

    yt_dlp_path: Path | None = None
    yt_dlp_managed = False
    if need_yt_dlp:
        if explicit_yt_dlp is not None:
            yt_dlp_path, yt_dlp_managed = explicit_yt_dlp, False
        else:
            in_path = shutil.which("yt-dlp")
            if in_path:
                resolved = Path(in_path).resolve()
                yt_dlp_path, yt_dlp_managed = resolved, resolved.parent == bin_dir.resolve()
            else:
                managed_bin = bin_dir / _exe_name("yt-dlp")
                if managed_bin.is_file():
                    yt_dlp_path, yt_dlp_managed = managed_bin, True

    ffmpeg_dir: Path | None = None
    ffmpeg_found = True
    ffmpeg_managed = False
    if need_ffmpeg:
        if explicit_ffmpeg_dir is not None:
            if not _has_ffmpeg_pair(explicit_ffmpeg_dir):
                raise DependencyError(
                    f"Both '{_exe_name('ffmpeg')}' and '{_exe_name('ffprobe')}' "
                    f"must exist in {explicit_ffmpeg_dir}."
                )
            ffmpeg_dir, ffmpeg_found, ffmpeg_managed = explicit_ffmpeg_dir, True, False
        else:
            ff_path = shutil.which("ffmpeg")
            fp_path = shutil.which("ffprobe")
            if ff_path and fp_path:
                ff_parent = Path(ff_path).resolve().parent
                fp_parent = Path(fp_path).resolve().parent
                ffmpeg_managed = (
                    ff_parent == bin_dir.resolve() and fp_parent == bin_dir.resolve()
                )
                ffmpeg_dir = ff_parent if ff_parent == fp_parent else None
                ffmpeg_found = True
            elif _has_ffmpeg_pair(bin_dir):
                ffmpeg_dir, ffmpeg_found, ffmpeg_managed = bin_dir, True, True
            else:
                ffmpeg_dir, ffmpeg_found, ffmpeg_managed = None, False, False

    missing: list[str] = []
    if need_yt_dlp and yt_dlp_path is None:
        missing.append("yt-dlp")
    if need_ffmpeg and not ffmpeg_found:
        missing.append("ffmpeg/ffprobe")

    if missing:
        sys_name = platform.system().lower()
        if sys_name == "darwin":
            os_key = "macos"
        elif sys_name == "windows":
            os_key = "windows"
        elif sys_name == "linux":
            os_key = "linux"
        else:
            os_key = sys_name

        machine = platform.machine().lower()
        if machine in {"x86_64", "amd64"}:
            arch_key = "amd64"
        elif machine in {"aarch64", "arm64"}:
            arch_key = "arm64"
        else:
            arch_key = machine

        key = (os_key, arch_key)
        hint = _INSTALL_HINTS.get(os_key, "Install the missing tools manually.")
        downloadable = [
            item
            for item in missing
            if (item == "yt-dlp" and key in _YTDLP_ASSETS)
            or (item == "ffmpeg/ffprobe" and key in _FFMPEG_ASSETS)
        ]
        unavailable = [item for item in missing if item not in downloadable]

        if unavailable:
            raise DependencyError(
                f"Missing {', '.join(unavailable)} (auto-download unavailable for "
                f"{os_key}/{arch_key}). Install manually: {hint}"
            )

        answer = input(
            f"Missing {', '.join(downloadable)}. Download into {bin_dir}? [y/N]: "
        ).strip().lower()
        if answer not in {"y", "yes"}:
            raise DependencyError(
                f"Required dependencies not installed ({', '.join(downloadable)}). {hint}"
            )

        try:
            if "yt-dlp" in downloadable:
                asset = _YTDLP_ASSETS[key]
                bin_dir.mkdir(parents=True, exist_ok=True)
                target = bin_dir / _exe_name("yt-dlp")
                print(f"Downloading yt-dlp ({asset})...")
                expected = _lookup_sha256(f"{_YTDLP_RELEASE_BASE}/SHA2-256SUMS", asset)
                with tempfile.TemporaryDirectory(dir=bin_dir) as tmp:
                    staged = Path(tmp) / asset
                    _download_file(f"{_YTDLP_RELEASE_BASE}/{asset}", staged)
                    _verify_sha256(staged, expected)
                    shutil.move(str(staged), str(target))
                _make_executable(target)
                print(f"Installed yt-dlp to {target}")
                yt_dlp_path = target
                yt_dlp_managed = True

            if "ffmpeg/ffprobe" in downloadable:
                asset = _FFMPEG_ASSETS[key]
                bin_dir.mkdir(parents=True, exist_ok=True)
                print(f"Downloading ffmpeg/ffprobe ({asset})...")
                expected = _lookup_sha256(f"{_BTBN_RELEASE_BASE}/checksums.sha256", asset)
                with tempfile.TemporaryDirectory(dir=bin_dir) as tmp:
                    staged = Path(tmp) / asset
                    _download_file(f"{_BTBN_RELEASE_BASE}/{asset}", staged)
                    _verify_sha256(staged, expected)

                    wanted = {_exe_name("ffmpeg"), _exe_name("ffprobe")}
                    extracted: set[str] = set()
                    if staged.name.endswith(".zip"):
                        with zipfile.ZipFile(staged, "r") as zf:
                            for info in zf.infolist():
                                if info.is_dir():
                                    continue
                                base = PurePosixPath(info.filename).name
                                if base in wanted:
                                    dest = bin_dir / base
                                    with zf.open(info, "r") as src, dest.open("wb") as out:
                                        shutil.copyfileobj(src, out)
                                    _make_executable(dest)
                                    extracted.add(base)
                    else:
                        with tarfile.open(staged, "r:xz") as tf:
                            for member in tf.getmembers():
                                if not member.isfile():
                                    continue
                                base = PurePosixPath(member.name).name
                                if base in wanted:
                                    src = tf.extractfile(member)
                                    if src is None:
                                        continue
                                    dest = bin_dir / base
                                    with src, dest.open("wb") as out:
                                        shutil.copyfileobj(src, out)
                                    _make_executable(dest)
                                    extracted.add(base)

                    missing_bins = wanted - extracted
                    if missing_bins:
                        raise DependencyError(
                            f"Archive {staged.name} did not contain expected binaries: "
                            f"{', '.join(sorted(missing_bins))}"
                        )
                print(f"Installed ffmpeg and ffprobe to {bin_dir}")
                ffmpeg_dir = bin_dir
                ffmpeg_managed = True
        except (urllib.error.URLError, OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
            raise DependencyError(f"Failed to download dependencies: {exc}") from exc

    return Dependencies(
        yt_dlp_path=yt_dlp_path,
        yt_dlp_managed=yt_dlp_managed,
        ffmpeg_dir=ffmpeg_dir,
        ffmpeg_managed=ffmpeg_managed,
    )


def check_yt_dlp_update(deps: Dependencies) -> None:
    """Update managed yt-dlp automatically once per download run, else remind the user."""
    if deps.yt_dlp_path is None:
        return

    if deps.yt_dlp_managed:
        print("Checking for yt-dlp updates...")
        result = subprocess.run([str(deps.yt_dlp_path), "-U"], check=False)
        if result.returncode != 0:
            print(f"Warning: yt-dlp update check exited with status {result.returncode}.")
    else:
        print(
            f"Note: Using external yt-dlp at {deps.yt_dlp_path}. "
            "Keep it updated via your package manager or release source if downloads fail."
        )