"""Qt Quick (QML) mockup of the Justice RPC interface.

It does not send anything to Discord. It reads your Jellyfin server (with your usual
config) to show its real name and what is playing, and it can look up any movie or show
to compare its posters.

Run from the project folder:
    uv run --extra gui python prototype/demo.py
"""

import os
import sys
import threading
from contextlib import suppress
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from jellyfin_rpc.main import (
    CLIENT_LOGOS,
    build_auth_header,
    get_default_paths,
    get_device_id,
    load_config,
)

ROOT = Path(__file__).resolve().parent.parent
POLL_SECONDS = 5
TICKS_PER_SECOND = 10_000_000
DEFAULT_POSTER_URL = 'https://btttr.cc/poster-n/imdb/poster-default/{imdb_id}.jpg?tag=none'
IMDB_SUGGEST_URL = 'https://v3.sg.media-imdb.com/suggestion/{letter}/{query}.json'
IMDB_KINDS = {'movie': 'Movie', 'tvSeries': 'Series', 'tvMiniSeries': 'Mini-series'}


def client_key(client: str) -> str:
    lowered = client.lower()
    for keyword, logo in CLIENT_LOGOS.items():
        if keyword in lowered:
            return logo
    return ''


class Bridge(QObject):
    """Talks to Jellyfin, IMDb and TMDB in background threads and exposes results to QML."""

    changed = Signal()
    searchChanged = Signal()
    _result = Signal(object)
    _search_done = Signal(object)
    _compare_done = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._connected = False
        self._server_name = ''
        self._now_playing: dict[str, Any] = {}
        self._search_results: list[dict[str, Any]] = []
        self._comparison: dict[str, Any] = {}
        self._search_token = 0
        self._compare_token = 0
        self._poster_cache: dict[str, dict[str, Any]] = {}
        self._host_lock = threading.Lock()
        self._resolved_host = ''
        self._user_id = ''

        self._result.connect(self._apply)
        self._search_done.connect(self._apply_search)
        self._compare_done.connect(self._apply_compare)

        self._load_settings()
        if self._ready and os.getenv('JUSTICE_DEMO_OFFLINE') != '1':
            threading.Thread(target=self._loop, daemon=True).start()

    # ---------- Properties read by QML ----------

    @Property(bool, notify=changed)
    def connected(self) -> bool:
        return self._connected

    @Property(str, notify=changed)
    def serverName(self) -> str:
        return self._server_name

    @Property('QVariantMap', notify=changed)
    def nowPlaying(self) -> dict[str, Any]:
        return self._now_playing

    @Property('QVariantList', notify=searchChanged)
    def searchResults(self) -> list[dict[str, Any]]:
        return self._search_results

    @Property('QVariantMap', notify=searchChanged)
    def comparison(self) -> dict[str, Any]:
        return self._comparison

    # ---------- Actions called by QML ----------

    @Slot(str)
    def search(self, query: str) -> None:
        self._search_token += 1
        query = query.strip()
        if len(query) < 2:
            self._search_results = []
            self.searchChanged.emit()
            return
        token = self._search_token
        threading.Thread(target=self._do_search, args=(query, token), daemon=True).start()

    @Slot('QVariantMap')
    def compare(self, entry: dict[str, Any]) -> None:
        self._compare_token += 1
        self._comparison = {**entry, 'loading': True}
        self._search_results = []
        self.searchChanged.emit()
        token = self._compare_token
        threading.Thread(target=self._do_compare, args=(dict(entry), token), daemon=True).start()

    @Slot()
    def clearComparison(self) -> None:
        self._compare_token += 1
        self._comparison = {}
        self.searchChanged.emit()

    # ---------- Results coming back from the threads ----------

    def _apply(self, result: dict[str, Any]) -> None:
        self._connected = result['connected']
        self._server_name = result['server'] or self._server_name
        self._now_playing = result['now']
        self.changed.emit()

    def _apply_search(self, result: tuple[int, list[dict[str, Any]]]) -> None:
        token, results = result
        if token == self._search_token:
            self._search_results = results
            self.searchChanged.emit()

    def _apply_compare(self, result: tuple[int, dict[str, Any]]) -> None:
        token, comparison = result
        if token == self._compare_token:
            self._comparison = comparison
            self.searchChanged.emit()

    # ---------- Settings ----------

    def _load_settings(self) -> None:
        self._ready = False
        self._username = ''
        self._custom_template = DEFAULT_POSTER_URL
        self._tmdb_key = ''
        self._tmdb_language = ''
        self._http = requests.Session()
        ini_path, _ = get_default_paths()
        if not os.path.isfile(ini_path):
            return
        config = load_config(ini_path)
        self._host = config.get('JELLYFIN_HOST', '').rstrip('/')
        api_key = config.get('JELLYFIN_API_KEY', '')
        self._username = config.get('JELLYFIN_USERNAME', '')
        self._custom_template = config.get('CUSTOM_POSTER_URL', '').strip() or DEFAULT_POSTER_URL
        self._tmdb_key = config.get('TMDB_API_KEY', '').strip()
        languages = [lang.strip() for lang in config.get('TMDB_LANGUAGES', '').split(',')]
        self._tmdb_language = next((lang for lang in languages if lang), '')
        if not self._host or not api_key:
            return
        self._http.headers.update(
            {
                'Accept': 'application/json',
                'Authorization': build_auth_header(get_device_id(config), api_key),
            }
        )
        self._ready = True

    def _base(self) -> str:
        with self._host_lock:
            if not self._resolved_host:
                self._resolved_host = self._resolve_host(self._http, self._host)
            return self._resolved_host

    @staticmethod
    def _resolve_host(http: requests.Session, host: str) -> str:
        if host.startswith(('http://', 'https://')):
            return host
        for protocol in ('https://', 'http://'):
            try:
                http.get(f'{protocol}{host}/System/Info/Public', timeout=5)
                return f'{protocol}{host}'
            except requests.RequestException:
                continue
        return f'http://{host}'

    # ---------- Now playing (polling) ----------

    def _loop(self) -> None:
        server_name = ''
        stop = threading.Event()
        while not stop.wait(0 if not server_name else POLL_SECONDS):
            try:
                if not server_name:
                    info = self._http.get(f'{self._base()}/System/Info', timeout=5).json()
                    server_name = info.get('ServerName', '')
                sessions = self._http.get(f'{self._base()}/Sessions', timeout=5).json()
                now = self._pick_session(sessions)
                self._result.emit({'connected': True, 'server': server_name, 'now': now})
            except (requests.RequestException, ValueError):
                self._result.emit({'connected': False, 'server': '', 'now': {}})
                stop.wait(POLL_SECONDS)

    def _pick_session(self, sessions: list[dict[str, Any]]) -> dict[str, Any]:
        playing = [
            s
            for s in sessions
            if s.get('UserName') == self._username and s.get('NowPlayingItem', {}).get('Id')
        ]
        if not playing:
            return {}
        playing.sort(key=lambda s: s.get('PlayState', {}).get('IsPaused', False))
        session = playing[0]
        item = session['NowPlayingItem']
        play_state = session.get('PlayState', {})
        media_type = item.get('Type', '')
        client = str(session.get('Client') or '')

        title = item.get('Name', '')
        subtitle = ' • '.join(item.get('Genres', [])[:3])
        kind = 'Watching'
        if media_type == 'Episode':
            title = item.get('SeriesName', title)
            season, episode = item.get('ParentIndexNumber'), item.get('IndexNumber')
            prefix = f'S{season} • E{episode}' if season and episode else ''
            subtitle = f'{prefix} — {item.get("Name", "")}' if prefix else item.get('Name', '')
        elif media_type == 'Audio':
            kind = 'Listening to'
            subtitle = ', '.join(item.get('Artists', [])) or item.get('Album', '')

        return {
            'title': title,
            'subtitle': subtitle,
            'kind': kind,
            'type': media_type,
            'client': client,
            'clientKey': client_key(client),
            'position': int(play_state.get('PositionTicks', 0) / TICKS_PER_SECOND),
            'runtime': int(item.get('RunTimeTicks', 0) / TICKS_PER_SECOND),
            'paused': bool(play_state.get('IsPaused', False)),
            **self._session_posters(item),
        }

    def _session_posters(self, item: dict[str, Any]) -> dict[str, Any]:
        media_type = item.get('Type', '')
        jellyfin_id = item.get('SeriesId') or item.get('AlbumId') or item['Id']
        if jellyfin_id in self._poster_cache:
            return self._poster_cache[jellyfin_id]
        ids: dict[str, str] = {}
        if media_type == 'Movie':
            ids = item.get('ProviderIds', {})
        elif media_type == 'Episode' and item.get('SeriesId'):
            ids = self._item_ids(item['SeriesId'])
        posters = self._posters_for(
            imdb_id=ids.get('Imdb', ''),
            tmdb_id=ids.get('Tmdb', ''),
            title=item.get('SeriesName') or item.get('Name', ''),
            is_series=media_type == 'Episode',
            jellyfin_id=jellyfin_id,
            with_external=media_type in ('Movie', 'Episode'),
        )
        self._poster_cache[jellyfin_id] = posters
        return posters

    # ---------- Search and comparison ----------

    def _do_search(self, query: str, token: int) -> None:
        results: list[dict[str, Any]] = []
        url = IMDB_SUGGEST_URL.format(letter=query[0].lower(), query=quote(query.lower()))
        with suppress(requests.RequestException, ValueError):
            data = requests.get(url, timeout=8).json()
            for entry in data.get('d', []):
                kind = IMDB_KINDS.get(entry.get('qid', ''))
                if not kind or not str(entry.get('id', '')).startswith('tt'):
                    continue
                image = entry.get('i', {}).get('imageUrl', '')
                results.append(
                    {
                        'id': entry['id'],
                        'title': entry.get('l', ''),
                        'year': str(entry.get('y', '')),
                        'kind': kind,
                        'thumb': image.replace('._V1_.jpg', '._V1_UX120_.jpg') if image else '',
                    }
                )
        self._search_done.emit((token, results[:6]))

    def _do_compare(self, entry: dict[str, Any], token: int) -> None:
        posters = self._posters_for(
            imdb_id=entry.get('id', ''),
            tmdb_id='',
            title=entry.get('title', ''),
            is_series=entry.get('kind') != 'Movie',
            jellyfin_id='',
            with_external=True,
        )
        self._compare_done.emit((token, {**entry, **posters, 'loading': False}))

    def _posters_for(
        self,
        imdb_id: str,
        tmdb_id: str,
        title: str,
        is_series: bool,
        jellyfin_id: str,
        with_external: bool,
    ) -> dict[str, Any]:
        posters: dict[str, Any] = {
            'posterJellyfin': '',
            'posterTmdb': '',
            'posterCustom': '',
            'jfPublic': False,
            'inLibrary': False,
            'hasTmdbKey': bool(self._tmdb_key),
        }
        if self._ready:
            with suppress(requests.RequestException, ValueError, KeyError, IndexError):
                base = self._base()
                posters['jfPublic'] = base.startswith('https://')
                jellyfin_id = jellyfin_id or self._find_in_library(title, imdb_id, is_series)
                if jellyfin_id:
                    posters['inLibrary'] = True
                    posters['posterJellyfin'] = (
                        f'{base}/Items/{jellyfin_id}/Images/Primary?maxHeight=450'
                    )
        if not with_external:
            return posters

        if imdb_id and '{imdb_id}' in self._custom_template:
            url = self._custom_template.replace('{imdb_id}', imdb_id)
            with suppress(requests.RequestException):
                response = requests.get(url, timeout=8)
                if response.ok and response.headers.get('Content-Type', '').startswith('image/'):
                    posters['posterCustom'] = url

        if self._tmdb_key and (tmdb_id or imdb_id):
            params = {'api_key': self._tmdb_key}
            if self._tmdb_language:
                params['language'] = self._tmdb_language
            with suppress(requests.RequestException, ValueError, IndexError):
                if tmdb_id:
                    kind = 'tv' if is_series else 'movie'
                    url = f'https://api.themoviedb.org/3/{kind}/{tmdb_id}'
                    path = requests.get(url, params=params, timeout=8).json().get('poster_path')
                else:
                    url = f'https://api.themoviedb.org/3/find/{imdb_id}'
                    found = requests.get(
                        url, params={**params, 'external_source': 'imdb_id'}, timeout=8
                    ).json()
                    matches = found.get('tv_results' if is_series else 'movie_results', [])
                    path = matches[0].get('poster_path') if matches else None
                if path:
                    posters['posterTmdb'] = f'https://image.tmdb.org/t/p/w342{path}'
        return posters

    def _jellyfin_user_id(self) -> str:
        if not self._user_id:
            users = self._http.get(f'{self._base()}/Users', timeout=5).json()
            self._user_id = next((u['Id'] for u in users if u.get('Name') == self._username), '')
        return self._user_id

    def _find_in_library(self, title: str, imdb_id: str, is_series: bool) -> str:
        user_id = self._jellyfin_user_id()
        if not user_id or not title:
            return ''
        response = self._http.get(
            f'{self._base()}/Users/{user_id}/Items',
            params={
                'searchTerm': title,
                'IncludeItemTypes': 'Series' if is_series else 'Movie',
                'Recursive': 'true',
                'Fields': 'ProviderIds',
                'Limit': 25,
            },
            timeout=8,
        )
        items = response.json().get('Items', [])
        for item in items:
            if imdb_id and item.get('ProviderIds', {}).get('Imdb') == imdb_id:
                return str(item['Id'])
        for item in items:
            if item.get('Name', '').lower() == title.lower():
                return str(item['Id'])
        return ''

    def _item_ids(self, item_id: str) -> dict[str, str]:
        with suppress(requests.RequestException, ValueError, IndexError, KeyError):
            user_id = self._jellyfin_user_id()
            response = self._http.get(f'{self._base()}/Users/{user_id}/Items/{item_id}', timeout=5)
            return dict(response.json().get('ProviderIds', {}))
        return {}


def main() -> int:
    app = QGuiApplication(sys.argv)
    QQuickStyle.setStyle('Basic')
    app.setWindowIcon(QIcon(str(ROOT / 'images' / 'icons' / 'icon.png')))

    bridge = Bridge()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('imagesDir', (ROOT / 'images').as_uri())
    engine.rootContext().setContextProperty('bridge', bridge)
    engine.load(Path(__file__).with_name('Main.qml'))
    if not engine.rootObjects():
        return 1

    # Optional: --shot <folder> saves screenshots of each page, then quits (for testing)
    if '--shot' in sys.argv:
        out = Path(sys.argv[sys.argv.index('--shot') + 1])
        window = engine.rootObjects()[0]
        steps: list[tuple[int, Any]] = [(1500, lambda: window.setProperty('connState', 2))]
        for i, name in enumerate(['home', 'discord', 'artwork', 'filters', 'settings']):
            t = 2500 + i * 1300
            steps.append((t, lambda i=i: window.setProperty('page', i)))
            steps.append(
                (t + 1100, lambda n=name: window.grabWindow().save(str(out / f'qml_{n}.png')))
            )
        steps.append((2500 + 5 * 1300 + 200, app.quit))
        for delay, action in steps:
            QTimer.singleShot(delay, action)

    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
