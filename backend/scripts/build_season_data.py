"""Build a real NBA season for the app from the public shufinskiy/nba_data archive.

Downloads play-by-play and shot data, works out who was on the court for every
possession, and writes the files that scripts/ingest_raw_data.py loads.

Usage: python scripts/build_season_data.py --season 2025
(--season is the year the season starts, so 2025 means 2025-26.)
"""

import argparse
import gzip
import json
import re
import tarfile
import urllib.request
import uuid
from pathlib import Path

import pandas as pd

ARCHIVE_URL = 'https://github.com/shufinskiy/nba_data/raw/main/datasets/{name}.tar.xz'
RAW_DATA_DIR = Path(__file__).resolve().parent.parent / 'raw_data'
NAMESPACE = uuid.UUID('6f1f6d6e-1c58-4a57-9d0e-3b7f8b6a2c11')
COLUMNS = [
    'gameId', 'actionNumber', 'orderNumber', 'period', 'clock', 'actionType', 'subType',
    'descriptor', 'personId', 'teamId', 'possession', 'shotResult', 'description',
    'scoreHome', 'scoreAway', 'assistPersonId', 'stealPersonId', 'blockPersonId',
    'foulDrawnPersonId', 'playerNameI',
]
CLOCK = re.compile(r'PT(\d+)M([\d.]+)S')


def stable_id(kind, value):
    return str(uuid.uuid5(NAMESPACE, f'{kind}:{value}'))


def clock_seconds(clock):
    match = CLOCK.match(str(clock))
    return int(match.group(1)) * 60 + float(match.group(2)) if match else 0.0


def load_csv(name, source_dir):
    source_dir.mkdir(parents=True, exist_ok=True)
    csv_path = source_dir / f'{name}.csv'
    if not csv_path.exists():
        archive = source_dir / f'{name}.tar.xz'
        if not archive.exists():
            print(f'Downloading {name}...')
            urllib.request.urlretrieve(ARCHIVE_URL.format(name=name), archive)
        with tarfile.open(archive) as tar:
            tar.extractall(source_dir, filter='data')
    return csv_path


def blank_stats():
    return dict.fromkeys(
        (
            'fg2_made', 'fg2_attempted', 'fg3_made', 'fg3_attempted', 'fg_made', 'fg_attempted',
            'ft_made', 'ft_attempted', 'rebounds_offense', 'rebounds_defense',
            'rebound_opportunities', 'assists', 'steals', 'turnovers', 'blocks',
            'offensive_fouls', 'defensive_fouls', 'shooting_fouls', 'points', 'shot_attempts',
            'shot_attempt_points', 'ft_potential_points', 'transition_take_fouls',
        ),
        0,
    )


def add_action(stats, row):
    """Add one play-by-play action to the totals for the possession it belongs to."""
    action = row.actionType
    if action in ('2pt', '3pt'):
        value = 2 if action == '2pt' else 3
        made = row.shotResult == 'Made'
        stats[f'fg{value}_attempted'] += 1
        stats['fg_attempted'] += 1
        stats['shot_attempts'] += 1
        stats['shot_attempt_points'] += value
        stats['blocks'] += int(pd.notna(row.blockPersonId) and row.blockPersonId != 0)
        if made:
            stats[f'fg{value}_made'] += 1
            stats['fg_made'] += 1
            stats['points'] += value
            stats['assists'] += int(pd.notna(row.assistPersonId) and row.assistPersonId != 0)
    elif action == 'freethrow':
        made = not str(row.description).startswith('MISS')
        stats['ft_attempted'] += 1
        stats['ft_potential_points'] += 1
        stats['ft_made'] += int(made)
        stats['points'] += int(made)
    elif action == 'turnover':
        stats['turnovers'] += 1
        stats['steals'] += int(pd.notna(row.stealPersonId) and row.stealPersonId != 0)
    elif action == 'foul':
        sub_type = str(row.subType).lower()
        descriptor = str(row.descriptor).lower()
        if sub_type == 'offensive':
            stats['offensive_fouls'] += 1
        elif sub_type != 'technical':
            stats['defensive_fouls'] += 1
            stats['shooting_fouls'] += int(descriptor == 'shooting')
            stats['transition_take_fouls'] += int(sub_type == 'transition take')


def period_starters(rows, teams, previous_lineups):
    """Infer each team's five starters for a period, since the feed only logs substitutions."""
    seen = {team: [] for team in teams}
    entered = {team: set() for team in teams}
    other = {teams[0]: teams[1], teams[1]: teams[0]}

    def note(team, person):
        if pd.notna(person) and person and team in seen:
            person = int(person)
            if person not in entered[team] and person not in seen[team]:
                seen[team].append(person)

    for row in rows:
        team = row.teamId
        if row.actionType == 'substitution':
            if row.subType == 'out':
                note(team, row.personId)
            elif team in entered:
                entered[team].add(int(row.personId))
            continue
        if row.actionType in ('period', 'game', 'timeout', 'ejection') or team not in seen:
            continue
        if row.actionType == 'foul' and str(row.subType).lower() == 'technical':
            continue
        note(team, row.personId)
        note(team, row.assistPersonId)
        if team in other:
            for person in (row.stealPersonId, row.blockPersonId, row.foulDrawnPersonId):
                note(other[team], person)

    # A player with no logged action all period carries over from the last period.
    for team in teams:
        for person in previous_lineups.get(team, []):
            if len(seen[team]) >= 5:
                break
            if person not in seen[team] and person not in entered[team]:
                seen[team].append(person)
    return seen


def build_game(game, audit):
    """Return possessions for one game, plus (kept, dropped) counts."""
    teams = [int(team) for team in game.teamId.dropna().unique() if team]
    if len(teams) != 2:
        return [], 0, 1
    possessions = []
    dropped = 0
    lineups = {}
    last_possession_stats = None

    for period, period_rows in game.groupby('period', sort=True):
        rows = list(period_rows.itertuples(index=False))
        lineups = {
            team: list(players)
            for team, players in period_starters(rows, teams, lineups).items()
        }
        current = None
        for row in rows:
            team = row.teamId
            if row.actionType == 'substitution':
                if team in lineups:
                    person = int(row.personId)
                    if row.subType == 'out' and person in lineups[team]:
                        lineups[team].remove(person)
                    elif row.subType == 'in' and person not in lineups[team]:
                        lineups[team].append(person)
                continue
            if row.actionType in ('period', 'game') or row.possession not in teams:
                continue

            if row.actionType == 'rebound' and row.subType == 'defensive':
                # The feed flips possession on the rebound, but it ends the miss before it.
                if row.personId and last_possession_stats is not None:
                    last_possession_stats['rebounds_defense'] += 1
                    last_possession_stats['rebound_opportunities'] += 1
                if current is not None and current['team'] == row.possession:
                    current['seconds_end'] = clock_seconds(row.clock)
                    continue

            if current is None or current['team'] != row.possession:
                offense = int(row.possession)
                defense = teams[0] if offense == teams[1] else teams[1]
                current = {
                    'team': row.possession,
                    'seconds_start': current['seconds_end'] if current else clock_seconds(row.clock),
                    'offense': offense,
                    'defense': defense,
                    'offense_players': sorted(lineups[offense]),
                    'defense_players': sorted(lineups[defense]),
                    'period': int(period),
                    'stats': blank_stats(),
                    'number': len(possessions) + dropped,
                    'seconds_end': clock_seconds(row.clock),
                }
                if len(current['offense_players']) == 5 and len(current['defense_players']) == 5:
                    possessions.append(current)
                else:
                    dropped += 1

            current['seconds_end'] = clock_seconds(row.clock)
            if row.actionType in ('2pt', '3pt', 'freethrow') and row.personId:
                audit['shots'] += 1
                audit['on_court'] += int(int(row.personId) in lineups.get(team, []))
            if row.actionType == 'rebound':
                if row.subType == 'offensive' and row.personId:
                    current['stats']['rebounds_offense'] += 1
                    current['stats']['rebound_opportunities'] += 1
            else:
                add_action(current['stats'], row)
            last_possession_stats = current['stats']
    return possessions, len(possessions), dropped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--season', type=int, default=2025, help='Start year, e.g. 2025 for 2025-26')
    parser.add_argument('--source-dir', type=Path, default=RAW_DATA_DIR / 'source')
    args = parser.parse_args()

    actions = pd.read_csv(
        load_csv(f'cdnnba_{args.season}', args.source_dir), usecols=COLUMNS, low_memory=False
    )
    shots = pd.read_csv(
        load_csv(f'shotdetail_{args.season}', args.source_dir),
        usecols=['GAME_ID', 'PLAYER_ID', 'PLAYER_NAME', 'TEAM_ID', 'TEAM_NAME', 'GAME_DATE'],
    )
    actions = actions.sort_values(['gameId', 'orderNumber'])
    actions['teamId'] = actions['teamId'].fillna(0).astype(int)
    actions['possession'] = actions['possession'].fillna(0).astype(int)

    game_dates = shots.drop_duplicates('GAME_ID').set_index('GAME_ID')['GAME_DATE']
    team_names = shots.drop_duplicates('TEAM_ID').set_index('TEAM_ID')['TEAM_NAME'].to_dict()
    full_names = shots.drop_duplicates('PLAYER_ID').set_index('PLAYER_ID')['PLAYER_NAME'].to_dict()

    possession_rows, kept_total, dropped_total = [], 0, 0
    audit = {'shots': 0, 'on_court': 0}
    last_team = {}
    short_names = {}
    for game_id, game in actions.groupby('gameId', sort=False):
        if game_id not in game_dates.index:
            continue
        possessions, kept, dropped = build_game(game, audit)
        kept_total += kept
        dropped_total += dropped
        named = game[(game.personId > 0) & game.playerNameI.notna()]
        short_names.update(zip(named.personId.astype(int), named.playerNameI))
        for possession in possessions:
            for team_key, players_key in (('offense', 'offense_players'), ('defense', 'defense_players')):
                for person in possession[players_key]:
                    last_team[person] = possession[team_key]
            possession_rows.append({
                'possession_id': stable_id('possession', f'{game_id}:{possession["number"]}'),
                'game_id': stable_id('game', game_id),
                'offensive_team_id': stable_id('team', possession['offense']),
                'defensive_team_id': stable_id('team', possession['defense']),
                'offensive_player_ids': [stable_id('player', p) for p in possession['offense_players']],
                'defensive_player_ids': [stable_id('player', p) for p in possession['defense_players']],
                'period': possession['period'],
                'seconds': round(max(0.0, possession['seconds_start'] - possession['seconds_end']), 1),
                **possession['stats'],
            })

    teams = [{'team_id': stable_id('team', team), 'name': name} for team, name in team_names.items()]
    players = [
        {
            'player_id': stable_id('player', person),
            'name': full_names.get(person) or short_names.get(person, f'Player {person}'),
            'team_id': stable_id('team', team),
        }
        for person, team in last_team.items()
    ]
    games = [
        {
            'game_id': stable_id('game', game_id),
            'date': f'{str(date)[:4]}-{str(date)[4:6]}-{str(date)[6:8]}',
        }
        for game_id, date in game_dates.items()
    ]
    RAW_DATA_DIR.mkdir(exist_ok=True)
    for filename, rows in (
        ('teams.json', teams), ('players.json', players),
        ('games.json', games),
    ):
        (RAW_DATA_DIR / filename).write_text(json.dumps(rows), encoding='utf-8')
    with gzip.open(RAW_DATA_DIR / 'possessions.jsonl.gz', 'wt', encoding='utf-8') as output:
        for row in possession_rows:
            output.write(json.dumps(row, separators=(',', ':')) + '\n')

    share = kept_total / max(1, kept_total + dropped_total)
    print(
        f'Wrote {len(games)} games, {len(players)} players, {len(possession_rows):,} possessions. '
        f'Kept {share:.2%} of possessions (the rest had no clean five-player lineup). '
        f'Check: the shooter was in the inferred lineup on '
        f"{audit['on_court'] / max(1, audit['shots']):.2%} of shots and free throws."
    )


if __name__ == '__main__':
    main()
