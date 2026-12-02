"""Import completed Big Five seasons from the worldfootballR and xGTables archives."""
from pathlib import Path
from shutil import copyfileobj
from urllib.request import urlopen

import pandas as pd

from season_pull import BIG5, merge_partitions, season_args, season_tag, write_csv

FBREF = ('https://github.com/JaseZiv/worldfootballR_data/releases/download/'
         'fb_big5_advanced_season_stats')
UNDERSTAT = 'https://www.xgtables.io/history'
LEAGUE = {league.split('-', 1)[1]: league for league in BIG5}
UNDERSTAT_LEAGUES = dict(zip(
    ('epl', 'la-liga', 'serie-a', 'bundesliga', 'ligue-1'), zip(BIG5, (1, 4, 2, 3, 5))
))
PLAYER = {('nation', ''): 'Nation', ('pos', ''): 'Pos',
          ('age', ''): 'Age', ('born', ''): 'Born'}
PERFORMANCE = {'Gls': 'Gls', 'Ast': 'Ast', 'G+A': 'G+A', 'G-PK': 'G_minus_PK',
               'PK': 'PK', 'PKatt': 'PKatt', 'CrdY': 'CrdY', 'CrdR': 'CrdR'}
STANDARD = {
    ('Playing Time', 'MP'): 'MP_Playing',
    ('Playing Time', 'Starts'): 'Starts_Playing',
    ('Playing Time', 'Min'): 'Min_Playing',
    ('Playing Time', '90s'): 'Mins_Per_90_Playing',
    **{('Performance', key): value for key, value in PERFORMANCE.items()},
    **{('Per 90 Minutes', key): value + '_Per' for key, value in
       {**{key: PERFORMANCE[key] for key in ('Gls', 'Ast', 'G+A', 'G-PK')},
        'G+A-PK': 'G+A_minus_PK'}.items()},
}
SHOOTING = {
    ('Standard', key): value + '_Standard' for key, value in {
        'Gls': 'Gls', 'Sh': 'Sh', 'SoT': 'SoT', 'SoT%': 'SoT_percent',
        'Sh/90': 'Sh_per_90', 'SoT/90': 'SoT_per_90', 'G/Sh': 'G_per_Sh',
        'G/SoT': 'G_per_SoT', 'PK': 'PK', 'PKatt': 'PKatt',
    }.items()
}
UNDERSTAT_COLUMNS = [
    'league', 'season', 'team', 'player', 'league_id', 'season_id', 'team_id',
    'player_id', 'position', 'matches', 'minutes', 'goals', 'xg', 'np_goals',
    'np_xg', 'assists', 'xa', 'shots', 'key_passes', 'yellow_cards', 'red_cards',
    'xg_chain', 'xg_buildup',
]


def cached_download(url, path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix('.part')
        try:
            with urlopen(url, timeout=60) as response, temp.open('wb') as output:
                copyfileobj(response, output)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    return path


def read_fbref(cache, asset, years, columns, *, teams=False):
    import pyreadr

    path = cached_download(f'{FBREF}/{asset}.rds', cache / f'{asset}.rds')
    raw = pyreadr.read_r(str(path))[None]
    raw = raw.loc[raw.Season_End_Year.isin([year + 1 for year in years])].copy()
    if teams:
        raw = raw.loc[raw.Team_or_Opponent.eq('team')].copy()
        raw['Url'] = raw['Url'].str.replace(r'^https?://[^/]+', '', regex=True)
    else:
        raw['Age'] = pd.to_numeric(raw.Age.astype(str).str.split('-').str[0], errors='coerce')

    keys = dict(league=raw.Comp.map(LEAGUE), season=(raw.Season_End_Year - 1).map(season_tag),
                team=raw.Squad)
    if not teams:
        keys['player'] = raw.Player
    frame = pd.DataFrame({key: raw[source] for key, source in columns.items()})
    frame.index = pd.MultiIndex.from_arrays(list(keys.values()), names=list(keys))
    if not frame.index.is_unique:
        raise ValueError(f'{asset}: duplicate keys in archive')
    coverage = frame.groupby(level=['league', 'season']).size()
    if set(coverage.index) != {(lg, season_tag(year)) for lg in BIG5 for year in years}:
        raise ValueError(f'{asset}: archive lacks a requested league-season')
    return frame


def read_understat(cache, year, team_ids):
    frames = []
    for slug, (league, league_id) in UNDERSTAT_LEAGUES.items():
        url = f'{UNDERSTAT}/{slug}/{year}/players.csv'
        path = cached_download(url, cache / f'{slug}-{year}.csv')
        raw = pd.read_csv(path)
        if (raw.empty or set(raw.provider) != {'Understat'} or set(raw.competition) != {slug}
                or set(raw.season) != {year} or not raw.player_id.is_unique):
            raise ValueError(f'{url}: unexpected season, source or player keys')
        frame = raw.rename(columns={'club': 'team', 'appearances': 'matches',
                                    'non_penalty_goals': 'np_goals', 'npxg': 'np_xg'})
        # Match soccerdata's convention for league totals spanning multiple clubs.
        frame['team'] = frame.team.str.split(',').str[0].str.strip()
        frame = frame.assign(league=league, season=season_tag(year), league_id=league_id,
                             season_id=year, team_id=frame.team.map(team_ids).astype('Int64'))
        frames.append(frame[UNDERSTAT_COLUMNS])
    return pd.concat(frames, ignore_index=True).sort_values(UNDERSTAT_COLUMNS[:4])


def main():
    parser = season_args(__doc__, default=None)
    parser.add_argument('--cache-dir', type=Path, default=Path('data/_cache/history'))
    args = parser.parse_args()
    years = sorted(set(args.seasons))

    understat_dir = Path('data/understat')
    understat_paths = {year: understat_dir / f'players_{season_tag(year)}.csv' for year in years}
    existing = [pd.read_csv(path, usecols=['team', 'team_id']) for path in
                sorted(understat_dir.glob('players_*.csv'))]
    ids = pd.concat(existing) if existing else pd.DataFrame(columns=['team', 'team_id'])
    ids = ids.dropna().drop_duplicates().drop_duplicates('team', keep=False)
    team_ids = ids.set_index('team').team_id
    understat = {path: read_understat(args.cache_dir, year, team_ids)
                 for year, path in understat_paths.items() if not path.exists()}

    tables = {
        Path('data/players/standard.csv'): read_fbref(
            args.cache_dir, 'big5_player_standard', years, {**PLAYER, **STANDARD}),
        Path('data/players/shooting.csv'): read_fbref(
            args.cache_dir, 'big5_player_shooting', years,
            {**PLAYER, ('90s', ''): 'Mins_Per_90', **SHOOTING}),
        Path('data/teams/standard.csv'): read_fbref(
            args.cache_dir, 'big5_team_standard', years,
            {('players_used', ''): 'Num_Players', ('Age', ''): 'Age', ('Poss', ''): 'Poss',
             **STANDARD, ('url', ''): 'Url'}, teams=True),
    }
    standard, shooting, teams = tables.values()
    if set(standard.index) != set(shooting.index):
        raise ValueError('Historical FBref standards and shooting have different player keys')
    if not set(standard.index.droplevel('player')) <= set(teams.index):
        raise ValueError('Historical FBref players reference clubs absent from the team table')

    outputs = {path: merge_partitions(path, frame, replace=False) for path, frame in tables.items()}
    for path, frame in outputs.items():
        write_csv(frame, path)
        print(f'{path}: {len(frame):,} rows')
    for path, frame in understat.items():
        write_csv(frame, path, index=False)
        print(f'{path}: {len(frame):,} rows')


if __name__ == '__main__':
    main()
