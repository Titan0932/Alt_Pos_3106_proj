"""Polish everything into data/clean/: flat single-row headers, snake_case
columns, consistent team names, one unified Barca shot table, a data dictionary.
Raw files under data/ are left untouched; clean/ is the analysis-ready copy.
"""
import re
from pathlib import Path
import pandas as pd

CLEAN = Path('data/clean')
CLEAN.mkdir(parents=True, exist_ok=True)


def snake(s):
    s = str(s).replace('%', '_pct').replace('+/-', '_plusminus')
    s = re.sub(r'[^0-9a-zA-Z]+', '_', s).strip('_').lower()
    return re.sub(r'_+', '_', s)


def canon_team(s):
    s = str(s).strip()
    for p in ('FC ', 'CF ', 'RC ', 'SC '):
        if s.startswith(p):
            s = s[len(p):]
    for suf in (' FC', ' CF', ' CF.', ' SC'):
        if s.endswith(suf):
            s = s[:-len(suf)]
    return s.strip()


def flatten_fbref(path, n_idx):
    df = pd.read_csv(path, header=[0, 1], index_col=list(range(n_idx)))
    cols, seen = [], {}
    for a, b in df.columns:
        a, b = str(a), ('' if str(b).startswith('Unnamed') else str(b))
        name = snake(f'{a}_{b}' if b else a)
        if name in seen:
            seen[name] += 1
            name = f'{name}_{seen[name]}'
        else:
            seen[name] = 0
        cols.append(name)
    df.columns = cols
    return df.reset_index()


# 1) FBref season stats -> flat
fbref_sets = [
    ('data/players', 4, 'players'), ('data/teams', 3, 'teams'),
    ('data/worldcup/players', 4, 'wc_players'), ('data/worldcup/teams', 3, 'wc_teams'),
]
for src, nidx, prefix in fbref_sets:
    outdir = CLEAN / prefix
    outdir.mkdir(exist_ok=True)
    for f in sorted(Path(src).glob('*.csv')):
        df = flatten_fbref(f, nidx)
        if 'team' in df.columns:
            df['team'] = df['team'].map(canon_team)
        df.to_csv(outdir / f.name, index=False, encoding='utf-8')
    print(f'[flat] {prefix}: {len(list(outdir.glob("*.csv")))} files')

# 2) Understat league xG -> one file across available seasons
u = pd.concat([pd.read_csv(f) for f in sorted(Path('data/understat').glob('players_*.csv'))])
u['team'] = u['team'].map(canon_team)
u.to_csv(CLEAN / 'understat_players.csv', index=False, encoding='utf-8')
print(f'[merge] understat_players: {u.shape}')

# 3) Unified Barca shot table: La Liga (Understat, 0-1) + UCL (SofaScore, 0-100)
def norm_situation(v):  # Understat and SofaScore use different taxonomies
    if pd.isna(v):
        return v
    t = str(v).lower().replace('-', '_').replace(' ', '_')
    if 'penalt' in t:
        return 'penalty'
    if 'corner' in t:
        return 'corner'
    if 'freekick' in t or 'free_kick' in t:
        return 'free_kick'
    if 'setpiece' in t or 'set_piece' in t:
        return 'set_piece'
    if 'fast' in t or 'counter' in t:
        return 'fast_break'
    if t in ('openplay', 'open_play', 'regular', 'assisted'):
        return 'open_play'
    return t


def norm_outcome(v):  # harmonise result labels across sources
    if pd.isna(v):
        return v
    t = str(v).lower()
    if 'own' in t:
        return 'own_goal'
    for key, out in (('goal', 'goal'), ('miss', 'missed'), ('block', 'blocked'),
                     ('save', 'saved'), ('post', 'post')):
        if key in t:
            return out
    return t


def sofa_outcomes(shots):
    return shots.shot_type.map(norm_outcome).mask(shots.goal_type.eq('own'), 'own_goal')


ll = pd.read_csv('data/barcelona/understat_shots.csv')
ll_outcome = ll.result.map(norm_outcome)
# Understat attaches own goals to the scorer's team; SofaScore attaches them
# to the team credited with the goal. Keep both team concepts for either feed.
opponents = ll[['game_id', 'team']].drop_duplicates()
other = opponents.merge(opponents, on='game_id', suffixes=('', '_opponent'))
other = other.loc[other.team.ne(other.team_opponent)].set_index(['game_id', 'team'])
ll_opponent = other.team_opponent.reindex(pd.MultiIndex.from_frame(ll[['game_id', 'team']]))
ll_opponent.index = ll.index
ll = pd.DataFrame({
    'season': ll['season'].astype(str), 'competition': 'La Liga', 'date': ll.get('date'),
    'match_id': ll['game_id'],
    'team': ll['team'].map(canon_team), 'player': ll['player'],
    'credited_goal_team': ll.team.where(ll_outcome.ne('own_goal'), ll_opponent)
                                .where(ll_outcome.isin(['goal', 'own_goal'])).map(canon_team, na_action='ignore'),
    'xg': ll['xg'], 'x': ll['location_x'] * 100, 'y': ll['location_y'] * 100,
    'situation': ll['situation'].map(norm_situation), 'body_part': ll.get('shotType', ll.get('body_part')),
    'outcome': ll_outcome, 'is_shootout': False,
    'minute': ll['minute'], 'source': 'understat',
})
uc = pd.read_csv('data/barcelona/sofascore_ucl_shots.csv')
uc = pd.DataFrame({
    'season': uc['season'].astype(str), 'competition': 'Champions League', 'date': uc['date'],
    'match_id': uc['match_id'],
    'team': uc.team.where(uc.goal_type.ne('own'), uc.opponent).map(canon_team),
    'credited_goal_team': uc.team.where(uc.shot_type.eq('goal') & uc.situation.ne('shootout'))
                                 .map(canon_team, na_action='ignore'),
    'player': uc['player'],
    'xg': uc['xg'], 'x': 100 - uc['x'], 'y': uc['y'],
    'situation': uc['situation'].map(norm_situation), 'body_part': uc['body_part'],
    'outcome': sofa_outcomes(uc), 'is_shootout': uc.situation.eq('shootout'),
    'minute': uc['minute'], 'source': 'sofascore',
})
shots = pd.concat([ll, uc], ignore_index=True)
shots.to_csv(CLEAN / 'barca_shots.csv', index=False, encoding='utf-8')
print(f'[unify] barca_shots: {shots.shape} '
      f'({(shots.team=="Barcelona").sum()} Barca, {shots.competition.nunique()} comps)')

# 4) Barca passing network + all-comps logs -> clean names
pn = pd.read_csv('data/barcelona/sofascore_passing_network.csv')
pn['opponent'] = pn['opponent'].map(canon_team)
pn.to_csv(CLEAN / 'barca_passing_network.csv', index=False, encoding='utf-8')
for tag in ('2425', '2526'):
    ac = pd.read_csv(f'data/barcelona/fbref_allcomps_{tag}.csv')
    ac.columns = [snake(c) for c in ac.columns]
    if 'opponent' in ac:
        ac['opponent'] = ac['opponent'].map(canon_team)
    ac.to_csv(CLEAN / f'barca_allcomps_{tag}.csv', index=False, encoding='utf-8')
print('[copy] passing network + all-comps logs cleaned')

# 5) World Cup shots -> clean names
ws = pd.read_csv('data/worldcup/sofascore_shots.csv')
# The saved Austria–Jordan match contains two event versions. The alternate
# records use integer coordinates and include duplicate goals and different
# outcome labels. Keep the decimal-coordinate feed used in the other matches.
alternate = ws.match_id.eq(15186751) & ws.x.mod(1).eq(0) & ws.y.mod(1).eq(0)
ws = ws.loc[~alternate].copy()
ws['team'] = ws['team'].map(canon_team)
ws['opponent'] = ws['opponent'].map(canon_team)
ws['date_sofascore'] = ws['date']
ws['x'] = 100 - ws['x']
ws['outcome'] = sofa_outcomes(ws)
ws['is_shootout'] = ws.situation.eq('shootout')
ws['credited_goal_team'] = ws.team.where(ws.shot_type.eq('goal') & ~ws.is_shootout)
own_goal = ws.outcome.eq('own_goal')
ws.loc[own_goal, ['team', 'opponent']] = ws.loc[own_goal, ['opponent', 'team']].to_numpy()
ws['situation'] = ws['situation'].map(norm_situation)
fixtures = pd.read_csv('data/worldcup/schedule.csv')
aliases = {'Bosnia & Herzegovina': 'Bosnia–Herz', 'DR Congo': 'Congo DR',
           'Iran': 'IR Iran', 'South Korea': 'Korea Republic'}
ws['team'] = ws.team.replace(aliases)
ws['opponent'] = ws.opponent.replace(aliases)
ws['credited_goal_team'] = ws.credited_goal_team.replace(aliases)
fixtures['_pair'] = [tuple(sorted(pair)) for pair in zip(fixtures.home_team, fixtures.away_team)]
ws['_pair'] = [tuple(sorted(pair)) for pair in zip(ws.team, ws.opponent)]
ws = (ws.drop(columns=['date', 'round'])
        .merge(fixtures[['_pair', 'date', 'round', 'game_id']], on='_pair',
               how='left', validate='m:1').drop(columns='_pair'))
date_delta = (pd.to_datetime(ws.date_sofascore) - pd.to_datetime(ws.date)).dt.days
if not date_delta.isin([0, 1]).all():
    raise ValueError('World Cup shot fixture cannot be reconciled to the local schedule date')
ws.to_csv(CLEAN / 'wc_shots.csv', index=False, encoding='utf-8')
print(f'[copy] wc_shots: {ws.shape}')
print('\nclean layer written to data/clean/')
