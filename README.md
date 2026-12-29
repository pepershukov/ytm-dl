# **ytm-dl**
ytm-dl is a utility able to get songs from YouTube Music with all their metadata, even lyrics and album art.

## Features
- Downloading a whole **playlist/album**, or **individual songs**
- Downloading **newly added songs** to the playlist
- Deleting the songs that have been removed from the playlist  
- Downloading only the songs that you select from a playlist
- Downloading song data like titles, **album art**, **lyrics**
- **Excluding** certain elements of song data from saving, e.g album art
- Downloading song/playlist data as a JSON/TXT file

***

## Requirements
Supports **x86** and **arm** architectures running **Windows**, **macOS**, and **Linux** operating systems.

## Install
1) [Install the Python manager `uv`](https://github.com/astral-sh/uv#installation)

2) Install the project using 
``` bash
uv tool install git+https://github.com/pepershukov/ytm-dl
```

3) Run the project as an executable
``` bash
ytm-dl
```

**The latest release and its notes can be found on the [Releases](https://github.com/pepershukov/ytm-dl/releases/latest) page.**

## Usage
```
usage: ytm-dl [-h] [-v] [-u] [--config FILE] [--output DIR] [--mode MODES]
              [--cookies-from-browser BROWSER] [--cookies FILE]
              [--yt-dlp FILE] [--ffmpeg DIR] [--json FILE] [--continue]
              [--no-title [id,id]] [--no-artist [id,id]] [--no-album [id,id]]
              [--no-track-num [id,id]] [--no-disc-num [id,id]]
              [--no-year [id,id]] [--no-genre [id,id]] [--no-cover [id,id]]
              [--no-lyrics [id,id]]
              [URL ...]

Command-line downloader and sync tool for YouTube Music playlists, albums, and
tracks.

positional arguments:
  URL                   YouTube Music playlist/album (?list=) or track (?v=) URL(s)

options:
  -h, --help            show this help message and exit
  -v, --version         show program's version number and exit
  -u, --update          check GitHub for a newer release and exit

General options:
  --config FILE         path to TOML config file
  --output DIR          root output folder (default: ~/Music/ytm-dl/songs)
  --mode MODES          combined mode flags: t (text), d (download), s (sync), m (manual), j (json)
  --cookies-from-browser BROWSER
                        browser name (optional :profile) for yt-dlp cookie extraction
  --cookies FILE        path to Netscape cookies.txt
  --yt-dlp FILE         explicit yt-dlp binary
  --ffmpeg DIR          explicit folder containing ffmpeg and ffprobe
  --json FILE           existing metadata JSON file (single-URL runs only)
  --continue            keep .temp files between runs to resume partial downloads

Metadata exclusion options:
  Omitted = false (include all). Bare flag = exclude globally. Comma-separated IDs = exclude per song.

  --no-title [id,id]    exclude title metadata
  --no-artist [id,id]   exclude artist/album artist metadata
  --no-album [id,id]    exclude album metadata
  --no-track-num [id,id]
                        exclude track number (and total) metadata
  --no-disc-num [id,id]
                        exclude disc number metadata
  --no-year [id,id]     exclude release year/date metadata
  --no-genre [id,id]    exclude genre metadata
  --no-cover [id,id]    exclude cover art metadata
  --no-lyrics [id,id]   exclude lyrics metadata
```

## Quickstart
### Authentication *(optional)*
To download **private** playlists/albums/songs you need to provide YouTube cookies.  
You can either choose to import from a browser or a Netscape text file.

```
--cookies-from-browser BROWSER
                      browser name (optional :profile) for yt-dlp cookie extraction
--cookies FILE        path to Netscape cookies.txt
```

### Modes
There are currently five modes.
#### Export
- **Text export (`t`)**
- **JSON export (`j`)**
#### Download
- **Normal (`d`)**
  - Downloads the songs that the application finds not existing locally
- **Sync (`s`)**
  - Deletes songs **permanently** stored locally that have been removed or don't exist in the playlist/album
- **Manual (`m`)**
  - Gives a choice of songs to download - input songs you want to download manually

### Config
The application uses a `TOML` formal.
- All keys are optional
- Booleans must be lowercase (`true`/`false`)
- On Windows, use forward slashes (`"C:/path/to"`) or single quotes (`'C:\path\to'`) so backslashes are not treated as TOML escape characters


You can pass the config file under the `--config` argument.  
Command-line arguments take precedence over the config file.

Here is an **example** of a **full config file**:
``` toml
# Playlist/album (?list=) or single-track (?v=) URLs.
# If a URL contains both ?v= and ?list=, ?v= takes priority and ?list= is stripped.
urls = [
    "https://music.youtube.com/playlist?list=LM",
    "https://music.youtube.com/playlist?list=OLAK5uy_lo5aY1LbMN9zP9fJtf_jWYIo6i2FxstaY",
    "https://music.youtube.com/watch?v=VrLwRDOVQ6U&list=OLAK5uy_lo5aY1LbMN9zP9fJtf_jWYIo6i2FxstaY",
]

# Root output folder (default: ~/Music/ytm-dl/songs).
# Playlists/albums go into <output>/<list_id>/; single tracks go into <output>/.
output = "~/Music/ytm-dl/songs"

# Combined mode flags: t (text), d (download), s (sync), m (manual), j (json).
# Also accepts an array such as ["t", "d", "s"].
mode = "tdsjm"

# Authentication (optional — pick ONLY ONE, or leave both commented out).
# Optional browser profile syntax is supported (e.g. "firefox:default").
cookies_from_browser = "firefox"
# cookies = "/absolute/path/to/cookies.txt"

# Explicit binary locations (leave empty "" or omit to check PATH, then app bin dir).
# ffmpeg must point to a folder containing both ffmpeg and ffprobe.
yt_dlp = ""
ffmpeg = ""

# Existing metadata JSON file (single-URL runs only — uncomment only with 1 URL).
# json = "/absolute/path/to/songs.json"

# Keep .temp files between runs to resume interrupted downloads (default: false).
continue = false

# Metadata exclusions (default: false — include everything).
# Each option accepts either:
# 1. true / false        — apply globally to all songs (must be lowercase)
# 2. ["id1", "id2"]      — exclude only specific YouTube video IDs
no_title = ["1-iKwZKc7Ok"]
no_artist = ["1-iKwZKc7Ok", "FXovf5dsRTw"]
no_album = true
no_cover = false
no_lyrics = false
no_track_num = false
no_disc_num = false
no_year = false
no_genre = false
```

## Troubleshooting
##### `Requested format is not available. Use --list-formats for a list of available formats`
Make sure `deno` is installed and in PATH, or another JS runtime if you know what you are doing.
##### `Can't connect to HTTPS URL because the SSL module is not available.`
Your `uv` package manager is using system managed Python. Switch to a `uv`-self managed install instead:
``` bash
uv tool install --managed-python --reinstall git+https://github.com/pepershukov/ytm-dl
```
