import json
from pathlib import Path

def load_json(path):

    with path.open(encoding="utf-8") as f:
        json_file = json.load(f)

    return json_file

PATH_TO_DATA = 'datasets/statsbomb-dataset/data'

COMPETITION_ID = 2
SEASON_ID = 27

EVENT_TYPES = [
        "pass attempt", # if it was a pass
        "pass completed", # if the pass was successful
        "pass assist", # if the pass led to a goal
        "cross attempt", # if the pass was a cross
        "key pass attempt", # if the pass led to a shot
        "ball receipt attempt", # if the player attempted to receive the ball
        "ball receipt completed", # if the player successfully received the ball
        "carry attempt", # if the player attempted to carry the ball
        "dribble attempt", # if the player attempted to dribble
        "dribble completed", # if the player successfully dribbled
        "shot attempt", # if the player attempted a shot
        "shot on target", # if the shot was on target
        "goal", # if the shot resulted in a goal
        "dispossessed", # if the player lost the ball to an opponent
        "miscontrol", # if the player lost control of the ball
        "foul committed", # if the player committed a foul
        "foul won", # if the player won a foul
        "pressure", # if the player applied pressure to an opponent
        "ball recovered", # if the player recovered the ball
        "clearance", # if the player cleared the ball
        "block", # if the player blocked a shot or pass
        "interception", # if the player intercepted a pass
        "dribbled past", # if the player was dribbled past by an opponent
        "tackle attempt", # if the player attempted a tackle
        "tackle won", # if the player won a tackle
        "aerial duel attempt", # if the player attempted an aerial duel
        "aerial duel won", # if the player won an aerial duel
    ]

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
        self.position_info = dict()
    def add_match(self, match):
        self.matches.append(match)

team_info = dict()
player_info = dict()

def get_matches_from_season(competition_id, season_id):
    matches_path = Path(PATH_TO_DATA) / "matches" / str(competition_id) / f"{season_id}.json"
    matches = load_json(matches_path)

    return matches

def _parse_match_clock(clock):
    try:
        minutes, seconds = (int(part) for part in clock.split(":"))
    except (AttributeError, ValueError) as error:
        raise ValueError(f"Invalid match clock: {clock!r}") from error
    if minutes < 0 or seconds < 0 or seconds >= 60:
        raise ValueError(f"Invalid match clock: {clock!r}")
    return minutes * 60 + seconds

def _get_match_end_seconds(match_id):
    events_path = Path(PATH_TO_DATA) / "events" / f"{match_id}.json"
    events = load_json(events_path)
    if not isinstance(events, list) or not events:
        raise ValueError(f"Cannot determine match end from {events_path}")

    half_ends = [
        event
        for event in events
        if (event.get("type") or {}).get("name") == "Half End"
    ]
    end_events = half_ends or events
    try:
        return max(
            int(event["minute"]) * 60 + int(event["second"]) for event in end_events
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Cannot determine match end from {events_path}") from error

def get_players_from_match(match, team):
    lineups_path = Path(PATH_TO_DATA) / "lineups" / f"{match['match_id']}.json"
    lineups = load_json(lineups_path)
    match_end_seconds = None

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

                player_obj = player_info[player_id]
                position_minutes = player_obj.position_info.setdefault(
                    match["match_id"], {}
                )
                for interval in player.get("positions", []):
                    start_seconds = _parse_match_clock(interval["from"])
                    end_clock = interval.get("to")
                    if end_clock is None:
                        if match_end_seconds is None:
                            match_end_seconds = _get_match_end_seconds(
                                match["match_id"]
                            )
                        end_seconds = match_end_seconds
                    else:
                        end_seconds = _parse_match_clock(end_clock)

                    if end_seconds < start_seconds:
                        raise ValueError(
                            f"Position interval ends before it starts for player {player_id}"
                        )

                    position_name = interval.get("position") or "Unknown"
                    position_minutes[position_name] = (
                        position_minutes.get(position_name, 0)
                        + (end_seconds - start_seconds) / 60
                    )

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

    accepted_event_ids = [
        30,42,43,14,16,3,38,21,17,2,9,6,10,39,22,4
    ]

    events_path = Path(PATH_TO_DATA) / "events" / f"{match_id}.json"
    events = load_json(events_path)

    for event in events:
        event_type = event.get('type', {}).get('id', None)
        if event_type in accepted_event_ids:
            player_id = event.get('player', {}).get('id', None)
            if player_id not in player_info:
                player_info[player_id] = Player(player_id, event.get('player', {}).get('name', None), event.get('team', {}).get('id', None), None)
            position = event.get('position', {}).get('name', None)
            position_id = event.get('position', {}).get('id', None)
            


        

    

TEST_MATCH = 3754217

get_season_match_data(COMPETITION_ID, SEASON_ID)

