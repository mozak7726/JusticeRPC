<!-- markdownlint-disable MD033 MD041 -->
<div align="center">
  <img alt="JusticeRPC Banner" src="images/docs/banner.png" width="600">
</div>

JusticeRPC shows what you're watching or listening to on Jellyfin in your Discord status. It's a fork of [jellyfin-rpc](https://github.com/kennethsible/jellyfin-rpc) with a new animated app and four extra options:

- **Client name**: shows the app you're watching with (e.g., "Watching on Jellyfin with Odin").
- **Client logo**: replaces the small Jellyfin logo with your app's logo (Odin, Infuse, Swiftfin…).
- **Custom posters**: uses posters from a custom URL based on the IMDb ID.
- **Review buttons**: up to 2 buttons to the movie or show on IMDb, TMDB, Letterboxd, Rotten Tomatoes, Metacritic or Trakt.

<p align="center">
  <img src="images/docs/discord_episode.png" alt="Discord status with client name, client logo and review buttons" width="300" />
  <br />
  <img src="images/docs/justice_rpc_app.png" alt="JusticeRPC app with the live preview of the Discord status" width="700" />
</p>

## Installation

1. Download `JusticeRPC-Windows.zip` from [Releases](https://github.com/mozak7726/JusticeRPC/releases).
2. Extract it and open `Justice RPC.exe` (keep the `_internal` folder next to it). If SmartScreen blocks it, select **More info** > **Run anyway**.
3. In **Settings**, enter your server address and click **Quick Connect**, then enter the code shown on **Home** in Jellyfin (your profile > **Quick Connect**).

Keep Discord open with [Activity Sharing](https://support.discord.com/hc/en-us/articles/7931156448919-Activity-Sharing-on-Discord-FAQ) on, and close any other Jellyfin RPC app. Updates install from the app (**Settings** > **Install**).

On macOS or Linux, run it from source with [uv](https://docs.astral.sh/uv/getting-started/installation/):

```bash
git clone https://github.com/mozak7726/JusticeRPC.git
cd JusticeRPC
uv run --extra gui python -m jellyfin_rpc.app
```

## Documentation

[Configuration](docs/CONFIGURATION.md): every setting, where the files are, posters with a local server, the command-line version, and how to build the app.

## Credits

- [jellyfin-rpc](https://github.com/kennethsible/jellyfin-rpc) by Ken Sible, the project JusticeRPC is based on.
- [Jellyfin](https://jellyfin.org/) and [Discord](https://discord.com/), whose APIs make this possible.
- Posters and metadata from [TMDB](https://www.themoviedb.org/), [MusicBrainz](https://musicbrainz.org/), the [Cover Art Archive](https://coverartarchive.org/), [Wikidata](https://www.wikidata.org/) and [IMDb](https://www.imdb.com/) search. Default custom posters from [btttr.cc](https://btttr.cc/).
- Built with [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/), [pypresence](https://github.com/qwertyquerty/pypresence), [aiohttp](https://github.com/aio-libs/aiohttp), [Requests](https://github.com/psf/requests) and [PyInstaller](https://pyinstaller.org/).

<img src="https://www.themoviedb.org/assets/2/v4/logos/v2/blue_short-8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c.svg" alt="TMDB logo" width="120" />

This product uses the TMDB API but is not endorsed or certified by TMDB.

## License

JusticeRPC is released under the [MIT License](LICENSE), like the original project.

PySide6 and Qt are used under the [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.html); the Windows app includes them as separate, unmodified libraries in the `_internal` folder. Other libraries keep their own licenses.

JusticeRPC isn't affiliated with or endorsed by Jellyfin, Discord, TMDB, IMDb, MusicBrainz or the client apps it recognizes. Client logos, the banner artwork and other trademarks belong to their respective owners and are used only to identify them.
