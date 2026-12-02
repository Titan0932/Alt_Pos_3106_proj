"""Build the season and overall Scout Room view and refresh the project extracts."""
import json
from pathlib import Path

from card_attributes import EA_ATTRIBUTES
from card_fields import PCT_LABELS
from card_scopes import DEFENDING, ON_BALL, SCOPE_TOTALS, build_scopes
from project_field_audit import write_audit
from project_profiles import PEER_MINUTES, PREMIER_LEAGUE, PROJECT_COLUMNS, PROJECT_CSV, load_profiles
from season_pull import write_csv


def build():
    profiles = load_profiles()
    focus = profiles.loc[profiles.league.eq(PREMIER_LEAGUE), PROJECT_COLUMNS]
    focus = focus.sort_values(['season', 'player', 'birth_year'])
    write_csv(focus, PROJECT_CSV, index=False)
    write_audit()

    cards = build_scopes(load_profiles(scout_card=True))
    # Escape the only character that can start a closing tag in embedded JSON.
    data = cards.to_json(orient='split', index=False, force_ascii=False).replace('<', '\\u003c')
    config = json.dumps({
        'performance': SCOPE_TOTALS, 'onBall': ON_BALL, 'defending': DEFENDING,
        'attributes': EA_ATTRIBUTES, 'percentiles': PCT_LABELS, 'peerMinutes': PEER_MINUTES,
    }, ensure_ascii=False)
    template = Path(__file__).with_name('templates') / 'project_player_cards.html'
    html = template.read_text(encoding='utf-8').replace('__CONFIG__', config).replace('__DATA__', data)
    viewer = Path('output/project_player_cards.html')
    viewer.parent.mkdir(exist_ok=True)
    viewer.write_text(html, encoding='utf-8')
    print(f'{len(focus):,} Premier League profiles × {len(focus.columns)} columns -> {PROJECT_CSV}')
    print(f'{len(cards):,} season and overall views -> {viewer}')


if __name__ == '__main__':
    build()
