"""Merge every source into one player-season dataset, ready for publication.

Spine = scout_base (FBref basics + Understat xG), joined to SofaScore
season aggregates (defensive/passing detail) and SoFIFA (value, contract, pace).
Reports match rates at each step; no silent joins.
Output: data/master/player_seasons.csv
"""
from pathlib import Path
import pandas as pd

from season_pull import DEFAULT_YEARS, season_tag
from source_identity import attach_season_stats, canon_team, ikey, norm, provider_names

OUT = Path('data/master')
OUT.mkdir(parents=True, exist_ok=True)



# ---------- 1. spine: FBref + Understat ----------
base = pd.read_csv('data/clean/scout_base.csv', low_memory=False)
base['season'] = base.season.astype(str)
keep_fb = ['league', 'season', 'team', 'player', 'player_key', 'nation', 'pos', 'age', 'born', 'identity_birth_year',
           'nineties', 'season_nineties', 'multi_club',
           'playing_time_mp', 'playing_time_starts', 'playing_time_min',
           'performance_gls', 'performance_ast', 'performance_g_a', 'performance_pk',
           'performance_crdy', 'performance_crdr',
           'shooting_standard_sh', 'shooting_standard_sot',
           'shooting_standard_sot_pct', 'shooting_standard_g_sh']
keep_us = [c for c in base.columns if c.startswith('us_')]
keep_p90 = [c for c in base.columns if c.endswith('_p90')]
extra = [c for c in ('np_g_minus_xg',) if c in base.columns]
m = base[[c for c in keep_fb if c in base.columns] + keep_us + keep_p90 + extra].copy()
m = m.rename(columns={c: c.replace('performance_', 'fb_').replace('shooting_standard_', 'fb_')
                      for c in m.columns})
m['_team'] = m.team.map(canon_team)
print(f'spine (FBref+Understat): {len(m)} player-seasons')

# ---------- 2. SofaScore season aggregates ----------
ss = pd.read_csv('data/clean/sofascore_player_seasons.csv', low_memory=False)
ss['season'] = ss.season.astype(str)
drop = {'league', 'tourn_id', 'season_id', 'position', 'team'}
ss_cols = [c for c in ss.columns if c not in drop and c not in ('player', 'season')]
m = attach_season_stats(m, ss.copy(), ss_cols, 'ss_', minutes='minutesPlayed',
                        goals='goals', base_goals='fb_gls')
matched = m.ss_player_id.notna().sum()
print(f'SofaScore matched: {matched}/{len(m)} ({matched/len(m)*100:.0f}%)')

# ---------- 3. SoFIFA (current snapshot: value / contract / pace) ----------
sf = pd.read_csv('data/clean/sofifa_players.csv', low_memory=False)
sf_cols = [c for c in sf.columns if c not in ('player', 'team', 'league', 'age',
                                              'positions', 'surname_key')]
sf = sf.rename(columns={c: f'fifa_{c}' for c in sf_cols})
sf['_team'] = sf.team.map(canon_team)
sf['fifa_age'] = sf.age
FCOLS = [c for c in sf.columns if c.startswith('fifa_')]

# The same EA FC 26 snapshot applies to both recent seasons.
snapshot_seasons = {season_tag(year) for year in DEFAULT_YEARS}
roster_block = sf[FCOLS].iloc[:0].reindex(m.index).assign(
    fifa_edition=pd.Series(index=m.index, dtype='string'),
    fifa_match_method=pd.Series(index=m.index, dtype='string'),
)
for col in ('fifa_attacking_work_rate', 'fifa_defensive_work_rate'):
    roster_block[col] = roster_block[col].astype('string')
m = pd.concat([m, roster_block], axis=1)


def attach_roster(target, fields, passes, season_key, *, birth_required=False):
    """Resolve candidates only after applying the available birth and age checks."""
    target = target.assign(_row=target.index)
    target['_name'] = [sorted(provider_names(player, {club}))
                       for player, club in zip(target.player, target._team)]
    target = target.explode('_name')
    target['_initial'] = target['_name'].map(ikey)
    for method, keys, candidates_source in passes:
        keys = [*season_key, *keys]
        pending = target.loc[m.loc[target._row, 'fifa_id'].isna().to_numpy()]
        candidates = pending.merge(candidates_source[keys + fields], on=keys)
        birth_agrees = candidates.identity_birth_year.eq(candidates.fifa_birth_year).fillna(False)
        if birth_required:
            age_agrees = candidates.fifa_age.sub(candidates.age).between(-1, 3)
        else:
            birth_agrees |= candidates.identity_birth_year.isna() | candidates.fifa_birth_year.isna()
            age_agrees = candidates.fifa_age.sub(candidates.age).abs().le(1)
        role_agrees = (candidates.fifa_best_position.isna()
                       | candidates.fifa_best_position.eq('GK').eq(candidates.pos.eq('GK')))
        matches = (candidates.loc[birth_agrees & age_agrees & role_agrees]
                   .drop_duplicates(['_row', 'fifa_id']).drop_duplicates('_row', keep=False))
        for col in fields:
            m.loc[matches._row, col] = matches[col].astype(m[col].dtype).array
        m.loc[matches._row, 'fifa_match_method'] = method


sf['fifa_edition'] = 'EA FC 26'
sf['_name'] = sf.player.map(norm)
sf['_initial'] = sf.player.map(ikey)
recent = m.loc[m.season.isin(snapshot_seasons), ['season', 'player', 'age', 'identity_birth_year', 'pos', '_team']]
attach_roster(recent, [*FCOLS, 'fifa_edition'], [
    ('name+club+birth', ['_name', '_team'], sf),
    ('initial+club+birth', ['_initial', '_team'], sf),
    ('name+birth', ['_name'], sf),
    ('initial+birth', ['_initial'], sf),
], [], birth_required=True)
print(f'SoFIFA FC 26 matched: {m.loc[recent.index, "fifa_id"].notna().sum()}/{len(recent)}')

# Older editions are joined to their own season. Use exact names, a club
# match where possible, and a birth-year or age check. Ambiguous candidates
# are left blank. Roster and match clubs can differ after a transfer.
archive = Path('data/clean/sofifa_player_seasons.csv')
if archive.exists():
    history = pd.read_csv(archive, dtype={'season': str}, low_memory=False)
    history = history.rename(columns={
        **{col[5:]: col for col in FCOLS},
        'edition': 'fifa_edition', 'born': 'fifa_birth_year',
    })
    fields = [col for col in [*FCOLS, 'fifa_edition'] if col in history]
    history['_name'] = history.player.map(norm)
    history['_initial'] = history.player.map(ikey)
    history['_team'] = history.team.map(canon_team)
    short = history.loc[history.short_name.notna()].copy()
    short['_initial'] = short.short_name.map(ikey)
    short['_name'] = short.short_name.map(norm)
    names = pd.concat([history, short], ignore_index=True)
    target = m.loc[~m.season.isin(snapshot_seasons),
                   ['season', 'age', 'identity_birth_year', 'pos', '_team', 'player']]
    attach_roster(target, fields, [
        ('name+club+age', ['_name', '_team'], names),
        ('name+age', ['_name'], history),
        ('initial+club+age', ['_initial', '_team'], names),
    ], ['season'])
    print(f'Historical SoFIFA matched: {m.loc[target.index, "fifa_id"].notna().sum()}/{len(target)}')

# A single roster ID cannot substantiate two match identities in an edition.
# Remove conflicting claims while keeping the rest of the match-performance row.
roster_keys = ['fifa_edition', 'fifa_id']
linked = m.loc[m.fifa_id.notna()]
conflict = linked.groupby(roster_keys).player_key.transform('nunique').gt(1)
m.loc[linked.index[conflict], [*FCOLS, 'fifa_edition', 'fifa_match_method']] = pd.NA

# SoFIFA's combined face-stat headers are ambiguous ("Pace / Diving" serves both
# outfield pace and GK diving). Alias the ones we actually use, drop raw dupes.
ALIAS = {'fifa_pace_diving': 'fifa_pace',
         'fifa_shooting_handling': 'fifa_face_shooting',
         'fifa_passing_kicking': 'fifa_face_passing',
         'fifa_dribbling_reflexes': 'fifa_face_dribbling',
         'fifa_defending_pace': 'fifa_face_defending',
         'fifa_physical_positioning': 'fifa_face_physical'}
face = [col for col in ALIAS if col in m]
keepers = m.fifa_best_position.eq('GK') | (m.fifa_best_position.isna() & m.pos.eq('GK'))
m.loc[keepers, face] = pd.NA
m = m.rename(columns=ALIAS)
for field, unit in [('height', 'cm'), ('weight', 'kg')]:
    metric = m[f'fifa_{field}'].str.extract(rf'^(\d+)\s*{unit}\b')[0]
    m[f'fifa_{field}_{unit}'] = pd.to_numeric(metric, errors='coerce').astype('Int64')
m = m.drop(columns=[c for c in ('fifa_blank', 'fifa_name', 'fifa_team_contract',
                                'fifa_value', 'fifa_wage', 'fifa_release_clause')
                    if c in m.columns])

# columns that carry no information for anybody: constants, and FIFA group
# aggregates that are just sums of attributes already present in the same row.
DEAD_COLS = [
    'ss_type',                 # constant 'overall'
    'fifa_best_overall',       # duplicate of overall/potential
    'fifa_total_attacking', 'fifa_total_skill', 'fifa_total_movement',
    'fifa_total_power', 'fifa_total_mentality', 'fifa_total_defending',
    'fifa_total_goalkeeping', 'fifa_total_stats', 'fifa_base_stats',
]
gone = [c for c in DEAD_COLS if c in m.columns]
if gone:
    m = m.drop(columns=gone)
    print(f'dropped {len(gone)} redundant/constant columns')

# drop all-empty columns: FBref serves several advanced tables near-empty, so
# their derived per-90s carry no data, and SoFIFA's list view returns work-rate
# blank. Shipping empty columns misleads anyone reading the schema.
empty = [c for c in m.columns if m[c].notna().sum() == 0]
if empty:
    m = m.drop(columns=empty)
    print(f'dropped {len(empty)} all-empty columns: {", ".join(sorted(empty))}')

# ---------- 4. tidy ----------
m = m.drop(columns='_team')
m = m.loc[:, ~m.columns.duplicated()].copy()
m['season_label'] = '20' + m.season.astype(str).str[:2] + '/' + m.season.astype(str).str[2:]
front = ['league', 'season', 'season_label', 'team', 'player', 'player_key', 'nation', 'pos', 'age',
         'nineties', 'season_nineties', 'multi_club']
m = m[[c for c in front if c in m.columns] +
      [c for c in m.columns if c not in front]]
m.to_csv(OUT / 'player_seasons.csv', index=False, encoding='utf-8')
print(f'\nMASTER: {m.shape[0]} rows x {m.shape[1]} cols -> {OUT}/player_seasons.csv')
print('source blocks:',
      {'fbref': sum(c.startswith('fb_') for c in m.columns),
       'understat': sum(c.startswith('us_') for c in m.columns),
       'sofascore': sum(c.startswith('ss_') for c in m.columns),
       'sofifa': sum(c.startswith('fifa_') for c in m.columns),
       'per90': sum(c.endswith('_p90') for c in m.columns)})
