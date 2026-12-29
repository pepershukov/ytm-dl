from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

import ytmusicapi

from . import PACKAGE_NAME, __version__
from .config import VALID_MODES, ConfigError, build_config
from .deps import DependencyError, check_yt_dlp_update, resolve_dependencies
from .downloader import download_tracks
from .export import choose_tracks, write_json, write_text
from .metadata import MetadataError, MetadataResolver
from .sync import sync_folder
from .urls import parse_url


def main() -> None:
    parser = argparse.ArgumentParser(
        prog=PACKAGE_NAME,
        description="Command-line downloader and sync tool for YouTube Music playlists, albums, and tracks.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "-v", "--version", action="version", version=f"{PACKAGE_NAME} {__version__}"
    )
    parser.add_argument(
        "-u",
        "--update",
        action="store_true",
        help="check GitHub for a newer release and exit",
    )
    parser.add_argument(
        "urls",
        nargs="*",
        metavar="URL",
        help="YouTube Music playlist/album (?list=) or track (?v=) URL(s)",
    )

    general = parser.add_argument_group("General options")
    general.add_argument("--config", metavar="FILE", help="path to TOML config file")
    general.add_argument(
        "--output",
        metavar="DIR",
        help=f"root output folder (default: ~/Music/{PACKAGE_NAME}/songs)",
    )
    general.add_argument(
        "--mode",
        metavar="MODES",
        help="combined mode flags: t (text), d (download), s (sync), m (manual), j (json)",
    )
    general.add_argument(
        "--cookies-from-browser",
        metavar="BROWSER",
        help="browser name (optional :profile) for yt-dlp cookie extraction",
    )
    general.add_argument("--cookies", metavar="FILE", help="path to Netscape cookies.txt")
    general.add_argument("--yt-dlp", dest="yt_dlp", metavar="FILE", help="explicit yt-dlp binary")
    general.add_argument(
        "--ffmpeg", metavar="DIR", help="explicit folder containing ffmpeg and ffprobe"
    )
    general.add_argument(
        "--json",
        dest="json_file",
        metavar="FILE",
        help="existing metadata JSON file (single-URL runs only)",
    )
    general.add_argument(
        "--continue",
        dest="continue_download",
        action="store_true",
        default=None,
        help="keep .temp files between runs to resume partial downloads",
    )

    music = parser.add_argument_group(
        "Metadata exclusion options",
        "Omitted = false (include all). Bare flag = exclude globally. Comma-separated IDs = exclude per song.",
    )
    for flag, dest, label in (
        ("--no-title", "no_title", "title"),
        ("--no-artist", "no_artist", "artist/album artist"),
        ("--no-album", "no_album", "album"),
        ("--no-track-num", "no_track_num", "track number (and total)"),
        ("--no-disc-num", "no_disc_num", "disc number"),
        ("--no-year", "no_year", "release year/date"),
        ("--no-genre", "no_genre", "genre"),
        ("--no-cover", "no_cover", "cover art"),
        ("--no-lyrics", "no_lyrics", "lyrics"),
    ):
        music.add_argument(
            flag,
            dest=dest,
            nargs="?",
            const="true",
            default=None,
            metavar="id,id",
            help=f"exclude {label} metadata",
        )

    args = parser.parse_args()

    if args.update:
        repo = f"pepershukov/{PACKAGE_NAME}"
        url = f"https://api.github.com/repos/{repo}/releases/latest"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": f"{PACKAGE_NAME}/{__version__}",
                "Accept": "application/vnd.github+json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, json.JSONDecodeError, OSError) as exc:
            print(f"Error: Failed to check for updates: {exc}")
            sys.exit(1)

        latest_tag = str(payload.get("tag_name") or "").strip()
        if not latest_tag:
            print("Error: GitHub response did not include a release tag.")
            sys.exit(1)

        if latest_tag.lstrip("v") != __version__.lstrip("v"):
            print(f"Update available: v{__version__.lstrip('v')} -> {latest_tag}")
            print(f"Upgrade with: uv tool upgrade {PACKAGE_NAME}")
            print(f"Release notes: https://github.com/{repo}/releases/tag/{latest_tag}")
        else:
            print(f"You are running the latest version (v{__version__.lstrip('v')}).")
        sys.exit(0)

    try:
        config = build_config(
            config_file=args.config,
            urls=args.urls or None,
            output=args.output,
            mode=args.mode,
            cookies_from_browser=args.cookies_from_browser,
            cookies=args.cookies,
            yt_dlp=args.yt_dlp,
            ffmpeg=args.ffmpeg,
            json_file=args.json_file,
            continue_download=args.continue_download,
            no_title=args.no_title,
            no_artist=args.no_artist,
            no_album=args.no_album,
            no_track_num=args.no_track_num,
            no_disc_num=args.no_disc_num,
            no_year=args.no_year,
            no_genre=args.no_genre,
            no_cover=args.no_cover,
            no_lyrics=args.no_lyrics,
        )

        start = time.perf_counter()

        urls = config.urls
        while not urls:
            raw = input("Enter YouTube Music URL(s) (space-separated): ").strip()
            urls = [u for u in raw.replace(",", " ").split() if u]
            if not urls:
                print("Please enter at least one URL.")

        mode = config.mode
        while not mode:
            raw = input(
                "Select mode(s) [t=text, d=download, s=sync, m=manual, j=json]: "
            ).strip().lower()
            chars = set(raw.replace(",", "").replace(" ", ""))
            if chars and chars <= VALID_MODES:
                mode = frozenset(chars)
            else:
                print("Invalid mode. Combine letters from: t, d, s, m, j.")

        if config.json_path is not None and len(urls) > 1:
            raise ConfigError("--json can only be used with a single URL.")

        need_download = ("d" in mode) or ("m" in mode)
        need_yt_dlp = (config.json_path is None) or need_download
        need_ffmpeg = need_download

        deps = resolve_dependencies(
            need_yt_dlp=need_yt_dlp,
            need_ffmpeg=need_ffmpeg,
            explicit_yt_dlp=config.yt_dlp_path,
            explicit_ffmpeg_dir=config.ffmpeg_dir,
        )

        if need_download:
            check_yt_dlp_update(deps)

        config.output_dir.mkdir(parents=True, exist_ok=True)
        resolver = MetadataResolver(ytmusicapi.YTMusic())

        enrich_all = any(flag in mode for flag in ("t", "m", "j"))
        succeeded_urls: list[str] = []
        failed_urls: list[tuple[str, str]] = []
        failed_tracks: dict[str, list[str]] = {}

        for url in urls:
            print(f"\n==> Processing: {url}")
            try:
                target = parse_url(url, config.output_dir)
                effective_mode = set(mode)

                if target.kind == "track":
                    if "m" in effective_mode:
                        print("Note: Manual mode ('m') does not apply to a single track; running 'd' instead.")
                        effective_mode.discard("m")
                        effective_mode.add("d")
                    if "s" in effective_mode:
                        print("Warning: Skipping sync ('s') for single track URL.")
                        effective_mode.discard("s")

                assert deps.yt_dlp_path is not None or config.json_path is not None
                metadata = resolver.load_target(
                    target,
                    deps.yt_dlp_path,  # type: ignore[arg-type]
                    config,
                    enrich_all=enrich_all,
                )
                tracks_by_id = {track.video_id: track for track in metadata.tracks}

                if "j" in effective_mode:
                    write_json(target, metadata)
                if "t" in effective_mode:
                    write_text(target, metadata.tracks, config)
                if "s" in effective_mode:
                    sync_folder(target.output_dir, set(tracks_by_id.keys()))

                track_failures: list[str] = []
                if "m" in effective_mode:
                    if not metadata.tracks:
                        print("Warning: No tracks available to select.")
                    else:
                        chosen_ids = choose_tracks(metadata.tracks, config)
                        track_failures = download_tracks(
                            target=target,
                            tracks_by_id=tracks_by_id,
                            track_ids=chosen_ids,
                            config=config,
                            deps=deps,
                            resolver=resolver,
                        )
                elif "d" in effective_mode:
                    if not metadata.tracks:
                        print("Warning: No tracks to download.")
                    else:
                        track_failures = download_tracks(
                            target=target,
                            tracks_by_id=tracks_by_id,
                            track_ids=None,
                            config=config,
                            deps=deps,
                            resolver=resolver,
                        )

                if track_failures:
                    failed_tracks[url] = track_failures
                succeeded_urls.append(url)
            except (ValueError, MetadataError, OSError) as exc:
                print(f"Error: {exc}")
                failed_urls.append((url, str(exc)))

        elapsed = time.perf_counter() - start
        print(f"\n--- Summary ({elapsed:.2f}s) ---")
        print(f"URLs succeeded: {len(succeeded_urls)}/{len(urls)}")
        if failed_urls:
            print("Failed URLs:")
            for bad_url, reason in failed_urls:
                print(f"  - {bad_url}: {reason}")
        if failed_tracks:
            print("Failed tracks:")
            for src_url, ids in failed_tracks.items():
                print(f"  - {src_url}: {', '.join(ids)}")

        sys.exit(1 if (failed_urls or failed_tracks) else 0)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(130)
    except (ConfigError, DependencyError) as exc:
        print(f"Error: {exc}")
        sys.exit(1)