"""SoFIFA attribute groups shared by the two player-card builders."""

EA_ATTRIBUTES = {
    'technical': {
        'crossing': 'fifa_crossing', 'finishing': 'fifa_finishing',
        'heading': 'fifa_heading_accuracy', 'short_passing': 'fifa_short_passing',
        'volleys': 'fifa_volleys', 'dribbling': 'fifa_dribbling',
        'curve': 'fifa_curve', 'fk_accuracy': 'fifa_fk_accuracy',
        'long_passing': 'fifa_long_passing', 'ball_control': 'fifa_ball_control',
        'shot_power': 'fifa_shot_power', 'long_shots': 'fifa_long_shots',
        'standing_tackle': 'fifa_standing_tackle',
        'sliding_tackle': 'fifa_sliding_tackle', 'penalties': 'fifa_penalties',
    },
    'mental': {
        'aggression': 'fifa_aggression', 'interceptions': 'fifa_interceptions',
        'att_positioning': 'fifa_attack_position', 'vision': 'fifa_vision',
        'composure': 'fifa_composure', 'def_awareness': 'fifa_defensive_awareness',
        'reactions': 'fifa_reactions',
    },
    'physical': {
        'acceleration': 'fifa_acceleration', 'sprint_speed': 'fifa_sprint_speed',
        'pace': 'fifa_pace', 'agility': 'fifa_agility', 'balance': 'fifa_balance',
        'jumping': 'fifa_jumping', 'stamina': 'fifa_stamina',
        'strength': 'fifa_strength',
    },
}
