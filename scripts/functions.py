import json
from pathlib import Path

def load_json(path):

    with path.open(encoding="utf-8") as f:
        json_file = json.load(f)

    return json_file

class Team:
    def __init__(self, team_id, team_name):
        self.team_id = team_id
        self.team_name = team_name
        self.matches = []
        self.players = []
    def add_match(self, match):
        self.matches.append(match)
        for player in self.players:
            player.add_match(match)

    def add_player(self, player):
        self.players.append(player)

class Player:
    def __init__(self, player_id, player_name, team, player_nickname=None):
        self.player_id = player_id
        self.player_name = player_name
        self.player_nickname = player_nickname
        self.team = team
        self.matches = []
        self.events_by_match = {}
    def add_match(self, match):
        self.matches.append(match)



PATH_TO_DATA = 'datasets/statsbomb-dataset/data'

COMPETITION_ID = 2
SEASON_ID = 27

team_info = dict()
player_info = dict()

def get_matches_from_season(competition_id, season_id):
    matches_path = Path(PATH_TO_DATA) / "matches" / str(competition_id) / f"{season_id}.json"
    matches = load_json(matches_path)

    return matches

def get_players_from_match(match, team):
    lineups_path = Path(PATH_TO_DATA) / "lineups" / f"{match['match_id']}.json"
    lineups = load_json(lineups_path)

    for lineup in lineups:
        if lineup['team_id'] == team.team_id:
            for player in lineup['lineup']:
                player_id = player['player_id']
                player_name = player['player_name']
                player_nickname = player.get('player_nickname', None)

                if player_id not in player_info:
                    new_player = Player(player_id, player_name, team, player_nickname)
                    team.add_player(new_player)
                    player_info[player_id] = new_player
                else:
                    existing_player = player_info[player_id]
                    if existing_player.team.team_id != team.team_id:
                        existing_player.team.add_player(existing_player)

def get_season_match_data(competition_id, season_id):
    
    matches = get_matches_from_season(competition_id, season_id)
    
    for match in matches:
        home_team_id = match['home_team']['home_team_id']
        home_team_name = match['home_team']['home_team_name']
        away_team_id = match['away_team']['away_team_id']
        away_team_name = match['away_team']['away_team_name']

        if home_team_id not in team_info:
            team_info[home_team_id] = Team(home_team_id, home_team_name)

        if away_team_id not in team_info:
            team_info[away_team_id] = Team(away_team_id, away_team_name)

        get_players_from_match(match, team_info[home_team_id])
        get_players_from_match(match, team_info[away_team_id])

        team_info[home_team_id].add_match(match["match_id"])
        team_info[away_team_id].add_match(match["match_id"])

        get_stats_from_match(match["match_id"])
        
    return

def get_stats_from_match(match_id):
    events_path = Path(PATH_TO_DATA) / "events" / f"{match_id}.json"
    events = load_json(events_path)

    events_by_player = {}
    for player in player_info.values():
        player.events_by_match[match_id] = []

    for event in events:
        player = event.get("player")
        if not player:
            continue

        player_id = player["id"]
        if player_id not in player_info:
            continue

        events_by_player.setdefault(player_id, []).append(event)
        player_info[player_id].events_by_match[match_id].append(event)

    return events_by_player

TEST_MATCH = 3754217

get_season_match_data(COMPETITION_ID, SEASON_ID)

