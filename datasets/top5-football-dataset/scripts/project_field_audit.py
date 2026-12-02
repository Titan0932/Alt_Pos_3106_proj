"""Inventory master columns and measure coverage before selecting model features."""
from pathlib import Path

import pandas as pd

from project_profiles import (
    CORE_METRICS, EA_CONTEXT, FBREF, PREMIER_LEAGUE, SOFASCORE, TRACKING, UNDERSTAT,
)
from season_pull import write_csv

AUDIT_CSV = Path('docs/PROJECT_FIELD_AUDIT.csv')
METADATA = {
    'league': 'league', 'season': '', 'season_label': 'season', 'team': 'clubs',
    'player': 'player', 'player_key': 'player_key', 'nation': '', 'pos': 'position_groups', 'age': '', 'born': '', 'identity_birth_year': 'birth_year',
    'nineties': '', 'season_nineties': '', 'multi_club': '', 'ss_player_id': 'sofascore_player_id',
    'us_player_id': '', 'us_match_method': '', 'ss_match_method': '', 'fifa_match_method': '',
    'fifa_height_cm': 'fifa_height_cm', 'fifa_weight_kg': 'fifa_weight_kg',
    'ss_id': '', 'fifa_id': '', 'playing_time_min': 'fbref_minutes',
    'playing_time_mp': 'appearances', 'playing_time_starts': 'starts',
    'us_minutes': 'understat_minutes', 'ss_minutesPlayed': 'sofascore_minutes',
}
GOALKEEPING = {
    'ss_saves', 'ss_penaltyFaced', 'ss_penaltySave', 'ss_savedShotsFromInsideTheBox',
    'ss_savedShotsFromOutsideTheBox', 'ss_punches', 'ss_runsOut', 'ss_successfulRunsOut',
    'ss_highClaims', 'ss_crossesNotClaimed', 'ss_savesCaught', 'ss_savesParried',
    'ss_goalKicks', 'ss_goalsPrevented',
}
REPEATS = {
    'fb_g_a': 'Sum goals and assists if this composite is needed.',
    'fb_sot_pct': 'Calculate shot accuracy from shots on target and shots.',
    'fb_g_sh': 'Calculate goals per shot when testing finishing.',
    'us_shots': 'Use FBref shots as the single shot-volume input; compare sources separately.',
    'us_key_passes': 'Use SofaScore key passes in this extract; verify definitions before substituting.',
    'np_g_minus_xg': 'Derive from Understat non-penalty goals and expected goals when needed.',
    'ss_goals': 'Use FBref goals and compare source agreement by player and season.',
    'ss_assists': 'Use FBref assists and retain this alternate provider definition for checks.',
    'ss_goalsAssistsSum': 'Combined value repeats the two underlying counts.',
    'ss_totalShots': 'Use FBref shots for overall volume and this source for its shot splits.',
    'ss_shotsOnTarget': 'Use FBref shots on target and keep the alternate source for checks.',
    'ss_yellowCards': 'Use FBref yellow cards for profile context.',
    'ss_redCards': 'Use FBref red cards; retain this as an alternate source.',
    'ss_inaccuratePasses': 'Use the attempt and completion counts to calculate unsuccessful passes.',
    'ss_goalConversionPercentage': 'A finishing summary overlaps goals and shots.',
    'ss_scoringFrequency': 'Goals and exposure describe the same scoring frequency.',
    'ss_totalDuelsWon': 'Keep aerial and ground duel wins as separate outfield measurements.',
    'ss_totalDuelsWonPercentage': 'Keep aerial and ground success rates as separate measurements.',
    'ss_totalAttemptAssist': 'Use the declared key-pass measure; keep this for provider comparisons.',
    'ss_expectedGoals': 'Keep the Understat xG model consistent in the main profiles.',
    'ss_expectedAssists': 'Keep the Understat xA model consistent in the main profiles.',
    'ss_matchesStarted': 'Use the FBref club-stint starts when consolidating a league season.',
    'ss_appearances': 'Use FBref club-stint appearances in the project profile.',
    'ss_outfielderBlocks': 'Use blocked shots consistently; this additional block field is sparse by season.',
}
RATE_INPUTS = {field for group in CORE_METRICS.values()
               for _, numerator, denominator in group for field in (numerator, denominator)}
CORE_FIELDS = RATE_INPUTS | {'aerials_lost', 'duels_lost'}
PROJECT_NAMES = {**FBREF, **UNDERSTAT, **SOFASCORE, **TRACKING, **METADATA,
                 **dict(zip(EA_CONTEXT, EA_CONTEXT))}
FIELD_REASONS = {
    'pos': ('Metadata or exposure', 'Broad FBref groups describe the season row. Detailed role labels require lineups.'),
    'fb_gls': ('Extended match or context', 'Keep as output context and an optional finishing feature.'),
    'fb_ast': ('Extended match or context', 'Keep as output context; compare it with chance creation separately.'),
    'fb_crdy': ('Extended match or context', 'Keep as discipline context; cards are sparse as a role signal.'),
    'fb_crdr': ('Extended match or context', 'Keep as discipline context; red cards are rare.'),
    'ss_ballRecovery': ('Extended match or context', 'Useful for regains; the 2022/23 coverage gap limits comparisons.'),
    'ss_possessionWonAttThird': ('Core match candidate', 'Counts attacking-third regains, one outcome of pressing.'),
    'ss_shotsFromInsideTheBox': ('Extended match or context', 'Shows shot location. Compare box frequency or share with the main shot measure.'),
    'ss_shotsFromOutsideTheBox': ('Extended match or context', 'Shows shot location. Box and outside-box counts overlap total volume.'),
    'ss_errorLeadToShot': ('Extended match or context', 'Keep for rare-event review. Compare accounts with enough minutes.'),
}
MARKET = {'fifa_value_eur', 'fifa_wage_eur', 'fifa_release_clause_eur',
          'fifa_joined', 'fifa_contract_start', 'fifa_contract_end'}


def source_grain(field):
    if field.endswith('_match_method') or field in {'player_key', 'identity_birth_year'}:
        return 'Derived identity or join evidence', 'see source identity rules'
    if field.startswith('ss_'):
        return 'SofaScore', 'player–league–season'
    if field.startswith('us_'):
        return 'Understat', 'player–league–season'
    if field.startswith('fifa_'):
        return 'SoFIFA', 'player–game roster'
    if field.endswith('_p90') or field in {'season_nineties', 'multi_club', 'np_g_minus_xg'}:
        return 'Derived', 'see source and denominator'
    return 'FBref', 'player–club–league–season'


def decision(field):
    name = PROJECT_NAMES.get(field, '')
    if field in FIELD_REASONS:
        return FIELD_REASONS[field]
    if field in METADATA:
        return 'Metadata or exposure', 'Use for joins, minutes, grouping or display.'
    if field in TRACKING:
        return 'Measured tracking', 'Keep for a season-specific analysis; coverage starts in 2025/26.'
    if field in EA_CONTEXT:
        return 'Game-roster context', 'Use as reference with the game edition, outside the match feature set.'
    if field in GOALKEEPING or field.startswith('fifa_gk_'):
        return 'Goalkeeper analysis', 'Keep with the source for a separate goalkeeper task.'
    if field in MARKET:
        return 'Archive only', 'Roster economics and dates answer a different scouting question.'
    if field.startswith('fifa_'):
        return 'Game-roster reference', 'Game ratings or roster labels can encode positional judgments.'
    if field in REPEATS:
        return 'Cross-check or derive', REPEATS[field]
    if field.endswith('Percentage'):
        return 'Cross-check or derive', 'Retain the provider rate for checks. Prefer a validated success/attempt pair.'
    if field.endswith('_p90'):
        return 'Cross-check or derive', 'Recompute from matched provider exposure and the required row grain.'
    if name in CORE_FIELDS:
        return 'Core match candidate', 'Prioritize for event-level equivalents and display comparisons.'
    if name:
        return 'Extended match or context', 'Keep for targeted comparisons, availability checks or sensitivity tests.'
    if field in {'ss_rating', 'ss_totalRating', 'ss_countRating', 'ss_totwAppearances'}:
        return 'Rating context', 'An aggregate provider judgment or rating exposure. Keep outside event inputs.'
    if field.startswith('ss_'):
        return 'Specialist match detail', 'Keep in the master for situational analysis or provider cross-checks.'
    return 'Review before use', 'Confirm the field definition and aggregation before adding it to a feature set.'


def write_audit(path=Path('data/master/player_seasons.csv')):
    master = pd.read_csv(path, low_memory=False)
    observed = master.loc[master.playing_time_min.gt(0) &
                          master.pos.str.contains(r'(?:^|,)(?:DF|MF|FW)(?:,|$)', na=False)]
    premier = observed.loc[observed.league.eq(PREMIER_LEAGUE)]
    rows = []
    for field in master:
        source, grain = source_grain(field)
        use, reason = decision(field)
        counts = {f'epl_{season}_populated_pct': round(group[field].notna().mean() * 100, 1)
                  for season, group in premier.groupby('season', sort=True)}
        fields = {
            'master_column': field, 'source': source, 'grain': grain,
            'recommendation': use, 'reason': reason,
            'project_column': PROJECT_NAMES.get(field, ''),
        }
        fields.update(counts)
        fields['top5_outfield_populated_pct'] = round(observed[field].notna().mean() * 100, 1)
        fields['epl_observed_zeros'] = (int(premier[field].eq(0).sum())
                                        if pd.api.types.is_numeric_dtype(premier[field]) else None)
        rows.append(fields)
    write_csv(pd.DataFrame(rows), AUDIT_CSV, index=False)
    print(f'{len(rows):,} audited master fields -> {AUDIT_CSV}')
