from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import PACKAGE_NAME

VALID_MODES = frozenset({"t", "d", "s", "m", "j"})
DEFAULT_OUTPUT_DIR = Path.home() / "Music" / PACKAGE_NAME / "songs"

FilterRule = bool | frozenset[str]


class ConfigError(Exception):
    """Raised when configuration or CLI options are invalid."""


@dataclass(frozen=True)
class TrackOptions:
    no_title: bool
    no_artist: bool
    no_album: bool
    no_track_num: bool
    no_disc_num: bool
    no_year: bool
    no_genre: bool
    no_cover: bool
    no_lyrics: bool


@dataclass(frozen=True)
class Config:
    urls: list[str]
    output_dir: Path
    mode: frozenset[str]
    cookies_from_browser: str | None = None
    cookies_path: Path | None = None
    yt_dlp_path: Path | None = None
    ffmpeg_dir: Path | None = None
    json_path: Path | None = None
    continue_download: bool = False
    no_title: FilterRule = False
    no_artist: FilterRule = False
    no_album: FilterRule = False
    no_track_num: FilterRule = False
    no_disc_num: FilterRule = False
    no_year: FilterRule = False
    no_genre: FilterRule = False
    no_cover: FilterRule = False
    no_lyrics: FilterRule = False

    def track_options(self, video_id: str) -> TrackOptions:
        return TrackOptions(
            no_title=_matches(self.no_title, video_id),
            no_artist=_matches(self.no_artist, video_id),
            no_album=_matches(self.no_album, video_id),
            no_track_num=_matches(self.no_track_num, video_id),
            no_disc_num=_matches(self.no_disc_num, video_id),
            no_year=_matches(self.no_year, video_id),
            no_genre=_matches(self.no_genre, video_id),
            no_cover=_matches(self.no_cover, video_id),
            no_lyrics=_matches(self.no_lyrics, video_id),
        )

    def cookie_args(self) -> list[str]:
        if self.cookies_from_browser:
            return ["--cookies-from-browser", self.cookies_from_browser]
        if self.cookies_path:
            return ["--cookies", str(self.cookies_path)]
        return []


def _matches(rule: FilterRule, video_id: str) -> bool:
    if isinstance(rule, bool):
        return rule
    return video_id in rule


def _expand_path(raw: str | Path) -> Path:
    return Path(raw).expanduser().resolve()


def _parse_mode(raw: Any) -> frozenset[str]:
    if raw is None:
        return frozenset()
    if isinstance(raw, list):
        chars = {str(item).strip().lower() for item in raw if str(item).strip()}
    elif isinstance(raw, str):
        cleaned = raw.strip().lower().replace(",", "").replace(" ", "")
        chars = set(cleaned)
    else:
        raise ConfigError(f"Invalid mode value: {raw!r}")

    invalid = chars - VALID_MODES
    if invalid:
        raise ConfigError(
            f"Unknown mode(s): {', '.join(sorted(invalid))}. Allowed: t, d, s, m, j."
        )
    return frozenset(chars)


def _parse_filter_rule(raw: Any, key: str) -> FilterRule:
    if raw is None:
        return False
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, list):
        if not all(isinstance(item, str) for item in raw):
            raise ConfigError(f"'{key}' list entries must be strings.")
        return frozenset(item.strip() for item in raw if item.strip())
    if isinstance(raw, str):
        lowered = raw.strip().lower()
        if lowered == "true":
            return True
        if lowered in {"", "false"}:
            return False
        return frozenset(part.strip() for part in raw.split(",") if part.strip())
    raise ConfigError(f"Invalid value for '{key}': expected bool or list of IDs.")


def _parse_urls(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [u for u in raw.replace(",", " ").split() if u.strip()]
    if isinstance(raw, list):
        if not all(isinstance(item, str) for item in raw):
            raise ConfigError("'urls' entries must be strings.")
        return [item.strip() for item in raw if item.strip()]
    raise ConfigError("Invalid value for 'urls': expected list of URL strings.")


def _opt_str(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"Expected string path/value, got {type(value).__name__}.")
    stripped = value.strip()
    return stripped or None


def build_config(
    *,
    config_file: str | None = None,
    urls: list[str] | None = None,
    output: str | None = None,
    mode: str | None = None,
    cookies_from_browser: str | None = None,
    cookies: str | None = None,
    yt_dlp: str | None = None,
    ffmpeg: str | None = None,
    json_file: str | None = None,
    continue_download: bool | None = None,
    no_title: str | None = None,
    no_artist: str | None = None,
    no_album: str | None = None,
    no_track_num: str | None = None,
    no_disc_num: str | None = None,
    no_year: str | None = None,
    no_genre: str | None = None,
    no_cover: str | None = None,
    no_lyrics: str | None = None,
) -> Config:
    """Merge config.toml and CLI values with precedence: CLI > TOML > defaults."""
    if config_file:
        toml_target = _expand_path(config_file)
        if not toml_target.is_file():
            raise ConfigError(f"Config file not found: {toml_target}")
    else:
        if os.name == "nt":
            cfg_base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        else:
            cfg_base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        toml_target = cfg_base / PACKAGE_NAME / "config.toml"

    if config_file or toml_target.is_file():
        try:
            with toml_target.open("rb") as fh:
                data: dict[str, Any] = tomllib.load(fh)
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"Failed to parse {toml_target}: {exc}") from exc
    else:
        data = {}

    resolved_urls = _parse_urls(urls) if urls else _parse_urls(data.get("urls"))

    raw_output = output if output is not None else _opt_str(data.get("output"))
    output_dir = _expand_path(raw_output) if raw_output else DEFAULT_OUTPUT_DIR
    if output_dir.exists() and not output_dir.is_dir():
        raise ConfigError(f"Output path exists and is not a directory: {output_dir}")

    resolved_mode = _parse_mode(mode) if mode is not None else _parse_mode(data.get("mode"))

    if cookies_from_browser is not None and cookies is not None:
        raise ConfigError("Pass either --cookies-from-browser or --cookies, not both.")
    if cookies_from_browser is not None:
        resolved_browser = _opt_str(cookies_from_browser)
        resolved_cookies = None
    elif cookies is not None:
        resolved_browser = None
        resolved_cookies = _opt_str(cookies)
    else:
        resolved_browser = _opt_str(data.get("cookies_from_browser"))
        resolved_cookies = _opt_str(data.get("cookies"))
        if resolved_browser and resolved_cookies:
            raise ConfigError(
                "config.toml sets both 'cookies_from_browser' and 'cookies'; keep only one."
            )

    cookies_path = _expand_path(resolved_cookies) if resolved_cookies else None
    if cookies_path is not None and not cookies_path.is_file():
        raise ConfigError(f"Cookies file not found: {cookies_path}")

    raw_yt_dlp = yt_dlp if yt_dlp is not None else _opt_str(data.get("yt_dlp"))
    yt_dlp_path = _expand_path(raw_yt_dlp) if raw_yt_dlp else None
    if yt_dlp_path is not None and not yt_dlp_path.is_file():
        raise ConfigError(f"Explicit yt-dlp binary not found: {yt_dlp_path}")

    raw_ffmpeg = ffmpeg if ffmpeg is not None else _opt_str(data.get("ffmpeg"))
    ffmpeg_dir = _expand_path(raw_ffmpeg) if raw_ffmpeg else None
    if ffmpeg_dir is not None and not ffmpeg_dir.is_dir():
        raise ConfigError(f"Explicit ffmpeg directory not found: {ffmpeg_dir}")

    raw_json = json_file if json_file is not None else _opt_str(data.get("json"))
    json_path = _expand_path(raw_json) if raw_json else None
    if json_path is not None and not json_path.is_file():
        raise ConfigError(f"JSON metadata file not found: {json_path}")

    raw_continue = (
        continue_download if continue_download is not None else data.get("continue", False)
    )
    if not isinstance(raw_continue, bool):
        raise ConfigError("'continue' must be a boolean in config.toml.")

    def _pick_filter(cli_val: str | None, toml_key: str) -> FilterRule:
        if cli_val is not None:
            return _parse_filter_rule(cli_val, toml_key)
        return _parse_filter_rule(data.get(toml_key), toml_key)

    return Config(
        urls=resolved_urls,
        output_dir=output_dir,
        mode=resolved_mode,
        cookies_from_browser=resolved_browser,
        cookies_path=cookies_path,
        yt_dlp_path=yt_dlp_path,
        ffmpeg_dir=ffmpeg_dir,
        json_path=json_path,
        continue_download=raw_continue,
        no_title=_pick_filter(no_title, "no_title"),
        no_artist=_pick_filter(no_artist, "no_artist"),
        no_album=_pick_filter(no_album, "no_album"),
        no_track_num=_pick_filter(no_track_num, "no_track_num"),
        no_disc_num=_pick_filter(no_disc_num, "no_disc_num"),
        no_year=_pick_filter(no_year, "no_year"),
        no_genre=_pick_filter(no_genre, "no_genre"),
        no_cover=_pick_filter(no_cover, "no_cover"),
        no_lyrics=_pick_filter(no_lyrics, "no_lyrics"),
    )