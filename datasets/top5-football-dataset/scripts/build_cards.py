"""Build the human-facing layer on top of the flat dataset.

Produces data/master/players.json: one nested object per player with identity,
EA attributes, real match output per season, on-ball/defensive detail, and
PERCENTILE RANKS within position group (what makes a card readable at a glance).
The flat CSV stays the machine/ML surface; this is the presentation surface.
"""
import json
import math
import os

import numpy as np
import pandas as pd

from card_attributes import EA_ATTRIBUTES
from card_fields import DEF, ONBALL

m = pd.read_csv('data/master/player_seasons.csv', low_memory=False)
m['season'] = m.season.astype(str)
us_n = m.us_minutes.where(m.us_minutes.gt(0)).div(90)
ss_n = m.ss_minutesPlayed.where(m.ss_minutesPlayed.gt(0)).div(90)

# ---- derived per-90s used for percentile ranks ----
D = {
    'npxg_p90': m.us_np_xg / us_n,
    'xa_p90': m.us_xa / us_n,
    'xgchain_p90': m.us_xg_chain / us_n,
    'shots_p90': m.us_shots / us_n,
    'key_passes_p90': m.ss_keyPasses / ss_n,
    'press_att3rd_p90': m.ss_possessionWonAttThird / ss_n,
    'recoveries_p90': m.ss_ballRecovery / ss_n,
    'tackles_p90': m.ss_tackles / ss_n,
    'interceptions_p90': m.ss_interceptions / ss_n,
    'clearances_p90': m.ss_clearances / ss_n,
    'dribbles_p90': m.ss_successfulDribbles / ss_n,
    'fouled_p90': m.ss_wasFouled / ss_n,
    'touches_p90': m.ss_touches / ss_n,
    'final_third_passes_p90': m.ss_accurateFinalThirdPasses / ss_n,
    'opp_half_passes_p90': m.ss_accurateOppositionHalfPasses / ss_n,
    'pass_acc': m.ss_accuratePassesPercentage,
    'aerial_pct': m.ss_aerialDuelsWonPercentage,
    'ground_duel_pct': m.ss_groundDuelsWonPercentage,
}
for k, v in D.items():
    m[k] = v


def group(pos):
    p = str(pos)
    if 'GK' in p:
        return 'GK'
    if 'DF' in p:
        return 'DF'
    if 'MF' in p:
        return 'MF'
    return 'FW'


m['pos_group'] = m.pos.map(group)

# Compare position peers within the same season and count each league total once.
PCT = list(D)
league_profile = ['player_key', 'season', 'league']
ranked = (m.loc[m.season_nineties.ge(8)].sort_values('nineties', ascending=False)
          .drop_duplicates(league_profile))
pcts = (ranked.groupby(['season', 'pos_group'])[PCT].rank(pct=True)
        .mul(100).add_prefix('pct_'))
m = m.merge(ranked[league_profile + ['pos_group']].join(pcts),
            on=league_profile + ['pos_group'], how='left', validate='m:1')



def clean(v, dp=None):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return round(float(v), 2 if dp is None else dp)
    return str(v)


def pack(spec, row, dp=None):
    out = {}
    for k, col in spec.items():
        val = clean(row.get(col), dp)
        if val is not None:
            out[k] = val
    return out


cards = []
for player_key, rows in m.groupby('player_key'):
    rows = rows.sort_values(['season', 'nineties'])
    last = rows.iloc[-1]
    seasons = []
    for _, r in rows.iterrows():
        seasons.append({
            'season': clean(r.season_label), 'team': clean(r.team),
            'league': clean(r.league), 'nineties': clean(r.nineties, 1),
            'fifa_edition': clean(r.get('fifa_edition')),
            'best_position': clean(r.get('fifa_best_position')),
            'goals': clean(r.get('fb_gls'), 0), 'assists': clean(r.get('fb_ast'), 0),
            'xg': clean(r.us_xg), 'npxg': clean(r.us_np_xg), 'xa': clean(r.us_xa),
            'xg_chain': clean(r.us_xg_chain), 'shots': clean(r.us_shots, 0),
            'on_ball': pack(ONBALL, r, 1), 'defensive': pack(DEF, r, 1),
        })
    pcts = {}
    for c in PCT:
        v = clean(last.get('pct_' + c), 0)
        if v is not None:
            pcts[c] = v
    cards.append({
        'player': last.player, 'player_key': player_key,
        'team': clean(last.team), 'league': clean(last.league),
        'position': clean(last.pos), 'pos_group': clean(last.pos_group),
        'identity': {
            'age': clean(last.age, 0), 'nation': clean(last.get('nation')),
            'height': clean(last.get('fifa_height')),
            'foot': clean(last.get('fifa_foot')),
            'best_position': clean(last.get('fifa_best_position')),
            'fifa_edition': clean(last.get('fifa_edition')),
            'overall': clean(last.get('fifa_overall_rating'), 0),
            'potential': clean(last.get('fifa_potential'), 0),
            'value_eur': clean(last.get('fifa_value_eur'), 0),
            'release_clause_eur': clean(last.get('fifa_release_clause_eur'), 0),
            'wage_eur': clean(last.get('fifa_wage_eur'), 0),
            'contract_start': clean(last.get('fifa_contract_start'), 0),
            'contract_end': clean(last.get('fifa_contract_end'), 0),
            'playstyles': clean(last.get('fifa_playstyles')),
        },
        'attributes': {k: pack(v, last, 0) for k, v in EA_ATTRIBUTES.items()},
        'seasons': seasons,
        'percentiles': pcts,
    })

cards.sort(key=lambda c: -(c['identity'].get('overall') or 0))
with open('data/master/players.json', 'w', encoding='utf-8') as f:
    json.dump(cards, f, ensure_ascii=False, separators=(',', ':'))

size = os.path.getsize('data/master/players.json') / 1e6
print(str(len(cards)) + ' player cards -> data/master/players.json (%.1f MB)' % size)
print('card keys:', list(cards[0]))
print('percentile metrics:', len(PCT))
