"""Match fields and percentile labels used by the Scout Room cards."""

ONBALL = {
    'touches': 'ss_touches', 'passes': 'ss_totalPasses',
    'pass_accuracy': 'ss_accuratePassesPercentage',
    'own_half_passes': 'ss_accurateOwnHalfPasses',
    'opp_half_passes': 'ss_accurateOppositionHalfPasses',
    'final_third_passes': 'ss_accurateFinalThirdPasses',
    'long_balls': 'ss_accurateLongBalls', 'key_passes': 'ss_keyPasses',
    'big_chances_created': 'ss_bigChancesCreated',
    'dribbles': 'ss_successfulDribbles', 'dispossessed': 'ss_dispossessed',
}
DEF = {
    'press_won_att_third': 'ss_possessionWonAttThird',
    'ball_recoveries': 'ss_ballRecovery', 'tackles': 'ss_tackles',
    'tackles_won': 'ss_tacklesWon', 'interceptions': 'ss_interceptions',
    'clearances': 'ss_clearances', 'blocked_shots': 'ss_blockedShots',
    'aerials_won': 'ss_aerialDuelsWon', 'aerial_pct': 'ss_aerialDuelsWonPercentage',
    'ground_duel_pct': 'ss_groundDuelsWonPercentage', 'was_fouled': 'ss_wasFouled',
    'fouls': 'ss_fouls', 'dribbled_past': 'ss_dribbledPast',
    'error_to_shot': 'ss_errorLeadToShot', 'error_to_goal': 'ss_errorLeadToGoal',
}

PCT_LABELS = [
    ('npxg_p90', 'Non-penalty xG'), ('xa_p90', 'Expected assists'),
    ('xgchain_p90', 'xG chain'), ('shots_p90', 'Shots'),
    ('key_passes_p90', 'Key passes'), ('dribbles_p90', 'Dribbles'),
    ('touches_p90', 'Touches'), ('opp_half_passes_p90', 'Passes in opp half'),
    ('final_third_passes_p90', 'Final-third passes'), ('pass_acc', 'Pass accuracy'),
    ('press_att3rd_p90', 'Press wins, att third'), ('recoveries_p90', 'Ball recoveries'),
    ('tackles_p90', 'Tackles'), ('interceptions_p90', 'Interceptions'),
    ('clearances_p90', 'Clearances'), ('aerial_pct', 'Aerial duels won'),
    ('ground_duel_pct', 'Ground duels won'), ('fouled_p90', 'Fouls won'),
]
