"""Backfill Big Five historical SofaScore, FBref and SoFIFA fields from archives."""
from pathlib import Path
import argparse
import re

import pandas as pd

from pull_history import PLAYER, cached_download, read_fbref
from season_pull import merge_partitions, write_csv

YEARS = (2022, 2023)
CACHE = Path('data/_cache/history')
RAW_GITHUB = 'https://raw.githubusercontent.com'
SOFA_ARCHIVE = (
    f'{RAW_GITHUB}/pablo29llori/TFM/67afa58485e6605b52dd8117341385cdcbe2571b'
    '/data/raw/sofascore'
)
FIFA_23 = (
    f'{RAW_GITHUB}/MithileshAnavkar/FOOTEM/d361b4fe145054d973b0b6f0dcedbab9cbdb9a5a'
    '/Data/players_fifa23.csv'
)
FIFA_24 = (
    f'{RAW_GITHUB}/stephensoccer/EA-Sports-FC-24-Players-Data/'
    'fa16d9bd06b5afd9c56fc8a1f282ece855a9edde/FC%2024%20Players%20Data.csv'
)
FC24_POSITION = (
    f'{RAW_GITHUB}/07fahim/Top-FIFA-Players-Analysis-2012-2025/'
    'c45bc8c469cafbba3f908060a8d1c1488c3b3ba9/data/scraped/fifa_players_fc_24.csv'
)
COUNTRIES = {
    'england': ('ENG-Premier League', 17),
    'spain': ('ESP-La Liga', 8),
    'italy': ('ITA-Serie A', 23),
    'germany': ('GER-Bundesliga', 35),
    'france': ('FRA-Ligue 1', 34),
}
SOFA_KEY = ['league', 'season', 'player_id']
FIFA_ARCHIVE = Path('data/clean/sofifa_player_seasons.csv')
FIFA_SNAPSHOT = Path('data/clean/sofifa_players.csv')

FIFA23_COLUMNS = {
    'ID': 'id', 'Name': 'short_name', 'FullName': 'player', 'Club': 'team',
    'Overall': 'overall_rating', 'BestPosition': 'best_position',
    'ClubJoined': 'contract_start', 'ContractUntil': 'contract_end',
    'ValueEUR': 'value_eur', 'WageEUR': 'wage_eur', 'ReleaseClause': 'release_clause_eur',
    'PreferredFoot': 'foot', 'IntReputation': 'international_reputation',
    'PaceTotal': 'pace_diving', 'ShootingTotal': 'shooting_handling',
    'PassingTotal': 'passing_kicking', 'DribblingTotal': 'dribbling_reflexes',
    'DefendingTotal': 'defending_pace', 'PhysicalityTotal': 'physical_positioning',
    'Positioning': 'attack_position', 'Marking': 'defensive_awareness',
}
FIFA24_COLUMNS = {
    'player_id': 'id', 'name': 'player', 'club_name': 'team',
    'club_contract_valid_until': 'contract_end', 'height_cm': 'height', 'weight_kg': 'weight',
    'preferred_foot': 'foot', 'positioning': 'attack_position', 'play_styles': 'playstyles',
}


def read_sofa(cache, current):
    current = current.copy()
    current['season'] = current.season.astype(str)
    frames = []
    required = {'goals', 'minutesPlayed', 'clearances', 'interceptions', 'accuratePasses'}
    for country, (league, tournament) in COUNTRIES.items():
        for tag in ('2223', '2324'):
            file = cached_download(f'{SOFA_ARCHIVE}/df_{country}_{tag}.csv',
                                   cache / f'sofa_{country}_{tag}.csv')
            frame = pd.read_csv(file, low_memory=False).rename(columns={'player id': 'player_id'})
            if (set(frame.data_country) != {country} or set(frame.data_season.astype(str)) != {tag}
                    or frame.player_id.isna().any() or not frame.player_id.is_unique
                    or not required <= set(frame)
                    or frame[list(required)].isna().any().any()):
                raise ValueError(f'{file}: incomplete data or unexpected player keys')
            frame = frame.assign(league=league, tourn_id=tournament, season=tag)
            frames.append(frame.reindex(columns=current.columns))
    fresh = pd.concat(frames, ignore_index=True)
    # The archive does not replace a row from the direct pull.
    return pd.concat([current, fresh], ignore_index=True).drop_duplicates(SOFA_KEY)


def fifa23(cache):
    file = cached_download(FIFA_23, cache / 'sofifa23.csv')
    raw = pd.read_csv(file, low_memory=False).drop_duplicates()
    # The feed uses CamelCase for the attribute headings.
    headings = {key: FIFA23_COLUMNS.get(key, re.sub(r'(?<=[a-z])(?=[A-Z])', '_', key).lower())
                for key in raw.columns}
    headings.update({'FKAccuracy': 'fk_accuracy', 'GKDiving': 'gk_diving',
                     'GKHandling': 'gk_handling', 'GKKicking': 'gk_kicking',
                     'GKPositioning': 'gk_positioning', 'GKReflexes': 'gk_reflexes'})
    return raw.rename(columns=headings).assign(season='2223', edition='FIFA 23')


def decoded(value):
    # A few cells use Latin-1 while the remaining non-ASCII cells contain UTF-8.
    try:
        return value.encode('latin-1').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


def euros(series):
    value = series.astype('string').str.extract(r'^€?([\d.]+)\s*([MK]?)$')
    scale = value[1].map({'': 1, 'K': 1000, 'M': 1000000})
    return pd.to_numeric(value[0], errors='coerce').mul(scale)


def fifa24(cache):
    file = cached_download(FIFA_24, cache / 'sofifa24.csv')
    raw = pd.read_csv(file, encoding='latin-1', low_memory=False).drop_duplicates()
    raw = raw.rename(columns=FIFA24_COLUMNS)
    for key in ('player', 'team', 'playstyles'):
        raw[key] = raw[key].map(decoded, na_action='ignore')
    born = pd.to_datetime(raw.dob, format='%m/%d/%Y', errors='coerce')
    joined = pd.to_datetime(raw.club_joined, format='%m/%d/%Y', errors='coerce')
    age = 2023 - born.dt.year - (born.dt.month * 100 + born.dt.day).gt(801)
    styles = raw.playstyles.str.split(',')
    raw = raw.assign(season='2324', edition='EA FC 24', born=born.dt.year, age=age,
                     playstyles=styles.str.join(' '), number_of_playstyles=styles.str.len(),
                     contract_start=joined.dt.year,
                     joined=joined.dt.strftime('%Y-%m-%d'),
                     growth=raw.potential - raw.overall_rating,
                     contract_end=pd.to_numeric(raw.contract_end, errors='coerce'))
    raw = raw.loc[joined.isna() | joined.lt(pd.Timestamp('2024-07-01'))].copy()
    for key in ('value', 'wage', 'release_clause'):
        raw[f'{key}_eur'] = euros(raw[key])
    file = cached_download(FC24_POSITION, cache / 'fc24-short.csv')
    roles = pd.read_csv(file, low_memory=False).drop_duplicates()
    if set(roles['FIFA Version Name']) != {'FC 24'}:
        raise ValueError('Expected FC 24 for the position supplement')
    roles['id'] = pd.to_numeric(roles['Profile URL'].str.extract(r'/player/(\d+)/')[0])
    roles = roles.rename(columns={
        'Best position': 'best_position', 'Pace / Diving': 'pace_diving',
        'Shooting / Handling': 'shooting_handling', 'Pacing / Kicking': 'passing_kicking',
        'Dribbling / Reflexes': 'dribbling_reflexes', 'Defending / Pace': 'defending_pace',
        'Physical / Positioning': 'physical_positioning',
    })
    role_fields = ['id', 'best_position', 'pace_diving', 'shooting_handling', 'passing_kicking',
                   'dribbling_reflexes', 'defending_pace', 'physical_positioning']
    return raw.merge(roles[role_fields].drop_duplicates().drop_duplicates('id', keep=False),
                     how='left', on='id', validate='1:1')


def read_fifa(cache, template):
    keep = ['season', 'edition', 'born', 'short_name'] + list(template.columns)
    keep = [field for field in keep if field not in {'league', 'surname_key', 'blank'}]
    frames = []
    for frame in (fifa23(cache), fifa24(cache)):
        if frame.id.isna().any() or not frame.id.is_unique:
            raise ValueError('Archive should contain one roster record per player ID')
        for key in ('gk_positioning', 'skill_moves', 'weak_foot'):
            frame[key] = pd.to_numeric(frame[key], errors='coerce')
        for key, suffix in [('height', 'cm'), ('weight', 'kg')]:
            frame[key] = frame[key].astype('Int64').astype('string') + suffix
        frames.append(frame.reindex(columns=keep).dropna(axis=1, how='all'))
    return pd.concat(frames, ignore_index=True)


def fbref_tables(cache):
    common = {**PLAYER, ('90s', ''): 'Mins_Per_90'}
    misc = {('Performance', item): item for item in
            ('CrdY', 'CrdR', '2CrdY', 'Fls', 'Fld', 'Off', 'Crs', 'Int', 'TklW',
             'PKwon', 'PKcon', 'OG')}
    defense = {('Tackles', item): f'{item}_Tackles' for item in
               ('Tkl', 'TklW', 'Def 3rd', 'Mid 3rd', 'Att 3rd')}
    defense.update({
        ('Challenges', 'Tkl'): 'Tkl_Challenges', ('Challenges', 'Att'): 'Att_Challenges',
        ('Challenges', 'Tkl%'): 'Tkl_percent_Challenges', ('Challenges', 'Lost'): 'Lost_Challenges',
        **{('Blocks', item): f'{item}_Blocks' for item in ('Blocks', 'Sh', 'Pass')},
        **{(item, ''): item for item in ('Int', 'Tkl+Int', 'Clr', 'Err')},
    })
    return [
        (Path(f'data/players/{stat}.csv'),
         read_fbref(cache, f'big5_player_{stat}', YEARS, {**common, **fields}))
        for stat, fields in [('misc', misc), ('defense', defense)]
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-dir', type=Path, default=CACHE)
    cache = parser.parse_args().cache_dir
    sofa_path = Path('data/clean/sofascore_player_seasons.csv')
    sofa = read_sofa(cache, pd.read_csv(sofa_path, low_memory=False))
    fifa = read_fifa(cache, pd.read_csv(FIFA_SNAPSHOT, nrows=0))
    outputs = [(path, merge_partitions(path, frame, replace=False))
               for path, frame in fbref_tables(cache)]
    for path, frame in outputs:
        write_csv(frame, path)
        print(f'{path}: {len(frame):,} rows')
    for path, frame in [(sofa_path, sofa), (FIFA_ARCHIVE, fifa)]:
        write_csv(frame, path, index=False)
        print(f'{path}: {len(frame):,} rows')


if __name__ == '__main__':
    main()
