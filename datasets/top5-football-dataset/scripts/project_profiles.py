"""Project-facing league-season data and per-90 comparisons from the master table."""
from pathlib import Path

import pandas as pd

from card_attributes import EA_ATTRIBUTES

PROJECT_CSV = Path('data/project/premier_league_seasons.csv')
PREMIER_LEAGUE = 'ENG-Premier League'
PEER_MINUTES = 450

IDENTITY = ['player_key', 'league', 'season_label']
FBREF = {
    'playing_time_min': 'fbref_minutes',
    'fb_gls': 'goals',
    'fb_ast': 'assists',
    'fb_sh': 'shots',
    'fb_sot': 'shots_on_target',
    'playing_time_mp': 'appearances',
    'playing_time_starts': 'starts',
    'fb_crdy': 'yellow_cards',
    'fb_crdr': 'red_cards',
}
UNDERSTAT = {
    'us_minutes': 'understat_minutes',
    'us_xg': 'expected_goals',
    'us_np_xg': 'non_penalty_expected_goals',
    'us_xa': 'expected_assists',
    'us_np_goals': 'non_penalty_goals',
    'us_xg_chain': 'xg_chain',
    'us_xg_buildup': 'xg_buildup',
}
SOFASCORE = {
    'ss_player_id': 'sofascore_player_id',
    'ss_minutesPlayed': 'sofascore_minutes',
    'ss_keyPasses': 'key_passes',
    'ss_totalPasses': 'pass_attempts',
    'ss_accuratePasses': 'pass_completions',
    'ss_accurateFinalThirdPasses': 'final_third_pass_completions',
    'ss_accurateCrosses': 'completed_crosses',
    'ss_successfulDribbles': 'successful_dribbles',
    'ss_tackles': 'tackles',
    'ss_interceptions': 'interceptions',
    'ss_clearances': 'clearances',
    'ss_possessionWonAttThird': 'possession_won_attacking_third',
    'ss_aerialDuelsWon': 'aerials_won',
    'ss_aerialLost': 'aerials_lost',
    'ss_bigChancesCreated': 'big_chances_created',
    'ss_bigChancesMissed': 'big_chances_missed',
    'ss_shotsFromInsideTheBox': 'shots_inside_box',
    'ss_shotsFromOutsideTheBox': 'shots_outside_box',
    'ss_touches': 'touches',
    'ss_accurateOwnHalfPasses': 'own_half_pass_completions',
    'ss_totalOwnHalfPasses': 'own_half_pass_attempts',
    'ss_accurateOppositionHalfPasses': 'opposition_half_pass_completions',
    'ss_totalOppositionHalfPasses': 'opposition_half_pass_attempts',
    'ss_accurateLongBalls': 'long_pass_completions',
    'ss_totalLongBalls': 'long_pass_attempts',
    'ss_totalCross': 'cross_attempts',
    'ss_totalContest': 'dribble_attempts',
    'ss_dispossessed': 'dispossessed',
    'ss_possessionLost': 'possessions_lost',
    'ss_ballRecovery': 'ball_recoveries',
    'ss_tacklesWon': 'tackles_won',
    'ss_blockedShots': 'shots_blocked',
    'ss_dribbledPast': 'dribbled_past',
    'ss_groundDuelsWon': 'ground_duels_won',
    'ss_duelLost': 'duels_lost',
    'ss_fouls': 'fouls_committed',
    'ss_wasFouled': 'fouls_won',
    'ss_errorLeadToShot': 'errors_leading_to_shot',
    'ss_errorLeadToGoal': 'errors_leading_to_goal',
}
TRACKING = {
    'ss_topSpeed': 'top_speed_kmh',
    'ss_kilometersCovered': 'distance_km',
    'ss_numberOfSprints': 'sprints',
}
EA_CONTEXT = [
    'fifa_best_position', 'fifa_edition', 'fifa_foot', 'fifa_height',
    'fifa_weight', 'fifa_overall_rating',
]
EA_ATTRIBUTE_FIELDS = [field for group in EA_ATTRIBUTES.values() for field in group.values()]
EA_CARD_FIELDS = [
    *EA_ATTRIBUTE_FIELDS, 'fifa_playstyles', 'fifa_potential', 'fifa_value_eur',
    'fifa_release_clause_eur', 'fifa_wage_eur', 'fifa_contract_end',
]
METADATA = ['player_key', 'player', 'birth_year', 'league', 'season', 'clubs', 'position_groups', 'primary_group']
PROJECT_COLUMNS = [
    *METADATA, *FBREF.values(), *UNDERSTAT.values(), *SOFASCORE.values(),
    *TRACKING.values(), *EA_CONTEXT, 'fifa_height_cm', 'fifa_weight_kg',
]

# Each display metric uses exposure from the same provider as its numerator.
CORE_METRICS = {
    'Shooting and creation': [
        ('Shots', 'shots', 'fbref_minutes'),
        ('Shots on target', 'shots_on_target', 'fbref_minutes'),
        ('Non-penalty xG', 'non_penalty_expected_goals', 'understat_minutes'),
        ('Expected assists', 'expected_assists', 'understat_minutes'),
        ('Key passes', 'key_passes', 'sofascore_minutes'),
    ],
    'Passing and dribbling': [
        ('Touches', 'touches', 'sofascore_minutes'),
        ('Pass attempts', 'pass_attempts', 'sofascore_minutes'),
        ('Pass completion', 'pass_completions', 'pass_attempts'),
        ('Final-third completions', 'final_third_pass_completions', 'sofascore_minutes'),
        ('Opposition-half completions', 'opposition_half_pass_completions', 'sofascore_minutes'),
        ('Long-pass completion', 'long_pass_completions', 'long_pass_attempts'),
        ('Completed crosses', 'completed_crosses', 'sofascore_minutes'),
        ('Successful dribbles', 'successful_dribbles', 'sofascore_minutes'),
        ('Dribble success', 'successful_dribbles', 'dribble_attempts'),
    ],
    'Defending and pressing': [
        ('Tackles', 'tackles', 'sofascore_minutes'),
        ('Interceptions', 'interceptions', 'sofascore_minutes'),
        ('Clearances', 'clearances', 'sofascore_minutes'),
        ('Attacking-third ball wins', 'possession_won_attacking_third', 'sofascore_minutes'),
        ('Aerial duels won', 'aerials_won', 'aerial_attempts'),
        ('Ground duels won', 'ground_duels_won', 'ground_attempts'),
    ],
}


EXTENDED_METRICS = {
    'Chance quality and finishing': [
        ('Big chances created', 'big_chances_created', 'sofascore_minutes'),
        ('Big chances missed', 'big_chances_missed', 'sofascore_minutes'),
        ('Shots inside the box', 'shots_inside_box', 'sofascore_minutes'),
        ('Shots outside the box', 'shots_outside_box', 'sofascore_minutes'),
        ('Non-penalty goals', 'non_penalty_goals', 'understat_minutes'),
        ('xG chain', 'xg_chain', 'understat_minutes'),
        ('xG buildup', 'xg_buildup', 'understat_minutes'),
    ],
    'Possession detail': [
        ('Own-half completions', 'own_half_pass_completions', 'sofascore_minutes'),
        ('Own-half pass completion', 'own_half_pass_completions', 'own_half_pass_attempts'),
        ('Opposition-half pass completion', 'opposition_half_pass_completions', 'opposition_half_pass_attempts'),
        ('Long-pass attempts', 'long_pass_attempts', 'sofascore_minutes'),
        ('Cross completion', 'completed_crosses', 'cross_attempts'),
        ('Dribble attempts', 'dribble_attempts', 'sofascore_minutes'),
        ('Dispossessed', 'dispossessed', 'sofascore_minutes'),
        ('Possessions lost', 'possessions_lost', 'sofascore_minutes'),
    ],
    'Defending detail': [
        ('Ball recoveries', 'ball_recoveries', 'sofascore_minutes'),
        ('Tackles won', 'tackles_won', 'tackles'),
        ('Shots blocked', 'shots_blocked', 'sofascore_minutes'),
        ('Dribbled past', 'dribbled_past', 'sofascore_minutes'),
        ('Fouls committed', 'fouls_committed', 'sofascore_minutes'),
        ('Fouls won', 'fouls_won', 'sofascore_minutes'),
        ('Errors leading to shots', 'errors_leading_to_shot', 'sofascore_minutes'),
        ('Errors leading to goals', 'errors_leading_to_goal', 'sofascore_minutes'),
    ],
}


def metric_key(numerator, denominator):
    return f'{numerator}_by_{denominator}'


def load_profiles(path=Path('data/master/player_seasons.csv'), *, scout_card=False):
    required = [*IDENTITY, 'player', 'identity_birth_year', 'team', 'pos', 'playing_time_min']
    understat = {**UNDERSTAT, 'us_shots': 'understat_shots'} if scout_card else UNDERSTAT
    context = ['age', 'nation'] if scout_card else []
    optional = [col for col in [*FBREF, *understat, *SOFASCORE, *TRACKING,
                                *EA_CONTEXT, *EA_CARD_FIELDS, 'fifa_height_cm', 'fifa_weight_kg', *context]
                if col not in required]
    selected = set(required + optional)
    master = pd.read_csv(path, usecols=selected.__contains__)
    missing = set(required) - set(master.columns)
    if missing:
        raise ValueError(f'{path}: missing required columns {sorted(missing)}')
    master = master.reindex(columns=required + optional)
    outfield = master.pos.str.contains(r'(?:^|,)(?:DF|MF|FW)(?:,|$)', na=False)
    recognized = outfield | master.pos.eq('GK') if scout_card else outfield
    master = master.loc[master.playing_time_min.gt(0) & recognized]
    master = master.sort_values(['playing_time_min', 'team'], ascending=[False, True])

    groups = master.groupby(IDENTITY, dropna=False, sort=False)
    totals = groups[list(FBREF)].sum(min_count=1).rename(columns=FBREF)
    roles = groups.pos.agg(lambda values: ','.join(dict.fromkeys(','.join(values).split(','))))
    clubs = groups.team.agg(' / '.join)
    profiles = totals.assign(player=groups.player.first(), birth_year=groups.identity_birth_year.first(),
                             clubs=clubs, position_groups=roles,
                             primary_group=roles.str.split(',').str[0])

    # Stints may repeat league totals. Withhold conflicting fields, and treat a
    # conflicting source identity or minutes denominator as an ambiguous match.
    for fields, anchors in (
        (understat, ['us_minutes']),
        ({**SOFASCORE, **TRACKING}, ['ss_player_id', 'ss_minutesPlayed']),
    ):
        stats = groups[list(fields)].first()
        conflicts = groups[list(fields)].nunique().gt(1)
        stats = stats.mask(conflicts)
        stats.loc[conflicts[anchors].any(axis=1)] = pd.NA
        profiles = profiles.join(stats.rename(columns=fields))

    # Use one roster record per profile so partial EA rows are never combined
    # across club stints. The rows are already ordered by stint minutes.
    roster = master.loc[master.fifa_edition.notna()].drop_duplicates(IDENTITY)
    profiles = profiles.join(roster.set_index(IDENTITY)[EA_CONTEXT + EA_CARD_FIELDS + ['fifa_height_cm', 'fifa_weight_kg']])
    if context:
        profiles = profiles.join(groups[context].first())
    profiles = profiles.reset_index()
    return profiles.rename(columns={'season_label': 'season'})


def add_attempts(profiles):
    return profiles.assign(
        aerial_attempts=profiles.aerials_won + profiles.aerials_lost,
        ground_attempts=profiles.ground_duels_won + profiles.duels_lost - profiles.aerials_lost,
    )


def profile_rates(profiles):
    inputs = add_attempts(profiles)
    values = {}
    for metrics in [*CORE_METRICS.values(), *EXTENDED_METRICS.values()]:
        for _, numerator, denominator in metrics:
            scale = 90 if denominator.endswith('_minutes') else 100
            exposure = inputs[denominator].where(inputs[denominator].gt(0))
            if scale == 100:
                exposure = exposure.where(inputs[numerator].le(exposure))
            values[metric_key(numerator, denominator)] = inputs[numerator].mul(scale).div(exposure)
    return pd.DataFrame(values, index=profiles.index)
