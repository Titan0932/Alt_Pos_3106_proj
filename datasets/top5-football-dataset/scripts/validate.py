"""Audit saved sources, derived tables and card data. Rerun from the repo root."""
import argparse
import csv
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from audit_fixtures import event_audit, league_audit
from card_scopes import PERCENTILE_INPUTS, SHARES, TOTAL_FIELDS
from project_profiles import (EA_ATTRIBUTE_FIELDS, FBREF, PEER_MINUTES, PROJECT_COLUMNS,
                              PROJECT_CSV, PREMIER_LEAGUE, add_attempts, load_profiles)
from season_pull import BIG5
from source_identity import LEAGUE_PLAYER

STINT = ['league', 'season', 'team', 'player', 'born']
OUT = Path('docs')


def read(path):
    return pd.read_csv(path, dtype={'season': str}, low_memory=False)


def close(left, right):
    return np.isclose(left.to_numpy(dtype=float, na_value=np.nan),
                      right.to_numpy(dtype=float, na_value=np.nan),
                      equal_nan=True, rtol=1e-9, atol=1e-10)


def same(left, right):
    if pd.api.types.is_numeric_dtype(left) and pd.api.types.is_numeric_dtype(right):
        return close(left, right)
    return (left.astype('string').fillna('<missing>').to_numpy() ==
            right.astype('string').fillna('<missing>').to_numpy())


class Report:
    def __init__(self):
        self.lines = []
        self.failures = []
        self.flags = []

    def log(self, text=''):
        self.lines.append(text)

    def heading(self, title):
        self.log(f'\n## {title}\n')

    def check(self, title, ok, detail):
        self.log(f'- **{"Pass" if ok else "Fail"}** {title}. {detail}.')
        if not ok:
            self.failures.append(title)

    def warn(self, title, count, detail):
        self.log(f'- **{"Review" if count else "Pass"}** {title}. {detail}.')

    def flag(self, area, season, league, subject, source, reason):
        self.flags.append((area, season, league, subject, source, reason))

    def write(self):
        (OUT / 'DATA_QUALITY.md').write_text('\n'.join(self.lines) + '\n', encoding='utf-8')
        with (OUT / 'DATA_AUDIT_EXCEPTIONS.csv').open('w', newline='', encoding='utf-8') as fp:
            writer = csv.writer(fp)
            writer.writerow(['area', 'season', 'league', 'subject', 'source', 'detail'])
            writer.writerows(self.flags)


def block_check(report, title, actual, source, keys, fields):
    selected = source[keys + list(fields)].rename(columns=fields)
    reference = actual[keys].merge(selected, on=keys, how='left', validate='m:1')
    failures = {field: int((~same(actual[field], reference[field])).sum()) for field in fields.values()}
    bad = {field: n for field, n in failures.items() if n}
    report.check(title, not bad, f'{len(fields)} fields checked across {len(actual):,} rows'
                 + (f', differing cells by field {bad}' if bad else ''))


def audit_clean_files(report):
    """Verify all flattened FBref values from the positional raw headers."""
    datasets = [
        ('players', 'players', 4), ('teams', 'teams', 3),
        ('worldcup/players', 'wc_players', 4), ('worldcup/teams', 'wc_teams', 3),
    ]
    tables = rows = 0
    mismatched = []
    for raw_dir, clean_dir, index_cols in datasets:
        for path in sorted((Path('data') / raw_dir).glob('*.csv')):
            raw = pd.read_csv(path, header=[0, 1], index_col=list(range(index_cols)),
                              low_memory=False).reset_index()
            cleaned = read(Path('data/clean') / clean_dir / path.name)
            tables += 1
            rows += len(raw)
            if raw.shape != cleaned.shape:
                mismatched.append(str(path))
                continue
            for i, field in enumerate(cleaned):
                source = raw.iloc[:, i]
                if field == 'team':
                    source = source.astype('string').str.strip()
                    source = source.str.replace(r'^(FC|CF|RC|SC) ', '', regex=True)
                    source = source.str.replace(r' (FC|CF\.?|SC)$', '', regex=True).str.strip()
                if not same(source, cleaned[field]).all():
                    mismatched.append(f'{path}/{field}')
    report.check('FBref raw to clean field preservation', not mismatched,
                 f'{tables} league and World Cup source tables, {rows:,} table rows'
                 + (f', mismatches {", ".join(mismatched[:10])}' if mismatched else ''))
    dry = pd.concat([read(path) for path in sorted(Path('data/understat').glob('players_*.csv'))],
                    ignore_index=True)
    clean = read('data/clean/understat_players.csv')
    key = ['league', 'season', 'player_id']
    fields = {c: c for c in dry if c not in [*key, 'team']}
    block_check(report, 'Understat raw to clean field preservation', clean, dry, key, fields)


def audit_sources(report, master, standard, scout):
    report.check('Big Five source stints carried through unchanged',
                 not master.duplicated(STINT).any() and len(master) == len(standard) and
                 len(master[STINT].merge(standard[STINT], on=STINT, validate='1:1')) == len(master),
                 f'{len(master):,} source stints')
    report.check('League and season coverage',
                 set(master.league) == set(BIG5) and
                 master.groupby('season').league.nunique().eq(len(BIG5)).all(),
                 f'{master.groupby(["league", "season"]).ngroups} league-seasons')
    block_check(report, 'FBref master basics copied from source', master, standard, STINT, {
        **{col: col for col in ('nation', 'age', 'pos', 'playing_time_mp',
                                'playing_time_starts', 'playing_time_min')},
        **{f'performance_{col}': f'fb_{col}' for col in ('gls', 'ast', 'g_a', 'pk', 'crdy', 'crdr')},
        'playing_time_90s': 'nineties',
    })
    shooting = read('data/clean/players/shooting.csv')
    block_check(report, 'FBref master shooting copied from source', master, shooting, STINT, {
        f'standard_{field}': f'fb_{field}' for field in ('sh', 'sot', 'sot_pct', 'g_sh')
    })
    numeric = master.select_dtypes(include='number')
    invalid = [c for c in numeric if np.isinf(numeric[c]).any()]
    percent = [c for c in numeric if c.endswith(('Percentage', '_pct'))]
    invalid += [c for c in percent if not numeric[c].dropna().between(0, 100).all()]
    counts = ['playing_time_min', 'fb_gls', 'fb_ast', 'fb_sh', 'fb_sot',
              'us_minutes', 'ss_minutesPlayed', 'fifa_value_eur', 'fifa_wage_eur']
    invalid += [c for c in counts if numeric[c].lt(0).any()]
    report.check('Numeric integrity and percent units', not invalid,
                 f'{len(numeric.columns)} numeric columns and {len(percent)} percentage fields'
                 + (f', failed {invalid}' if invalid else ''))
    report.check('Shooting and appearance relationships',
                 (master.us_np_xg.le(master.us_xg) | master.us_np_xg.isna()).all() and
                 (master.fb_sot.le(master.fb_sh) | master.fb_sot.isna()).all() and
                 (master.fb_pk.le(master.fb_gls) | master.fb_pk.isna()).all() and
                 master.playing_time_starts.le(master.playing_time_mp).all(),
                 'non-penalty xG at most xG, shots on target at most shots, penalty goals at most goals, starts at most appearances')

    source_specs = [
        ('Understat', 'us_', 'understat_players', 'minutes', 'np_goals', 'fb_non_penalty_goals'),
        ('SofaScore', 'ss_', 'sofascore_player_seasons', 'minutesPlayed', 'goals', 'fb_gls'),
    ]
    fields = [*LEAGUE_PLAYER, 'player', 'team', 'playing_time_min', 'fb_gls',
              *[name for name in master if name.startswith(('ss_', 'us_'))]]
    totals = master[fields].copy()
    totals['fb_non_penalty_goals'] = master.fb_gls - master.fb_pk
    totals = totals.groupby(LEAGUE_PLAYER)
    match_totals = totals[['playing_time_min', 'fb_gls', 'fb_non_penalty_goals']].sum(min_count=1)
    labels = totals.agg(player=('player', 'first'), clubs=('team', ' / '.join))
    for title, prefix, file_name, mins, goals, fb_goals in source_specs:
        source = read(f'data/clean/{file_name}.csv')
        id_col = prefix + 'player_id'
        linked = master.loc[master[id_col].notna()].reset_index(drop=True)
        data_fields = {c: prefix + c for c in source if prefix + c in master and c != 'player_id'}
        block_check(report, f'{title} linked fields copied by provider ID', linked,
                    source.rename(columns={'player_id': id_col}), ['league', 'season', id_col], data_fields)
        many = linked.groupby(['league', 'season', id_col]).player_key.nunique().gt(1)
        aliases = linked.groupby(id_col).player_key.nunique().gt(1)
        stint = totals[id_col].nunique().gt(1)
        report.check(f'{title} ID uniqueness', not (many.any() or stint.any() or aliases.any()),
                     f'{linked[id_col].nunique():,} IDs; {many.sum()} shared in one league-season, '
                     f'{aliases.sum()} shared across identities, {stint.sum()} conflicting transfer groups')
        no_id = master.loc[master[id_col].isna(), list(data_fields.values())]
        report.check(f'{title} blanks preserve missing source rows', no_id.isna().all().all(),
                     f'{len(no_id):,} unlinked club rows')
        metrics = [prefix + field for field in (mins, goals)]
        compare = (match_totals.join(totals[[id_col, *metrics, prefix + 'match_method']].first())
                   .join(labels).dropna(subset=[id_col]))
        diff_min = compare[metrics[0]] - compare.playing_time_min
        diff_goal = compare[metrics[1]] - compare[fb_goals]
        large = diff_min.abs().gt(120) | diff_goal.abs().gt(1)
        report.warn(f'{title} independently reported minutes and goals', int(large.sum()),
                    f'{diff_goal.eq(0).sum():,}/{len(compare):,} goals exact; '
                    f'{diff_min.eq(0).sum():,}/{len(compare):,} minutes exact; '
                    f'{large.sum()} differ by more than 120 minutes or one goal')
        for (league, season, _), row in compare.loc[large].iterrows():
            report.flag('Player totals', season, league, f'{row.player} ({row.clubs})', title,
                        f'FBref {row.playing_time_min:g} minutes and {row[fb_goals]:g} goals; '
                        f'provider {row[metrics[0]]:g} minutes and {row[metrics[1]]:g} goals; '
                        f'ID {row[id_col]:g}, {row[prefix + "match_method"]}')
        ids = linked.groupby('player_key')[id_col].agg(lambda values: sorted(set(values)))
        for player, variants in ids.loc[ids.str.len().gt(1)].items():
            report.flag('Provider ID changes', '', '', player, title,
                        f'Provider IDs used in different seasons: {", ".join(str(int(v)) for v in variants)}')

    archive = read('data/clean/sofifa_player_seasons.csv').rename(columns={'born': 'birth_year'})
    recent = read('data/clean/sofifa_players.csv').assign(edition='EA FC 26')
    roster = pd.concat([archive, recent], ignore_index=True)
    for c in ('id', 'edition'):
        roster = roster.rename(columns={c: 'fifa_' + c})
    ea = master.loc[master.fifa_id.notna()].reset_index(drop=True)
    fields = {c: 'fifa_' + c for c in roster if 'fifa_' + c in ea}
    block_check(report, 'Game roster fields copied by edition and player ID', ea, roster,
                ['fifa_edition', 'fifa_id'], fields)
    years = ea.identity_birth_year.notna() & ea.fifa_birth_year.notna()
    failures = ea.loc[years].identity_birth_year.ne(ea.loc[years].fifa_birth_year).sum()
    gks = ea.fifa_best_position.eq('GK') | (ea.fifa_best_position.isna() & ea.pos.eq('GK'))
    face = dict(zip(
        ('pace_diving', 'shooting_handling', 'passing_kicking', 'dribbling_reflexes',
         'defending_pace', 'physical_positioning'),
        ('fifa_pace', 'fifa_face_shooting', 'fifa_face_passing', 'fifa_face_dribbling',
         'fifa_face_defending', 'fifa_face_physical'),
    ))
    block_check(report, 'Outfield combined game headers copied with their proper names',
                ea.loc[~gks].reset_index(drop=True), roster, ['fifa_edition', 'fifa_id'], face)
    report.check('Game roster identity and combined goalkeeper headers',
                 failures == 0 and ea.groupby('fifa_id').player_key.nunique().eq(1).all() and
                 ea.loc[gks, ['fifa_pace', *[c for c in ea if c.startswith('fifa_face_')]]].isna().all().all(),
                 f'{years.sum():,} comparable birth years, {failures} mismatches; goalkeeper face fields withheld')

    qb = master.set_index(STINT)
    expected = scout.set_index(STINT).reindex(qb.index)
    rates = [c for c in qb if c.endswith('_p90')]
    reference_metrics = {
        'np_xg_p90': 'us_np_xg', 'xa_p90': 'us_xa', 'xg_chain_p90': 'us_xg_chain',
        'shots_p90': 'us_shots', 'key_passes_p90': 'us_key_passes',
        'tackles_p90': 'defense_tackles_tkl', 'tackles_def_3rd_p90': 'defense_tackles_def_3rd',
        'tackles_mid_3rd_p90': 'defense_tackles_mid_3rd', 'tackles_att_3rd_p90': 'defense_tackles_att_3rd',
        'interceptions_p90': 'defense_int', 'blocks_p90': 'defense_blocks_blocks',
        'fouls_p90': 'misc_performance_fls', 'tackles_won_p90': 'misc_performance_tklw',
        'errors_p90': 'defense_err',
    }
    check = set(reference_metrics) == set(rates)
    for rate in rates:
        numerator = reference_metrics.get(rate)
        if numerator is not None:
            exposure = expected.us_minutes if numerator.startswith('us_') else expected.playing_time_min
            recalculated = expected[numerator] * 90 / exposure.where(exposure.gt(0))
            check &= bool(close(qb[rate], recalculated).all())
    season_mins = totals.playing_time_min.transform('sum') / 90
    report.check('Per-90 denominators and league transfer exposure',
                 check and close(season_mins, master.season_nineties).all(),
                 f'{len(rates)} per-90 columns independently recalculated from provider minutes')
    ground_attempts = master.ss_groundDuelsWon + master.ss_duelLost - master.ss_aerialLost
    aerial_attempts = master.ss_aerialDuelsWon + master.ss_aerialLost
    for group, attempts in [('ground', ground_attempts), ('aerial', aerial_attempts)]:
        won = master[f'ss_{group}DuelsWon']
        pct = master[f'ss_{group}DuelsWonPercentage']
        good = attempts.gt(0) & won.notna() & pct.notna()
        residual = won[good].mul(100).div(attempts[good]).sub(pct[good]).abs()
        report.check(f'SofaScore {group} duel denominator',
                     residual.le(0.01).all(), f'{len(residual):,} percentages within 0.01 percentage point')


def audit_cards(report, master, teams):
    adj = read('data/master/player_seasons_adj.csv').set_index(STINT)
    base = master.set_index(STINT)
    adjusted = [c for c in adj if c.endswith('_adj')]
    # These are the published out-of-possession adjustments. Other adjusted
    # fields use the inverse possession ratio.
    defense = {'ss_ballRecovery', 'ss_tackles', 'ss_tacklesWon', 'ss_interceptions',
               'ss_clearances', 'ss_blockedShots', 'ss_aerialDuelsWon', 'ss_dribbledPast',
               'ss_fouls', 'ss_groundDuelsWon', 'ss_duelLost'}
    team_poss = teams.set_index(['league', 'season', 'team']).poss
    med = team_poss.groupby(['league', 'season']).median()
    ratio = (adj.team_poss.to_numpy()
             / med.reindex(adj.index.droplevel(['player', 'born'])).to_numpy())
    carry = all(same(adj[col], base[col]).all() for col in base)
    calc = all(close(adj[col], base[col[:-4]] * (ratio if col[:-4] in defense else 1 / ratio)).all()
               for col in adjusted)
    report.check('Possession-adjusted table values and source fields',
                 carry and calc and adj.team_poss.notna().all(),
                 f'{len(adjusted)} derived fields checked across {len(adj):,} stints')

    profiles = load_profiles(scout_card=True)
    focus = load_profiles().loc[lambda d: d.league.eq(PREMIER_LEAGUE), PROJECT_COLUMNS]
    key = ['player_key', 'league', 'season']
    exported = pd.read_csv(PROJECT_CSV)
    expected = focus.set_index(key).reindex(exported.set_index(key).index).reset_index()
    report.check('Premier League working CSV',
                 len(exported) == len(focus) and not exported.duplicated(key).any() and
                 all(same(exported[col], expected[col]).all() for col in PROJECT_COLUMNS),
                 f'{len(exported):,} outfield league-season rows and {len(PROJECT_COLUMNS)} columns')
    for col, target in FBREF.items():
        metric = profiles[target]
        if metric.notna().any() and metric.lt(0).any():
            report.check(f'Profile range of {target}', False, f'{col} must be nonnegative')

    doc = Path('output/project_player_cards.html').read_text(encoding='utf-8')
    embedded = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',
                                    doc, flags=re.S)[1])
    cards = pd.DataFrame(embedded['data'], columns=embedded['columns'])
    scope_key = ['player_key', 'season']
    seasonal = profiles.assign(_year=profiles.season)
    history = profiles.assign(_year='Overall')
    inputs = add_attempts(pd.concat([seasonal, history], ignore_index=True))
    inputs = inputs.assign(season=inputs.pop('_year'))
    aggregates = inputs.groupby(scope_key)[TOTAL_FIELDS].sum(min_count=1)
    actual = cards.set_index(scope_key)
    aggregated = aggregates.reindex(actual.index)
    totals_ok = actual.index.is_unique and set(actual.index) == set(aggregates.index)
    totals_ok &= all(close(actual[col], aggregated[col]).all() for col in TOTAL_FIELDS)
    report.check('Project card season and Overall totals',
                 totals_ok, f'{len(actual):,} card scopes checked for {len(TOTAL_FIELDS)} totals')

    rank_errors = []
    for metric, (num, den) in PERCENTILE_INPUTS.items():
        valid = inputs[num].notna() & inputs[den].gt(0)
        share = metric in SHARES
        if share:
            valid &= inputs[num].le(inputs[den])
        sums = inputs.loc[valid].groupby(scope_key)[[num, den]].sum()
        rates = sums[num].div(sums[den]).mul(100 if share else 90).reindex(actual.index)
        name = 'pass_acc' if metric == 'pass_accuracy' else metric
        eligible = rates.where(actual.fbref_minutes.ge(PEER_MINUTES))
        groups = eligible.groupby([actual.index.get_level_values('season'), actual.primary_group])
        expected_rank = groups.rank(pct=True).mul(100).round()
        expected_peers = groups.transform('count').where(eligible.notna())
        if (not close(actual[f'rank_{name}'], expected_rank).all()
                or not close(actual[f'peers_{name}'], expected_peers).all()
                or (share and not close(actual[metric], rates).all())):
            rank_errors.append(name)
    report.check('Project card percentile, peer and pooled percentage arithmetic',
                 not rank_errors, f'{len(PERCENTILE_INPUTS)} metrics; {len(rank_errors)} mismatches'
                 + (f' in {", ".join(rank_errors)}' if rank_errors else ''))

    overall = actual.xs('Overall', level='season')
    editions = (profiles.loc[profiles.fifa_edition.notna()]
                .sort_values(['season', 'fbref_minutes', 'league'], ascending=[False, False, True])
                .drop_duplicates(['player_key', 'fifa_edition']))
    mean = editions.groupby('player_key')[EA_ATTRIBUTE_FIELDS].mean().round(1).reindex(overall.index)
    report.check('Overall EA attributes count each game edition once',
                 all(close(overall[col], mean[col]).all() for col in EA_ATTRIBUTE_FIELDS),
                 f'{len(EA_ATTRIBUTE_FIELDS)} ratings verified across {len(overall):,} player cards')
    vitinha = overall.loc[overall.index.str.startswith('vitinha|2000')]
    report.check('Same-name player regression',
                 len(vitinha) == 2 and
                 vitinha.loc['vitinha|2000|ferreira', 'clubs'].find('Genoa') == -1 and
                 'Genoa' in vitinha.loc['vitinha|2000|oliveira', 'clubs'],
                 'PSG and Marseille/Genoa Vitinha have different cards and totals')
    legacy = json.loads(Path('data/master/players.json').read_text(encoding='utf-8'))
    report.check('Fresh nested JSON covers master player identities',
                 {row['player_key'] for row in legacy} == set(master.player_key) and
                 len(legacy) == master.player_key.nunique(),
                 f'{len(legacy):,} nested cards; original HTML is a preserved snapshot')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--match-results', type=Path,
                        help='Directory of Football-Data CSVs named e.g. 2223-E0.csv')
    args = parser.parse_args()
    master = read('data/master/player_seasons.csv')
    standard = read('data/clean/players/standard.csv').loc[lambda d: d.league.isin(BIG5)]
    teams = read('data/clean/teams/standard.csv').loc[lambda d: d.league.isin(BIG5)]
    scout = read('data/clean/scout_base.csv')
    report = Report()
    report.log('# Data quality audit')
    report.log(f'\nMaster table: **{len(master):,} player-club-season rows and {master.shape[1]} columns**.')
    report.log('See the [audit notes](DATA_AUDIT.md) for corrections, sources and limitations, '
               'and the [exception log](DATA_AUDIT_EXCEPTIONS.csv) for individual discrepancies.')
    report.heading('Source provenance and derived league rates')
    audit_clean_files(report)
    audit_sources(report, master, standard, scout)
    report.heading('Counts and coverage by season')
    report.log('| Season | Club rows | Understat | SofaScore | EA roster | EA best position | Tracking speed |')
    report.log('|---|---:|---:|---:|---:|---:|---:|')
    for season, rows in master.groupby('season_label'):
        counts = rows[['us_player_id', 'ss_player_id', 'fifa_id', 'fifa_best_position', 'ss_topSpeed']].count()
        report.log('| ' + ' | '.join([season, f'{len(rows):,}', *[f'{n:,}' for n in counts]]) + ' |')
    report.heading('Team and fixture reconciliation')
    league_audit(report, master, teams, args.match_results)
    report.heading('Barcelona and World Cup companion data')
    event_audit(report)
    report.heading('Published CSV, adjusted table and player cards')
    audit_cards(report, master, teams)
    report.write()
    print(f'{len(report.failures)} failed checks and {len(report.flags)} logged exceptions. See docs/DATA_QUALITY.md')
    if report.failures:
        print('\n'.join(report.failures))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
