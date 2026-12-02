"""Deterministic identities and conservative joins for saved season totals."""
import re
import unicodedata
from collections import defaultdict

import pandas as pd

LEAGUE_PLAYER = ['league', 'season', 'player_key']

# Reviewed display variants for the same person. Provider IDs and birth years
# corroborate these pairs across the archived and recent partitions.
NAME_ALIASES = {
    'odisseas vlachodimos': 'odysseas vlachodimos',
    'idrissa gana gueye': 'idrissa gueye', 'andrew robertson': 'andy robertson',
    'caio henrique oliveira silva': 'caio henrique',
    'david pereira da costa': 'david costa',
    'silvere ganvoula m boussy': 'silvere ganvoula', 'leonardo roman': 'leo roman',
    'abdessamad ezzalzouli': 'abde ezzalzouli', 'leo skiri ostigard': 'leo ostigard',
    'jeanoel belocian': 'jeanuel belocian', 'jamie bynoe gittens': 'jamie gittens',
    'muhammed saracevic cham': 'muhammed cham', 'juan david cabal': 'juan cabal',
    'julio cesar enciso': 'julio enciso', 'ben gannon doak': 'ben doak',
    'warren kamanzi': 'waren kamanzi', 'keke maximilian topp': 'keke topp',
    'jader duran': 'jhon duran', 'hakon arnar haraldsson': 'hakon haraldsson',
    'manuel ugarte ribeiro': 'manuel ugarte', 'abderrahman rebbach': 'abde rebbach',
    'mohammed daramy': 'mohamed daramy', 'alejandro jimenez': 'alex jimenez',
    'luck zogbe': 'luc zogbe', 'bobby de cordova reid': 'bobby reid',
    'valentino livramento': 'tino livramento', 'joel mugisha': 'joel mvuka',
    'danilo santos': 'danilo', 'elysee logbo': 'andy logbo',
    'domingos andre ribeiro almeida': 'andre almeida', 'diego noguerol': 'diego lopez',
    'juanma herzog': 'juan herzog', 'yeremy pino': 'yeremi pino',
}

TEAM_ALIASES = {
    'paris saint germain': 'psg', 'paris s g': 'psg', 'paris sg': 'psg',
    'olympique de marseille': 'marseille', 'olympique marseille': 'marseille',
    'olympique lyonnais': 'lyon', 'stade rennais': 'rennes', 'stade brestois': 'brest',
    'bayern munchen': 'bayern munich', 'eintracht frankfurt': 'eint frankfurt',
    'borussia dortmund': 'dortmund', 'borussia monchengladbach': 'gladbach',
    'm gladbach': 'gladbach', 'mainz': 'mainz 05',
    'tottenham hotspur': 'tottenham', 'wolverhampton wanderers': 'wolves',
    'nottingham forest': 'nottingham', 'nott ham forest': 'nottingham',
    'manchester united': 'manchester utd', 'newcastle united': 'newcastle utd',
    'west ham united': 'west ham', 'brighton hove albion': 'brighton',
    'sheffield united': 'sheffield utd', 'real betis': 'betis',
    'real betis balompie': 'betis', 'espanyol de barcelona': 'espanyol',
    'inter milano': 'inter', 'u c sampdoria': 'sampdoria',
    'union deportiva almeria': 'almeria', 'levante union deportiva': 'levante',
    'hellas verona': 'verona', 'athletic club': 'athletic bilbao',
    'athletic': 'athletic bilbao', 'deportivo alaves': 'alaves',
    'rb leipzig': 'leipzig', 'rasenballsport leipzig': 'leipzig',
    'real oviedo': 'oviedo',
}


def norm(value):
    if pd.isna(value):
        return ''
    value = str(value).lower().translate(str.maketrans({'ø': 'o', 'ł': 'l', 'đ': 'd', 'ß': 'ss'}))
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode()
    return ' '.join(re.findall(r'[a-z0-9]+', value))


def canon_team(value):
    if pd.isna(value):
        return ''
    name = norm(str(value).splitlines()[0])
    name = ' '.join(word for word in name.split()
                    if word not in {'fc', 'cf', 'rc', 'sc', 'ac', 'as', 'ss',
                                    'us', 'ssc', 'afc', 'rcd', 'ud', 'cd', 'vfb', 'sv'})
    return TEAM_ALIASES.get(name, name)


def add_player_keys(frame):
    names = frame.player.map(norm).replace(NAME_ALIASES)
    born = frame.born.astype('Int64')
    for player, year in {'mika marmol': 2001, 'juan herzog': 2004, 'max moerstedt': 2006}.items():
        born.loc[names.eq(player)] = year
    keys = names + '|' + born.astype('string').fillna('?')
    vitinha = frame.player.eq('Vitinha') & frame.born.eq(2000)
    clubs = frame.loc[vitinha, 'team'].map(canon_team).map({
        'psg': 'ferreira', 'marseille': 'oliveira', 'genoa': 'oliveira',
    })
    if clubs.isna().any():
        raise ValueError('Review the new club of a player named Vitinha before assigning an identity')
    keys.loc[vitinha] = keys.loc[vitinha] + '|' + clubs
    return frame.assign(player_key=keys, identity_birth_year=born)


def provider_names(player, clubs):
    names = {norm(player)}
    canonical = NAME_ALIASES.get(norm(player), norm(player))
    names.update(alias for alias, identity in NAME_ALIASES.items() if identity == canonical)
    names.add(canonical)
    if 'almeria' in clubs and names == {'fernando'}:
        names = {'fernando martinez', 'fernando martinez rubio'}
    if names == {'jose luis garcia vaya'}:
        names.add('pepelu')
    if 'osasuna' in clubs and names == {'juan cruz armada'}:
        names.add('juan cruz')
    return names


def ikey(value):
    tokens = norm(value).split()
    return f'{tokens[0][0]} {tokens[-1]}' if len(tokens) > 1 else ' '.join(tokens)


def name_keys(name):
    tokens = name.split()
    return {f'{tokens[0][0]} {token}' for token in tokens[1:]} if tokens else set()


def season_links(base, source, *, minutes, goals, base_goals, keeper_position=False):
    """One provider ID per league player, with auditable match evidence.

    Club plus full name can establish identity when providers disagree on the
    figures. Other matches need comparable playing time and goals. A weakened
    name match also needs a club match and stops when the candidates tie.
    """
    links = []
    source = source.assign(_name=source.player.map(norm), _club=source.team.map(canon_team))
    grouped_source = dict(tuple(source.groupby(['league', 'season'])))
    for scope, players in base.groupby(['league', 'season']):
        available = grouped_source[scope]
        exact, weak = defaultdict(set), defaultdict(set)
        for i, row in available.iterrows():
            exact[row['_name']].add(i)
            for key in name_keys(row['_name']):
                weak[(row['_club'], key)].add(i)

        proposals = []
        for player_key, stints in players.groupby('player_key', sort=False):
            clubs = set(stints.team.map(canon_team))
            names = provider_names(stints.player.iloc[0], clubs)
            total_min = stints.playing_time_min.sum()
            total_goals = stints[base_goals].sum()
            keeper = stints.pos.eq('GK').all()
            direct = set().union(*(exact[name] for name in names))
            possible = set().union(*(weak[(club, key)] for club in clubs
                                     for name in names for key in name_keys(name)))
            candidates = defaultdict(list)
            for i in direct | possible:
                row = available.loc[i]
                if keeper_position and ('GK' in str(row.position).split()) != keeper:
                    # An Understat substitute with no positional tag is unknown.
                    if row.position != 'S':
                        continue
                club = row['_club'] in clubs
                min_delta = abs(row[minutes] - total_min)
                goal_delta = abs(row[goals] - total_goals)
                plausible = min_delta <= max(120, total_min * 0.15) and goal_delta <= 1
                if i in direct and club:
                    candidates[0].append(i)
                elif i in direct and plausible:
                    candidates[1].append(i)
                elif club and plausible and total_min >= 90:
                    candidates[2].append(i)
            if candidates:
                priority = min(candidates)
                best = candidates[priority]
                if len(best) == 1:
                    i = best[0]
                    proposals.append((priority, i, player_key))

        by_id = defaultdict(list)
        for proposal in proposals:
            by_id[available.at[proposal[1], 'player_id']].append(proposal)
        for choices in by_id.values():
            priority, i, player_key = min(choices)
            if sum(choice[0] == priority for choice in choices) == 1:
                method = ('name+club', 'name+totals', 'initial+club+totals')[priority]
                links.append((*scope, player_key, i, method))
    return pd.DataFrame(links, columns=[*LEAGUE_PLAYER, '_source_row', 'match_method'])


def attach_season_stats(base, source, fields, prefix, **checks):
    source = source.reset_index(drop=True)
    links = season_links(base, source, **checks)
    stats = links.join(source[fields], on='_source_row').drop(columns='_source_row')
    stats = stats.rename(columns={col: prefix + col for col in ['match_method', *fields]})
    return base.merge(stats, on=LEAGUE_PLAYER, how='left', validate='m:1')
