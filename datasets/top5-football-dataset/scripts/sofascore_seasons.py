"""Pull detailed SofaScore player statistics for selected Big Five seasons."""
import json
import time
from pathlib import Path

import pandas as pd

from season_pull import BIG5, season_args, season_tag, write_csv

B = 'https://api.sofascore.com/api/v1'
TOURNAMENTS = dict(zip(BIG5, (17, 8, 23, 35, 34)))
OUT = Path('data/clean/sofascore_player_seasons.csv')
CACHE = Path('data/_cache')
KEY = ('league', 'season', 'player_id')


def get(url):
    import tls_requests

    for attempt in range(4):
        response = tls_requests.get(url, timeout=25)
        if response.status_code == 200:
            return response.json()
        if response.status_code == 404:
            return None
        if response.status_code not in {429, 500, 502, 503, 504}:
            break
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f'SofaScore returned HTTP {response.status_code} for {url}')


def read_roster(league, tag, tournament, season_id):
    path = CACHE / f'sofa_roster_{tournament}_{season_id}.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))

    roster = {}
    offset = 0
    while True:
        payload = get(f'{B}/unique-tournament/{tournament}/season/{season_id}/statistics'
                      f'?limit=100&offset={offset}&order=-rating'
                      '&accumulation=total&group=summary')
        results = (payload or {}).get('results')
        if results is None:
            raise ValueError(f'{league} {tag}: roster page at offset {offset} unavailable')
        for result in results:
            player = result.get('player') or {}
            team = result.get('team') or {}
            if player.get('id'):
                roster[player['id']] = {
                    'league': league, 'season': tag, 'tourn_id': tournament,
                    'season_id': season_id, 'player_id': player['id'],
                    'player': player.get('name'),
                    'team': (team.get('name') or '').removeprefix('FC ').strip(),
                    'position': player.get('position'),
                }
        if len(results) < 100:
            break
        offset += 100
        time.sleep(0.15)

    if not roster:
        raise ValueError(f'{league} {tag}: empty roster')
    rows = list(roster.values())
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows), encoding='utf-8')
    return rows


def read_statistics(meta):
    url = (f"{B}/player/{meta['player_id']}/unique-tournament/{meta['tourn_id']}"
           f"/season/{meta['season_id']}/statistics/overall")
    payload = get(url)
    stats = (payload or {}).get('statistics') or {}
    if stats:
        return {**meta, **{k: v for k, v in stats.items() if not isinstance(v, (dict, list))}}
    return None


def main():
    args = season_args(__doc__).parse_args()
    from fetch import pmap

    tags = [season_tag(year) for year in sorted(set(args.seasons))]
    roster = []
    for league, tournament in TOURNAMENTS.items():
        seasons = (get(f'{B}/unique-tournament/{tournament}/seasons') or {}).get('seasons', [])
        for tag in tags:
            label = f'{tag[:2]}/{tag[2:]}'
            matches = [season['id'] for season in seasons if label in season.get('name', '')]
            if len(matches) != 1:
                raise ValueError(f'{league} {label}: expected one season, got {len(matches)}')
            players = read_roster(league, tag, tournament, matches[0])
            roster.extend(players)
            print(f'{league} {label}: {len(players)} players', flush=True)

    previous = pd.read_csv(OUT, dtype={'season': str}, low_memory=False) if OUT.exists() else None
    rows = previous.to_dict('records') if previous is not None else []
    have = {tuple(row[k] for k in KEY) for row in rows}
    todo = [row for row in roster if tuple(row[k] for k in KEY) not in have]
    print(f'{len(todo)} player-seasons still to fetch', flush=True)

    def checkpoint(partial):
        if partial:
            write_csv(pd.DataFrame(rows + partial), OUT, index=False)

    fresh = pmap(read_statistics, todo, workers=8, label='players', every=200, on_batch=checkpoint)
    checkpoint(fresh)
    print(f'{len(fresh):,} new rows -> {OUT}', flush=True)
    if len(fresh) < len(todo):
        raise SystemExit(f'{len(todo) - len(fresh):,} requested player records were unavailable.')


if __name__ == '__main__':
    main()
