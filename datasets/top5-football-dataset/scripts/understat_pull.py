"""Pull Understat player-season expected goals data for the Big Five leagues."""
from pathlib import Path

from season_pull import BIG5, season_args, season_tag, write_csv


def main():
    args = season_args(__doc__).parse_args()
    import soccerdata as sd

    for year in sorted(set(args.seasons)):
        tag = season_tag(year)
        reader = sd.Understat(leagues=BIG5, seasons=f'{year}-{year + 1}',
                              data_dir=Path('data/_cache/Understat'))
        df = reader.read_player_season_stats()
        if (df.empty or set(df.index.get_level_values('league')) != set(BIG5)
                or set(df.index.get_level_values('season').astype(str)) != {tag}):
            raise ValueError(f'{tag}: Understat returned incomplete league-season coverage')
        path = Path(f'data/understat/players_{tag}.csv')
        write_csv(df, path)
        print(f'{tag}: {len(df):,} rows -> {path}')


if __name__ == '__main__':
    main()
