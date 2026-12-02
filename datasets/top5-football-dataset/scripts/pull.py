"""Pull FBref season stats for the Big Five, Portugal and the Netherlands."""
from pathlib import Path

import pandas as pd

from season_pull import BIG5, merge_partitions, season_args, season_tag, write_csv

CACHE = Path('data/_cache')
EXTRA = ['POR-Primeira Liga', 'NED-Eredivisie']


def main():
    args = season_args(__doc__).parse_args()
    from fbref_full import FBref, FULL_TYPES

    years = sorted(set(args.seasons))
    seasons = [f'{year}-{year + 1}' for year in years]
    readers = [
        (FBref(leagues='Big 5 European Leagues Combined', seasons=seasons, data_dir=CACHE), BIG5),
        (FBref(leagues=EXTRA, seasons=seasons, data_dir=CACHE), EXTRA),
    ]

    def pull(path, method, *parameters):
        frames = []
        for reader, leagues in readers:
            frame = getattr(reader, method)(*parameters)
            # Several advanced team tables exist for the Big Five only.
            optional = (leagues == EXTRA and method == 'read_team_season_stats'
                        and parameters[0] not in {'standard', 'shooting', 'keeper', 'misc'})
            expected = {(league, season_tag(year)) for league in leagues for year in years}
            if not optional and (frame.empty or set(zip(
                    frame.index.get_level_values('league'),
                    frame.index.get_level_values('season').astype(str))) != expected):
                raise ValueError(f'{path}: incomplete league-season coverage')
            if not frame.empty:
                frames.append(frame)
        combined = merge_partitions(path, pd.concat(frames), replace=True)
        write_csv(combined, path)
        print(f'[OK] {path}: {combined.shape}', flush=True)

    # Fetch the required table first so an unavailable source fails early.
    pull(Path('data/players/standard.csv'), 'read_player_season_stats', 'standard')
    failures = []
    for kind, method in [('players', 'read_player_season_stats'),
                         ('teams', 'read_team_season_stats')]:
        for stat in FULL_TYPES:
            if kind == 'players' and stat == 'standard':
                continue
            path = Path(f'data/{kind}/{stat}.csv')
            try:
                pull(path, method, stat)
            except Exception as exc:
                failures.append(path)
                print(f'[FAIL] {path}: {exc}', flush=True)
    try:
        pull(Path('data/schedule/matches.csv'), 'read_schedule')
    except Exception as exc:
        failures.append(Path('data/schedule/matches.csv'))
        print(f'[FAIL] schedule: {exc}', flush=True)
    if failures:
        raise SystemExit('Some FBref tables could not be refreshed.')


if __name__ == '__main__':
    main()
