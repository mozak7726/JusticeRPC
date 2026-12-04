# Configuration

Every setting can be changed in the app, and is saved right away. This page is for people who want to edit the INI file directly, or use the command-line version.

## Where Your Settings Are

- Windows: `%AppData%\Jellyfin RPC\jellyfin_rpc.ini`
- macOS: `~/Library/Application Support/Jellyfin RPC/jellyfin_rpc.ini`
- Linux: `~/.config/jellyfin-rpc/jellyfin_rpc.ini`

The log file (`jellyfin_rpc.log`) is in the same folder. In the app, **Settings** has buttons to open both.

## Posters and Your Server Address

Your server address can be public (`https://jellyfin.example.com`) or local (`http://localhost:8096`). Discord can only show posters and album covers from your server if it is public and uses HTTPS. Otherwise, JusticeRPC can get them from [TMDB](https://www.themoviedb.org/) (needs a free [API key](https://developer.themoviedb.org/docs/getting-started)) and from [MusicBrainz](https://musicbrainz.org/) through the [Cover Art Archive](https://coverartarchive.org/) (no key needed).

## Signing In

Use [Quick Connect](https://jellyfin.org/docs/general/server/quick-connect/) from **Settings** in the app: it fills in `JELLYFIN_API_KEY` and `JELLYFIN_USERNAME` for you. To use an API key instead, create one in the Jellyfin dashboard under **Advanced** > **API Keys**.

## All Settings

| Key | Default | Description |
| :--- | :--- | :--- |
| `JELLYFIN_HOST` | — | Jellyfin server address (e.g., `https://jellyfin.example.com` or `http://localhost:8096`). |
| `JELLYFIN_API_KEY` | — | Jellyfin API key. Generated automatically when authenticating with Quick Connect. |
| `JELLYFIN_USERNAME` | — | Jellyfin username whose playback sessions are displayed in Discord. |
| `LIBRARY_FILTER_MODE` | `Denylist` | Filter behavior for selected libraries. Controls whether these libraries are allowed or blocked (`Allowlist` or `Denylist`). |
| `SELECTED_LIBRARIES` | — | Comma-separated list of Jellyfin library IDs to allow or block. Found as the `topParentId` parameter in the web client URL. |
| `TAG_FILTER_MODE` | `Denylist` | Filter behavior for selected tags. Controls whether these tags are allowed or blocked (`Allowlist` or `Denylist`). |
| `SELECTED_TAGS` | — | Comma-separated list of Jellyfin tags to allow or block. Matches tags on active media along with any parent items (such as seasons, series, or collections). |
| `TMDB_API_KEY` | — | TMDB API key. Required for posters if your Jellyfin server is hosted locally. |
| `TMDB_LANGUAGES` | — | Comma-separated list of languages or [two-letter codes](https://en.wikipedia.org/wiki/ISO_639-1) for TMDB posters. Uses TMDB's default image order when unset. |
| `ALWAYS_USE_TMDB` | `false` | Uses TMDB as the primary source for posters. Serves as a fallback for missing artwork in Jellyfin when disabled. |
| `SEASON_OVER_SERIES` | `false` | Prioritizes season posters over series posters for TV shows. |
| `TEXTLESS_POSTERS` | `false` | Prioritizes textless TMDB posters over language-specific posters. |
| `SEARCH_MUSICBRAINZ` | `true` | Searches MusicBrainz by artist and album title when IDs are missing in Jellyfin. |
| `ALWAYS_USE_COVERART` | `false` | Uses the Cover Art Archive as the primary source for album covers. Serves as a fallback for missing artwork in Jellyfin when disabled. |
| `RELEASE_OVER_GROUP` | `false` | Prioritizes [release](https://musicbrainz.org/doc/Release) artwork over [release group](https://musicbrainz.org/doc/Release_Group) artwork for music. |
| `MEDIA_TYPES` | `Movies, Shows, Music, LiveTV` | Comma-separated list of enabled media types. Ordered from highest to lowest display priority (`Movies`, `Shows`, `Music`, `LiveTV`). |
| `SHOW_JELLYFIN_LOGO` | `true` | Shows a small Jellyfin logo in the bottom right of the poster or album cover. |
| `SHOW_SERVER_NAME` | `false` | Shows your Jellyfin server name as the activity name instead of "Jellyfin". |
| `HIDE_MEDIA_TITLE` | `false` | Hides the media title from your Discord status using your server name or "Jellyfin". |
| `ARTIST_IN_STATUS` | `false` | Prioritizes the artist (and album) in your Discord status instead of the track name. |
| `IMDB_EXTERNAL_LINKS` | `false` | Prioritizes IMDb for external links over other metadata providers. |
| `SHOW_CLIENT_NAME` | `false` | Shows the Jellyfin client in the activity name (e.g., "Watching on Jellyfin with Odin") and when hovering over the poster. |
| `SHOW_CLIENT_LOGO` | `false` | Replaces the small Jellyfin logo with the logo of your client when it is recognized (Odin, Zappy, Infuse, Swiftfin, Streamyfin, Finamp, Moonfin, Findroid, Fladder, Feishin, Kodi, AIOStreams). Other clients keep the Jellyfin logo. Requires `SHOW_JELLYFIN_LOGO`. |
| `CUSTOM_POSTER_URL` | — | URL template containing `{imdb_id}` for custom movie and series posters (e.g., `https://btttr.cc/poster-n/imdb/poster-default/{imdb_id}.jpg?tag=none`). Falls back to the default poster if the image is unavailable. |
| `REVIEW_BUTTONS` | — | Comma-separated list of review sites shown as buttons for movies and shows (`imdb`, `tmdb`, `letterboxd`, `rottentomatoes`, `metacritic`, `trakt`). Each button opens the exact page of the movie or show, found via [Wikidata](https://www.wikidata.org/), or a search when the page is unknown. Discord displays at most 2 buttons. Letterboxd is for movies only. |
| `POLLING_RATE` | `5` | Interval in seconds to poll Jellyfin sessions, or the minimum delay between WebSocket events (if your Jellyfin server and reverse proxy support WebSockets). |
| `SEEK_THRESHOLD` | `10` | Playback jump in seconds required to resync Discord's elapsed timer when seeking. |
| `PAUSED_TIMEOUT` | `300` | Delay in seconds before clearing the activity when paused. Set to 0 to clear immediately. |
| `SESSION_TIMEOUT` | `2` | Delay in seconds before clearing the activity when the session stops. Smooths transitions between media items. |
| `STALE_GRACE_PERIOD` | `5` | Buffer in seconds to wait after media finishes before clearing a stale session. |
| `LOG_LEVEL` | `INFO` | Logging verbosity for the console (`DEBUG`, `VERBOSE`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`). |
| `LOG_LEVEL_FILE` | `DEBUG` | Logging verbosity for the log file. Accepts the same levels as `LOG_LEVEL`. |
| `LOG_MAX_BYTES` | `5242880` | Maximum size in bytes of a log file before rotating to a new one. |
| `LOG_MAX_FILES` | `3` | Maximum number of log files to keep before deleting the oldest. |
| `DISCORD_CLIENT_ID` | — | Custom Discord application client ID. Uses the built-in application when unset. |

## Command Line (Headless)

```bash
usage: jellyfin-rpc [-h] [-i PATH] [-l PATH] [-o KEY=VALUE] [--version]

options:
  -h, --help            show this help message and exit
  -i, --ini-path PATH   path to ini file
  -l, --log-path PATH   path to log file
  -o, --override KEY=VALUE
                        override configuration option (e.g., -o LOG_LEVEL=DEBUG)
  --version             show program version and exit
```

If not specified, the INI and log files are the ones listed in [Where Your Settings Are](#where-your-settings-are).

## Reporting a Problem

Set the log level to `DEBUG` (in **Settings** or with `LOG_LEVEL`) and attach the log when you open a [GitHub issue](https://github.com/mozak7726/JusticeRPC/issues).

## Building the App

> [!NOTE]
> For Linux builds, refer to the PyInstaller GitHub Actions workflow ([see here](../.github/workflows/pyinstaller.yaml)) and use the system Python installation, as `uv` does not currently include font support ([astral-sh/uv/issues/15668](https://github.com/astral-sh/uv/issues/15668)).

1. Install the [uv](https://docs.astral.sh/uv/getting-started/installation/) package manager.

    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```

2. Clone the GitHub repository.

    ```bash
    git clone https://github.com/mozak7726/JusticeRPC.git
    cd JusticeRPC
    ```

3. Build the standalone executable.

    ```bash
    uv run --all-extras pyinstaller main.spec
    ```
