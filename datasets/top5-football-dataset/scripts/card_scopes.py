"""Summarize the Scout Room measures by season and across the dataset window."""
import pandas as pd

from card_fields import DEF, ONBALL
from project_profiles import (
    EA_ATTRIBUTE_FIELDS, EA_CARD_FIELDS, EA_CONTEXT, PEER_MINUTES, SOFASCORE,
    add_attempts,
)

PLAYER = ['player_key']
SCOPE_TOTALS = {
    'Minutes': 'fbref_minutes', 'Matches': 'appearances',
    'Goals': 'goals', 'Assists': 'assists', 'xG': 'expected_goals',
    'Non-penalty xG': 'non_penalty_expected_goals', 'xA': 'expected_assists',
    'xG chain': 'xg_chain', 'Shots': 'understat_shots',
}
SHARES = {
    'pass_accuracy': ('pass_completions', 'pass_attempts'),
    'aerial_pct': ('aerials_won', 'aerial_attempts'),
    'ground_duel_pct': ('ground_duels_won', 'ground_attempts'),
}
ON_BALL = {key: SOFASCORE.get(field, key) for key, field in ONBALL.items()}
DEFENDING = {key: SOFASCORE.get(field, key) for key, field in DEF.items()}
PERCENTILE_INPUTS = {
    'npxg_p90': ('non_penalty_expected_goals', 'understat_minutes'),
    'xa_p90': ('expected_assists', 'understat_minutes'),
    'xgchain_p90': ('xg_chain', 'understat_minutes'),
    'shots_p90': ('understat_shots', 'understat_minutes'),
    **{key: (SOFASCORE[value], 'sofascore_minutes') for key, value in {
        'key_passes_p90': 'ss_keyPasses', 'dribbles_p90': 'ss_successfulDribbles',
        'touches_p90': 'ss_touches', 'opp_half_passes_p90': 'ss_accurateOppositionHalfPasses',
        'final_third_passes_p90': 'ss_accurateFinalThirdPasses',
        'press_att3rd_p90': 'ss_possessionWonAttThird', 'recoveries_p90': 'ss_ballRecovery',
        'tackles_p90': 'ss_tackles', 'interceptions_p90': 'ss_interceptions',
        'clearances_p90': 'ss_clearances', 'fouled_p90': 'ss_wasFouled',
    }.items()},
    **SHARES,
}
TOTAL_FIELDS = list(dict.fromkeys([
    *SCOPE_TOTALS.values(), *ON_BALL.values(), *DEFENDING.values(),
]))
TOTAL_FIELDS = [field for field in TOTAL_FIELDS if field not in SHARES]


def combined_labels(values, delimiter):
    labels = dict.fromkeys(part for value in values.dropna() for part in value.split(delimiter))
    return delimiter.join(labels)


def summarize(profiles, keys):
    """Sum disjoint league totals and compute rates using matched denominators."""
    groups = profiles.groupby(keys, dropna=False, sort=False)
    totals = groups[TOTAL_FIELDS].sum(min_count=1)
    counts = groups[TOTAL_FIELDS].count()
    size = groups.size()

    group_minutes = totals.fbref_minutes
    by_position = profiles.groupby([*keys, 'primary_group'], dropna=False)['fbref_minutes'].sum()
    primary = (by_position.rename('minutes').reset_index()
               .sort_values(['minutes', 'primary_group'], ascending=[False, True])
               .drop_duplicates(keys).set_index(keys)['primary_group'])
    output = totals.assign(
        primary_group=primary, league_seasons=size,
        player=groups.player.first(), birth_year=groups.birth_year.first(),
        clubs=groups.clubs.agg(combined_labels, ' / '),
        leagues=groups.league.agg(combined_labels, ' / '),
        position_groups=groups.position_groups.agg(combined_labels, ','),
        age=groups.age.first(), nation=groups.nation.first(),
    )
    roster = profiles.loc[profiles.fifa_edition.notna()].drop_duplicates(keys).copy()
    roster['roster_season'] = roster.season
    output = output.join(roster.set_index(keys)[EA_CONTEXT + EA_CARD_FIELDS + ['roster_season']])

    rates = {}
    for metric, (numerator, denominator) in PERCENTILE_INPUTS.items():
        n, d = profiles[numerator], profiles[denominator]
        share = metric in SHARES
        usable = n.notna() & d.gt(0)
        if share:
            usable &= n.le(d)
        values = pd.DataFrame({'numerator': n.where(usable), 'denominator': d.where(usable)})
        by_scope = values.groupby([profiles[key] for key in keys], dropna=False)
        sums = by_scope.sum(min_count=1)
        if share:
            output[metric] = sums.numerator.mul(100).div(sums.denominator)
            counts[metric] = by_scope.numerator.count()
        rank_key = 'pass_acc' if metric == 'pass_accuracy' else metric
        rates[rank_key] = sums.numerator.mul(100 if share else 90).div(sums.denominator)

    eligible = output.loc[group_minutes.ge(PEER_MINUTES)]
    peer_keys = [eligible.primary_group]
    if 'season' in keys:
        peer_keys.append(eligible.index.get_level_values('season'))
    comparable = pd.DataFrame(rates).loc[eligible.index]
    grouped = comparable.groupby(peer_keys)
    ranks = grouped.rank(pct=True).mul(100).round().add_prefix('rank_')
    peers = grouped.transform('count').where(comparable.notna()).add_prefix('peers_')
    output = output.join(ranks).join(peers)
    partial = counts.gt(0) & counts.lt(size, axis=0)
    output['partial'] = [
        {field: int(row[field]) for field, flagged in flags.items() if flagged}
        for row, flags in zip(counts.to_dict('records'), partial.to_dict('records'))
    ]
    return output.reset_index()


def build_scopes(profiles):
    ordered = add_attempts(profiles).sort_values(
        ['season', 'fbref_minutes', 'league'], ascending=[False, False, True])
    season = summarize(ordered, [*PLAYER, 'season'])
    overall = summarize(ordered, PLAYER).set_index(PLAYER)

    # One roster per edition keeps the shared FC 26 snapshot from receiving
    # double weight. Roster metadata in the overall view still uses the latest
    # available snapshot.
    editions = (ordered.loc[ordered.fifa_edition.notna()]
                .drop_duplicates([*PLAYER, 'fifa_edition'])
                .groupby(PLAYER, dropna=False))
    mean_attributes = editions[EA_ATTRIBUTE_FIELDS].mean().round(1)
    edition_counts = editions.size()
    overall = overall.drop(columns=EA_ATTRIBUTE_FIELDS).join(mean_attributes)
    overall['attribute_editions'] = edition_counts
    counts = editions[EA_ATTRIBUTE_FIELDS].count()
    partial = counts.gt(0) & counts.lt(edition_counts, axis=0)
    partial_attributes = pd.Series([
        {field: int(row[field]) for field, flagged in flags.items() if flagged}
        for row, flags in zip(counts.to_dict('records'), partial.to_dict('records'))
    ], index=counts.index, name='attribute_partial', dtype='object')
    overall = overall.join(partial_attributes).reset_index().assign(season='Overall')

    combined = pd.concat([season, overall], ignore_index=True)
    return combined.sort_values(['player', 'birth_year', 'season'])
