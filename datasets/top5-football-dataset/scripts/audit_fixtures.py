"""Reconcile saved scores and event data against fixture references."""
from pathlib import Path

import pandas as pd

from season_pull import BIG5
from source_identity import canon_team

LEAGUE_CODES = dict(zip(
    ('ENG-Premier League', 'ESP-La Liga', 'ITA-Serie A', 'GER-Bundesliga', 'FRA-Ligue 1'),
    ('E0', 'SP1', 'I1', 'D1', 'F1'),
))
ROUNDS = {'GER-Bundesliga': 'Bundesliga', 'FRA-Ligue 1': 'Ligue 1'}
KEY = ['league', 'season', 'team']
EXTERNAL_TEAMS = {
    'ipswich': 'ipswich town', 'leeds': 'leeds united', 'leicester': 'leicester city',
    'luton': 'luton town', 'man city': 'manchester city', 'man united': 'manchester utd',
    'nott m forest': 'nottingham', 'newcastle': 'newcastle utd',
    'ath bilbao': 'athletic bilbao', 'ath madrid': 'atletico madrid', 'celta': 'celta vigo',
    'espanol': 'espanyol', 'sociedad': 'real sociedad', 'vallecano': 'rayo vallecano',
    'darmstadt': 'darmstadt 98', 'ein frankfurt': 'eint frankfurt', 'frankfurt': 'eint frankfurt',
    'hamburg': 'hamburger', 'hertha': 'hertha bsc', 'clermont': 'clermont foot',
    'st etienne': 'saint etienne',
}


def team_key(series):
    return series.map(canon_team).replace(EXTERNAL_TEAMS)


def scores(series):
    out = series.str.extract(r'(\d+)\s*[–-]\s*(\d+)').astype('Int64')
    return out.set_axis(['home_goals', 'away_goals'], axis=1)


def reference_matches(folder, seasons):
    frames = []
    for season in seasons:
        for league, code in LEAGUE_CODES.items():
            path = folder / f'{season}-{code}.csv'
            df = pd.read_csv(path, encoding='latin-1',
                             usecols=['Date', 'HomeTeam', 'AwayTeam', 'FTHG', 'FTAG'])
            date = pd.to_datetime(df.Date, format='%d/%m/%Y', errors='raise')
            frames.append(pd.DataFrame({
                'league': league, 'season': season,
                'home_team': team_key(df.HomeTeam), 'away_team': team_key(df.AwayTeam),
                'date_reference': date.dt.strftime('%Y-%m-%d'),
                'home_goals_reference': df.FTHG, 'away_goals_reference': df.FTAG,
            }))
    games = pd.concat(frames, ignore_index=True)
    return games


def league_audit(report, master, teams, reference_dir):
    games = pd.read_csv('data/schedule/matches.csv', dtype={'season': str})
    games = games.loc[games.league.isin(BIG5)].copy()
    games = games.loc[~games.league.isin(ROUNDS) | games['round'].eq(games.league.map(ROUNDS))]
    match_key = ['league', 'season', 'home_team', 'away_team']
    games = games.assign(home_team=team_key(games.home_team), away_team=team_key(games.away_team))
    recorded = games.join(scores(games.score))
    report.check('Saved Big Five fixture keys and score format',
                 not recorded.duplicated(match_key).any() and
                 recorded[['home_goals', 'away_goals']].notna().all().all(),
                 f'{len(recorded):,} regular-season fixtures in the two saved seasons')

    stats = master.groupby(KEY).agg(goals=('fb_gls', 'sum'), assists=('fb_ast', 'sum'),
                                    starts=('playing_time_starts', 'sum')).reset_index()
    keyed = stats.merge(teams, on=KEY, validate='1:1', how='outer', indicator=True)
    report.check('FBref player and team coverage', keyed._merge.eq('both').all(),
                 f'{len(keyed)} team-seasons')
    for stat, source in [('goals', 'performance_gls'), ('assists', 'performance_ast'),
                         ('starts', 'playing_time_starts')]:
        diff = keyed.loc[keyed[stat].ne(keyed[source])]
        report.warn(f'FBref player and team {stat} reconciliation', len(diff),
                    f'{len(keyed) - len(diff)}/{len(keyed)} exact')
        for row in diff.itertuples():
            report.flag('FBref player vs team', row.season, row.league, row.team, stat,
                        f'Summed player rows {getattr(row, stat):g}, source team table {getattr(row, source):g}')

    if reference_dir is None:
        report.log('External league fixtures were skipped. Supply the Football-Data files to run this comparison.')
        return
    reference = reference_matches(reference_dir, sorted(master.season.unique()))
    report.check('Independent archive fixture keys', not reference.duplicated(match_key).any(),
                 f'{len(reference):,} Football-Data fixtures from {len(LEAGUE_CODES)} leagues')
    matched = recorded.merge(reference, on=match_key, how='outer', validate='1:1', indicator=True)
    missing = matched._merge.ne('both') & matched.season.isin(recorded.season)
    report.warn('Recent fixture pairs matched to Football-Data', int(missing.sum()),
                f'{matched._merge.eq("both").sum():,}/{len(recorded):,} match fixtures paired')
    for row in matched.loc[missing].rename(columns={'_merge': 'status'}).itertuples():
        report.flag('Recent fixtures', row.season, row.league, f'{row.home_team} v {row.away_team}',
                    'Football-Data', f'Archive join status {row.status}')
    paired = matched.loc[matched._merge.eq('both')]
    score_diff = (paired.home_goals.ne(paired.home_goals_reference)
                  | paired.away_goals.ne(paired.away_goals_reference))
    date_diff = paired.date.ne(paired.date_reference)
    report.warn('Recent scorelines matched to Football-Data', int(score_diff.sum()),
                f'{(~score_diff).sum():,}/{len(paired):,} identical')
    report.warn('Recent match dates matched to Football-Data', int(date_diff.sum()),
                f'{(~date_diff).sum():,}/{len(paired):,} identical')
    for row in paired.loc[score_diff | date_diff].itertuples():
        report.flag('Recent fixtures', row.season, row.league, f'{row.home_team} v {row.away_team}',
                    'Football-Data', f'FBref {row.score} on {row.date}, archive '
                    f'{row.home_goals_reference}–{row.away_goals_reference} on {row.date_reference}')

    refs = pd.concat([reference.rename(columns={side + '_team': 'team',
                                                 side + '_goals_reference': 'score_goals'})
                      [KEY + ['score_goals']] for side in ('home', 'away')])
    totals = refs.groupby(KEY).score_goals.agg(fixtures='size', score_goals='sum').reset_index()
    comparison = teams.assign(team=team_key(teams.team)).merge(totals, on=KEY, how='outer',
                                                              validate='1:1', indicator=True)
    covered = comparison._merge.eq('both')
    report.warn('Independent team-season names matched', int((~covered).sum()),
                f'{covered.sum()}/{len(comparison)} matched')
    appearances = comparison.playing_time_mp.ne(comparison.fixtures)
    report.warn('FBref team match counts vs independent fixtures', int(appearances.sum()),
                f'{(~appearances).sum()}/{len(comparison)} exact')
    for row in comparison.loc[appearances].itertuples():
        report.flag('Team fixture count', row.season, row.league, row.team, 'Football-Data',
                    f'FBref {row.playing_time_mp:g}, scored fixtures {row.fixtures:g}')
    goals = comparison.loc[covered].groupby(['league', 'season'])[
        ['performance_gls', 'score_goals']].sum()
    misc = pd.read_csv('data/clean/players/misc.csv', dtype={'season': str})
    og = misc.groupby(['league', 'season']).performance_og.sum()
    residual = goals.performance_gls.add(og).sub(goals.score_goals).dropna()
    report.warn('League goals after adding recorded own goals', int(residual.ne(0).sum()),
                f'{residual.eq(0).sum()}/{len(residual)} league-seasons reconcile')
    for (league, season), delta in residual.loc[residual.ne(0)].items():
        report.flag('League goal totals', season, league, 'FBref credited goals + own goals',
                    'Football-Data score totals', f'FBref minus reference {delta:+g} goals')


def event_audit(report):
    def shot_ranges(frame):
        return (frame[['x', 'y']].apply(lambda col: col.between(0, 100)).all().all()
                and frame.xg.dropna().between(0, 1).all()
                and frame.minute.ge(0).all())

    wc = pd.read_csv('data/clean/wc_shots.csv')
    world = pd.read_csv('data/worldcup/schedule.csv')
    raw_wc = pd.read_csv('data/worldcup/sofascore_shots.csv')
    duplicate_feed = raw_wc.match_id.eq(15186751) & raw_wc.x.mod(1).eq(0) & raw_wc.y.mod(1).eq(0)
    duplicates = int(duplicate_feed.sum())
    raw_wc = raw_wc.loc[~duplicate_feed].reset_index(drop=True)
    report.check('World Cup event rows and coordinate/score ranges',
                 len(wc) == len(raw_wc) and shot_ranges(wc) and
                 wc.xgot.dropna().between(0, 1).all() and
                 (wc.x + raw_wc.x).sub(100).abs().le(1e-10).all(),
                 f'{len(wc):,} shots, {duplicates} alternate Austria–Jordan event records excluded; '
                 f'{wc.xg.isna().sum()} missing xG and {wc.xgot.isna().sum()} missing xG on target')
    report.check('World Cup shot fixtures and tournament rounds',
                 len(world) == 104 and set(wc.game_id) == set(world.game_id) and
                 wc['round'].notna().all() and wc.groupby('match_id').game_id.nunique().eq(1).all(),
                 f'{wc.match_id.nunique()}/104 fixtures, including '
                 f'{wc.loc[wc["round"].eq("Group stage"), "match_id"].nunique()} group matches')
    shootout = wc.is_shootout
    report.check('World Cup shootout and own-goal semantics',
                 shootout.eq(raw_wc.situation.eq('shootout')).all() and
                 wc.loc[shootout, 'credited_goal_team'].isna().all() and
                 wc.outcome.eq('own_goal').eq(raw_wc.goal_type.eq('own')).all(),
                 f'{shootout.sum()} shootout attempts and {wc.outcome.eq("own_goal").sum()} own goals')
    goals = wc.groupby(['game_id', 'credited_goal_team']).size()
    goal_score = pd.DataFrame({
        f'{side}_goals': goals.reindex(pd.MultiIndex.from_frame(world[['game_id', f'{side}_team']]),
                                      fill_value=0).to_numpy()
        for side in ('home', 'away')
    })
    score_diff = goal_score.ne(scores(world.score)).any(axis=1)
    report.check('World Cup event goals vs saved fixture scores', not score_diff.any(),
                 f'{(~score_diff).sum()}/{len(world)} match scores reconciled, excluding shootouts')
    for row in world.loc[score_diff].join(goal_score).itertuples():
        report.flag('World Cup fixture', row.season, row.league, row.game, 'SofaScore and FBref',
                    f'Shot events {row.home_goals}–{row.away_goals}, schedule {row.score}')
    tz = wc.loc[wc.date.ne(wc.date_sofascore), 'match_id'].nunique()
    report.log(f'{tz} World Cup fixtures had a one-day SofaScore date offset. Both dates are retained.')
    wc_players = pd.read_csv('data/clean/wc_players/misc.csv')
    own_events = wc.outcome.eq('own_goal').sum()
    own_fbref = int(wc_players.performance_og.sum())
    report.warn('World Cup own goals vs player season totals', own_events != own_fbref,
                f'{own_events} in the shot events and {own_fbref} in the saved FBref player table')
    if own_events != own_fbref:
        report.flag('World Cup own goals', 2026, 'INT-World Cup', 'Qatar v Switzerland',
                    'FIFA match recap and saved FBref player table',
                    'FIFA credits Qatar’s equalizer to a Miro Muheim own goal; the saved FBref '
                    'miscellaneous table omits it')

    barca = pd.read_csv('data/clean/barca_shots.csv', dtype={'season': str})
    log_scores = pd.concat([
        pd.read_csv(Path('data/clean') / f'barca_allcomps_{season}.csv').assign(season=season)
        for season in sorted(barca.season.unique())
    ])
    barca['date'] = barca.date.str.slice(0, 10)
    credited = barca.credited_goal_team
    barca = barca.assign(gf=credited.eq('Barcelona'), ga=credited.notna() & credited.ne('Barcelona'))
    matches = barca.groupby(['date', 'season', 'competition']).agg(gf=('gf', 'sum'), ga=('ga', 'sum'))
    log_scores['competition'] = log_scores.comp.replace({'Champions Lg': 'Champions League'})
    log_scores = log_scores.set_index(['date', 'season', 'competition'])
    log_scores = log_scores.loc[log_scores.index.get_level_values('competition')
                                .isin(['La Liga', 'Champions League'])]
    log_scores = log_scores.reindex(matches.index)
    report.check('Barcelona shots and attack direction',
                 shot_ranges(barca) and barca.groupby('source').x.median().gt(75).all(),
                 f'{len(barca):,} shots, {barca.xg.isna().sum()} missing xG')
    report.check('Barcelona goals vs team match logs',
                 matches[['gf', 'ga']].eq(log_scores[['gf', 'ga']]).all().all(),
                 f'{len(matches)} matches in La Liga and Champions League')
    nodes = pd.read_csv('data/clean/barca_passing_network.csv')
    report.check('Barcelona passing-position node keys and ranges',
                 not nodes.duplicated(['match_id', 'player']).any() and
                 nodes[['avg_x', 'avg_y']].apply(lambda col: col.between(0, 100)).all().all() and
                 nodes.touches.ge(0).all(),
                 f'{len(nodes):,} nodes in {nodes.match_id.nunique()} fixtures, '
                 f'{nodes.loc[nodes.competition.eq("Club Friendly Games"), "match_id"].nunique()} friendlies')
