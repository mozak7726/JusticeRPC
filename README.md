<!-- markdownlint-disable MD033 MD041 -->
<div align="center">
  <img alt="JusticeRPC Banner" src="images/docs/banner.png" width="600">
</div>

JusticeRPC updates your Discord status with what you're watching or listening to on your Jellyfin server. Make sure your desktop client for Discord is running and your [Activity Sharing](https://support.discord.com/hc/en-us/articles/7931156448919-Activity-Sharing-on-Discord-FAQ) settings are enabled.

JusticeRPC is a fork of [jellyfin-rpc](https://github.com/kennethsible/jellyfin-rpc) by Ken Sible. It comes with a new animated interface and adds four optional features:

- **Client name**: shows which Jellyfin client you're using (e.g., `Odin`, `Finamp` or `Jellyfin Web`).
- **Client logo**: replaces the small Jellyfin logo with your client's logo (e.g., Odin, Infuse or Swiftfin).
- **Custom posters**: uses posters from a custom URL based on the IMDb ID.
- **Review buttons**: adds up to 2 buttons linking to the movie or show on IMDb, TMDB, Letterboxd, Rotten Tomatoes, Metacritic or Trakt.

<p align="center">
  <img src="images/docs/discord_episode.png" alt="Discord Episode Activity with client name, client logo and review buttons" width="300" />
  <br />
  <img src="images/docs/discord_music.png" alt="Discord Music Activity with client name" width="300" />
</p>

## Installation

### Windows

1. Download `JusticeRPC-Windows.zip` from the [Releases](https://github.com/mozak7726/JusticeRPC/releases) page.
2. Extract the zip and open `Justice RPC.exe`. Keep the `_internal` folder next to it.
3. If SmartScreen blocks the app, select "More info" and then "Run anyway."

### From Source (Windows, macOS, Linux)

1. Install [Git](https://git-scm.com/downloads) and the [uv](https://docs.astral.sh/uv/getting-started/installation/) package manager.

2. Download the project.

    ```bash
    git clone https://github.com/mozak7726/JusticeRPC.git
    cd JusticeRPC
    ```

3. Run it with Discord open.

    ```bash
    uv run --extra gui python -m jellyfin_rpc.app  # desktop app
    uv run jellyfin-rpc                            # command line
    ```

Close any other Jellyfin RPC app before starting JusticeRPC, otherwise both will update your Discord status.

## The App

Since version 0.2.0, the app has a new interface with smooth animations and liquid glass tabs:

- **Home**: connection status (Discord, Jellyfin, TMDB), a preview of your Discord status with what you're playing right now, and the console.
- **Discord**: what your status shows, with a live preview that updates as you change a setting. When nothing is playing, the preview shows an example and cycles through the client logos.
- **Artwork**: search any movie or show to compare its 3 posters (Jellyfin, TMDB and custom). The one with the golden border is the one Discord shows.
- **Filters**: media types, and libraries or tags to hide from Discord (or the only ones to show).
- **Settings**: your server and Quick Connect, startup options, advanced options, and updates. When a new version is out, click **Install** and the app updates itself and reopens (Windows app only).

<p align="center">
  <img src="images/docs/justice_rpc_app.png" alt="JusticeRPC app, Discord page with the live preview" width="700" />
  <br />
  <img src="images/docs/justice_rpc_artwork.png" alt="JusticeRPC app, Artwork page with the poster comparison" width="700" />
</p>

## Using the New Features

Everything is set in the app, no need to edit any file:

- **Discord** page: turn on **Show Client Name** and **Use Client Logo Instead**, and pick up to 2 **Review Buttons**.
- **Artwork** page: turn on **Use Custom Posters**. The poster URL is filled in for you.

Changes are saved right away and apply even while connected.

> [!NOTE]
> Discord shows at most 2 buttons.

## Configuration

Jellyfin host can be either a public or local URL for your server. However, posters and album covers won't be retrievable from your Jellyfin server with a local URL (requires HTTPS and must be publicly accessible by Discord). In that case, Jellyfin RPC includes support for public metadata providers such as [TMDB](https://www.themoviedb.org/) and [MusicBrainz](https://musicbrainz.org/) (via the [Cover Art Archive](https://coverartarchive.org/)).

To sign in, open **Settings**, enter your server address and click **Quick Connect** ([what is Quick Connect?](https://jellyfin.org/docs/general/server/quick-connect/)). A code appears on the **Home** page: in Jellyfin, open your profile, then **Quick Connect**, and enter the code. To use an API key instead, go to the server dashboard, select **API Keys** under **Advanced**, and paste the key with your username in **Settings**.

Every setting is available in the app. The table below lists the matching INI keys, used by the command-line version. If you encounter any issues, set the log level to `DEBUG` (in **Settings** or the INI file) and include the log output when opening a [GitHub issue](https://github.com/mozak7726/JusticeRPC/issues).

> [!NOTE]
> TMDB can *optionally* be used to fetch posters for movies and TV shows. However, you must create a [TMDB account](https://www.themoviedb.org/signup/) and generate an [API key](https://developer.themoviedb.org/docs/getting-started). The Cover Art Archive can be used to fetch album covers without an API key.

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

## CLI Usage (Headless)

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

If not specified, configuration and log files default to the following directories:

- Windows: `%AppData%\Jellyfin RPC`
- macOS: `~/Library/Application Support/Jellyfin RPC`
- Linux: `~/.config/jellyfin-rpc`

## Building from Source

> [!NOTE]
> For Linux builds, refer to the PyInstaller GitHub Actions workflow ([see here](.github/workflows/pyinstaller.yaml)) and use the system Python installation, as `uv` does not currently include font support ([astral-sh/uv/issues/15668](https://github.com/astral-sh/uv/issues/15668)).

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
