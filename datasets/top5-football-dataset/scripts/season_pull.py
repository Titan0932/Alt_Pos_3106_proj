"""Shared season parsing and CSV writing for league data pulls."""
import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

DEFAULT_YEARS = (2024, 2025)
BIG5 = ['ENG-Premier League', 'ESP-La Liga', 'ITA-Serie A',
        'GER-Bundesliga', 'FRA-Ligue 1']


def season_year(value):
    year = int(value)
    if year < 2000 or year > 2098:
        raise argparse.ArgumentTypeError('season start year must be between 2000 and 2098')
    return year


def season_args(description, default=DEFAULT_YEARS):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--seasons', type=season_year, nargs='+', default=default,
                        required=default is None, metavar='START_YEAR',
                        help='Starting calendar years, e.g. 2022 2023 for 2022/23 and 2023/24')
    return parser


def season_tag(year):
    return f'{year % 100:02d}{(year + 1) % 100:02d}'


def write_csv(frame, path, *, index=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        staged = Path(temp.name)
    try:
        frame.to_csv(staged, index=index)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def merge_partitions(path, new, *, replace):
    """Keep unrelated league-seasons in existing multi-header FBref tables."""
    if new.empty:
        raise ValueError(f'{path}: expected a nonempty table')
    if not path.exists():
        return new.sort_index()

    index = list(range(new.index.nlevels))
    header = list(range(new.columns.nlevels)) if new.columns.nlevels > 1 else 0
    previous = pd.read_csv(path, header=header, index_col=index, low_memory=False)
    previous.index = previous.index.set_levels(previous.index.levels[1].astype(str).str.zfill(4), level=1)
    new.index = new.index.set_levels(new.index.levels[1].astype(str).str.zfill(4), level=1)
    previous.columns = previous.columns.map(
        lambda levels: tuple('' if s.startswith('Unnamed: ') else s for s in levels)
        if isinstance(levels, tuple) else levels)
    previous.index.names = new.index.names
    if replace:
        previous = previous.loc[~previous.index.droplevel(index[2:]).isin(
            new.index.droplevel(index[2:]))]
    else:
        new = new.loc[~new.index.droplevel(index[2:]).isin(
            previous.index.droplevel(index[2:]))]
    return pd.concat([previous, new]).sort_index() if len(new) else previous
