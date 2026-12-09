import argparse
import json
from pathlib import Path
import pandas as pd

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
        "cross completed", # if the cross was successful
        "key passes", # if the pass led to a shot
        "ball receipt attempt", # if the player attempted to receive the ball
        "ball receipt completed", # if the player successfully received the ball
        "carry attempt", # if the player attempted to carry the ball
        "dribble attempt", # if the player attempted to dribble
        "dribble completed", # if the player successfully dribbled
        "shot attempt", # if the player attempted a shot
        "shot on target", # if the shot was on target
        "goal", # if the shot resulted in a goal
        "xG", # xG stat
        "dispossessed", # if the player lost the ball to an opponent
        "miscontrol", # if the player lost control of the ball
        "pressure", # if the player applied pressure to an opponent
        "ball recovery attempt", # if the player attempted to recover the ball
        "ball recovery success", # if the player recovered the ball
        "clearance", # if the player cleared the ball
        "block", # if the player blocked a shot or pass
        "interception", # if the player intercepted a pass
        "dribbled past", # if the player was dribbled past by an opponent
        "tackle attempt", # if the player attempted a tackle
        "tackle won", # if the player won a tackle
        "aerial duel attempt", # if the player attempted an aerial duel
        "aerial duel won", # if the player won an aerial duel
    ]

class Player:
    #constructor
    def __init__(self, player_id, player_name, player_nickname=None):
        self.player_id = player_id
        self.player_name = player_name
        self.player_nickname = player_nickname
        self.positions = dict()
    # add a position to the player's positions dictionary
    def add_position(self, position_id, position_name):
        if position_id not in self.positions:
            self.positions[position_id] = {
                "position_name": position_name,
                "matches_played": 0,
                "seconds_played": 0,
                "events" : dict.fromkeys(EVENT_TYPES, 0)
            }
        return
    # add a match to the player's matches played count
    def add_match(self, position_id):
        if position_id in self.positions:
            self.positions[position_id]["matches_played"] += 1
        return
    # add the amount of seconds played in a position to the player's positions dictionary
    def add_seconds_played(self, position_id, seconds):
        if position_id in self.positions:
            self.positions[position_id]["seconds_played"] += seconds
        return 
    def add_event_count(self, position_id, event_name):
        if position_id in self.positions:
            self.positions[position_id]["events"][event_name] += 1
        return 
    def add_xG(self, position_id, xG_amount):
        if position_id in self.positions:
            self.positions[position_id]["events"]["xG"] += xG_amount
        return
    # print all the player's information
    def get_id(self):
        return self.player_id
    def get_name(self):
        if self.player_nickname is not None:
            return self.player_nickname
        else:
            return self.player_name
    def get_matches_played(self):
        return self.matches_played
    def __str__(self):
        return f"Player ID: {self.player_id}, Name: {self.player_name}, Nickname: {self.player_nickname}, Positions: {self.positions}"

#get all matches from a season given the competition id and season id
def get_matches_from_season(competition_id, season_id):
    matches_path = Path(PATH_TO_DATA) / "matches" / str(competition_id) / f"{season_id}.json"
    matches = load_json(matches_path)

    return matches

#get the amount of seconds from a match clock given in the format "MM:SS"
def get_seconds_from_match_clock(clock):
    minutes, seconds = (int(part) for part in clock.split(":"))
    return minutes * 60 + seconds

# get the elapsed time in seconds between a start time and an end time, taking into account any added time in the first half
def get_elapsed_time(start_time, end_time, first_half_added_time=0):
    if end_time < start_time:
        raise ValueError(f"End time {end_time} is before start time {start_time}")

    added_time_played = 0
    if start_time < (45 * 60):
        if end_time > (45 * 60):
            added_time_played += first_half_added_time
    
    return (end_time - start_time) + added_time_played

# get the amount of added time in seconds for the first and second halves of a match given the match id
def get_added_times_seconds(match_id):
    events_path = Path(PATH_TO_DATA) / "events" / f"{match_id}.json"
    events = load_json(events_path)
    if not isinstance(events, list) or not events:
        raise ValueError(f"Cannot determine match end from {events_path}")
    half_ends = [
        event
        for event in events
        if (event.get("type") or {}).get("name") == "Half End"
    ]
    first_half_ends = [event for event in half_ends if event.get("period") == 1]
    first_half_time = max(int(event["minute"]) * 60 + int(event["second"]) for event in first_half_ends) - 45*60

    second_half_ends = [event for event in half_ends if event.get("period") == 2]
    second_half_time = max(int(event["minute"]) * 60 + int(event["second"]) for event in second_half_ends) - 90*60

    return first_half_time, second_half_time

def update_players_from_match(match_id, players):
    lineups_path = Path(PATH_TO_DATA) / "lineups" / f"{match_id}.json"
    lineups = load_json(lineups_path)
    
    first_half_added_time, second_half_added_time = get_added_times_seconds(match_id)
    final_whistle = 90 * 60 + second_half_added_time

    for lineup in lineups:
        for player in lineup['lineup']:
            player_id = player['player_id']
            if player_id not in players:
                player_obj= Player(player_id, player['player_name'], player.get('player_nickname', None))
                players[player_id] = player_obj
            else:
                player_obj = players[player_id]        

            ejected_time = None
            for card in player.get("cards", []):
                if card.get("card_type") == "red" or card.get("card_type") == "second yellow":
                    ejected_clock = card.get("time")
                    ejected_time = get_seconds_from_match_clock(ejected_clock)
            positions_played_in_match = []
            for interval in player.get("positions", []):

                position_id = interval.get("position_id")
                if position_id == 1:
                    continue
                position_name = interval.get("position")
                if position_id not in positions_played_in_match:
                    player_obj.add_match(position_id)
                    positions_played_in_match.append(position_id)
                start_clock = interval.get("from")
                end_clock = interval.get("to")
                start_time = get_seconds_from_match_clock(start_clock)
                if end_clock is None:
                    end_time = final_whistle
                else:
                    end_time = get_seconds_from_match_clock(end_clock)
                if ejected_time is not None and end_time > ejected_time:
                    end_time = ejected_time
                player_obj.add_position(position_id, position_name)
                player_obj.add_seconds_played(position_id, get_elapsed_time(start_time, end_time, first_half_added_time))
    return


def populate_event_data_for_match(match_id, players):
    events_path = Path(PATH_TO_DATA) / "events" / f"{match_id}.json"
    events = load_json(events_path)

    EVENT_IDS = [
        30, #pass
        42, #ball receipt*
        43, #carry
        14, #dribble
        16, #shot
        3, #dispossessed
        38, #miscontrol
        17, #pressure
        2, #ball recovery
        9, #clearance
        6, #block
        10, #interception
        39, #dribbled past
        4 #duel
        ]
    
    for event in events:

        event_type_id = event.get("type").get("id")
        if event_type_id not in EVENT_IDS:
            continue

        player_id = event.get("player").get("id")
        if player_id is None or player_id not in players:
            continue
        player_obj = players[player_id]
        
        position_id = event.get("position").get("id")
        if position_id is None or position_id not in player_obj.positions:
            continue
        
        match event_type_id:
            case 30:
                attr = event.get("pass")

                if "cross" in attr:
                    player_obj.add_event_count(position_id, "cross attempt")
                    if "outcome" not in attr or not(attr["outcome"]["name"] == "Incomplete"):
                        player_obj.add_event_count(position_id, "cross completed")
                else:
                    player_obj.add_event_count(position_id, "pass attempt")
                    if "outcome" not in attr or not(attr["outcome"]["name"] == "Incomplete"):
                        player_obj.add_event_count(position_id, "pass completed")
                if "goal_assist" in attr and attr["goal_assist"] is True:
                    player_obj.add_event_count(position_id, "pass assist")
                if "shot_assist" in attr and attr["shot_assist"] is True:
                    player_obj.add_event_count(position_id, "key passes")
                if attr is not None and attr.get("aerial_won", None) is True:
                    player_obj.add_event_count(position_id, "aerial duel attempt")
                    player_obj.add_event_count(position_id, "aerial duel won")
            case 42:
                player_obj.add_event_count(position_id, "ball receipt attempt")

                attr = event.get("ball_receipt", None)
                if attr is None or not(attr.get("outcome", {}).get("name", None) == "Incomplete"):
                    player_obj.add_event_count(position_id, "ball receipt completed")

            case 43:
                player_obj.add_event_count(position_id, "carry attempt")
            case 14:
                player_obj.add_event_count(position_id, "dribble attempt")

                attr = event.get("dribble")

                if attr.get("outcome", {}).get("name") == "Complete":
                    player_obj.add_event_count(position_id, "dribble completed")

            case 16:
                attr = event.get("shot")

                player_obj.add_event_count(position_id, "shot attempt")
                xG_amount = float(attr.get("statsbomb_xg", 0))
                player_obj.add_xG(position_id, xG_amount)

                shot_desc = attr.get("outcome", {}).get("name", None)
                                
                if attr is not None and attr.get("aerial_won", None) is True:
                    player_obj.add_event_count(position_id, "aerial duel attempt")
                    player_obj.add_event_count(position_id, "aerial duel won")

                if shot_desc == "Goal":
                    player_obj.add_event_count(position_id, "goal")

                if shot_desc in ["Goal", "Post", "Saved", "Saved to Post"]:
                    player_obj.add_event_count(position_id, "shot on target")

            case 3:
                player_obj.add_event_count(position_id, "dispossessed")
            case 38:
                player_obj.add_event_count(position_id, "miscontrol")

                attr = event.get("miscontrol", None)
                
                if attr is not None and attr.get("aerial_won", None) is True:
                    player_obj.add_event_count(position_id, "aerial duel attempt")
                    player_obj.add_event_count(position_id, "aerial duel won")
            case 17:
                player_obj.add_event_count(position_id, "pressure")
            case 2:
                player_obj.add_event_count(position_id, "ball recovery attempt")

                attr = event.get("ball_recovery", None)

                if attr is None or not(attr.get("recovery_failure", None) is True):
                    player_obj.add_event_count(position_id, "ball recovery success")
            case 9:
                player_obj.add_event_count(position_id, "clearance")

                attr = event.get("clearance", None)

                if attr is not None and attr.get("aerial_won", None) is True:
                    player_obj.add_event_count(position_id, "aerial duel attempt")
                    player_obj.add_event_count(position_id, "aerial duel won")
            case 6:
                player_obj.add_event_count(position_id, "block")
            case 10:
                player_obj.add_event_count(position_id, "interception")
            case 39:
                player_obj.add_event_count(position_id, "dribbled past")
            case 4:

                attr = event.get("duel")

                if attr.get("type", {}).get("name", None) == "Tackle":
                    player_obj.add_event_count(position_id, "tackle attempt")

                    if attr.get("outcome", {}).get("name", None) in [
                        "Won", "Success", "Success In Play", "Success Out"
                    ]:
                        player_obj.add_event_count(position_id, "tackle won")

                if attr.get("type", {}).get("name", None) == "Aerial Lost":
                    player_obj.add_event_count(position_id, "aerial duel attempt")
                 
def populate_season_match_data(competition_id, season_id):

    players = dict()
    
    matches = get_matches_from_season(competition_id, season_id)
    
    for match in matches:
        match_id = match['match_id']
        update_players_from_match(match_id, players)
        populate_event_data_for_match(match_id, players)
    
    return players


def generate_csv(players, dest_str):

    df = pd.DataFrame(columns=[
        "id",
        "name",
        "matches_played",
        "position",
        "minutes_played",
        "event_total_pass_attempts",
        "event_total_pass_completions",
        "event_total_pass_assists",
        "event_total_cross_attempts",
        "event_total_cross_completions",
        "event_total_key_passes",
        "event_total_ball_receipt_attempts",
        "event_total_ball_reciept_completions",
        "event_total_carry_attempts",
        "event_total_dribble_attempts",
        "event_total_dribble_completions",
        "event_total_shot_attempts",
        "event_total_shots_on_target",
        "event_total_goals",
        "event_total_xG",
        "event_total_dispossessed",
        "event_total_miscontrols",
        "event_total_pressures",
        "event_total_ball_recovery_attempts",
        "event_total_ball_recovery_successes",
        "event_total_clearences",
        "event_total_blocks",
        "event_total_interceptions",
        "event_total_dribbled_past",
        "event_total_tackle_attempts",
        "event_total_tackles_won",
        "event_total_aerial_duel_attempts",
        "event_total_aerial_duels_won",
        "event_per_90_pass_attempts",
        "event_per_90_pass_completions",
        "event_per_90_pass_assists",
        "event_per_90_cross_attempts",
        "event_per_90_cross_completions",
        "event_per_90_key_passes",
        "event_per_90_ball_receipt_attempts",
        "event_per_90_ball_reciept_completions",
        "event_per_90_carry_attempts",
        "event_per_90_dribble_attempts",
        "event_per_90_dribble_completions",
        "event_per_90_shot_attempts",
        "event_per_90_shots_on_target",
        "event_per_90_goals",
        "event_per_90_xG",
        "event_per_90_dispossessed",
        "event_per_90_miscontrols",
        "event_per_90_pressures",
        "event_per_90_ball_recovery_attempts",
        "event_per_90_ball_recovery_successes",
        "event_per_90_clearences",
        "event_per_90_blocks",
        "event_per_90_interceptions",
        "event_per_90_dribbled_past",
        "event_per_90_tackle_attempts",
        "event_per_90_tackles_won",
        "event_per_90_aerial_duel_attempts",
        "event_per_90_aerial_duels_won"])

    for player in players.values():
        
        id = player.get_id()
        name = player.get_name()
        
        for position in player.positions.values():
            matches_played = position["matches_played"]
            #if matches_played == 0:
            #    continue
            position_name = position["position_name"]
            minutes_played = position["seconds_played"]/60
            if minutes_played <= 0:
                continue
            events_total = list(position["events"].values())
            events_per_90 = [round((x / minutes_played) * 90, 2) for x in events_total]
            minutes_played = round(minutes_played, 2)

            temp_row = [id, name, matches_played, position_name, minutes_played, *events_total, *events_per_90]
            df.loc[len(df)] = temp_row

    df.to_csv(f"{dest_str}/player_data.csv", index=False)
    
    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Extract player-position event statistics from StatsBomb data into a CSV."
    )
  
    parser.add_argument(
        "--output-dir",
        type=str,
        default="extracted",
        help="Directory where player_data.csv will be written (default: extracted)",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    players = populate_season_match_data(COMPETITION_ID, SEASON_ID)
    df = generate_csv(players, str(output_dir))
    print(f"Wrote {len(df)} rows to {output_dir / 'player_data.csv'}")







