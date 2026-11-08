import unittest

from app.helpers.lineups import aggregate_lineup_records


class AggregateLineupRecordsTests(unittest.TestCase):
    def setUp(self):
        self.player_ids = [f'player-{number}' for number in range(1, 7)]
        self.players = {player_id: player_id.title() for player_id in self.player_ids}
        self.teams = {'team-a': 'Team A', 'team-b': 'Team B'}
        self.possession = {
            'offensive_team_id': 'team-a',
            'defensive_team_id': 'team-b',
            'offensive_player_ids': self.player_ids[:5],
            'defensive_player_ids': self.player_ids[1:6],
            'seconds': 15.0,
            'points': 3,
            'shot_attempts': 1,
            'fg2_made': 0,
            'fg2_attempted': 0,
            'fg3_made': 1,
            'fg3_attempted': 1,
            'fg_made': 1,
            'fg_attempted': 1,
            'ft_made': 0,
            'ft_attempted': 0,
            'rebounds_offense': 0,
            'rebounds_defense': 0,
            'rebound_opportunities': 0,
            'assists': 1,
            'steals': 0,
            'turnovers': 0,
            'blocks': 0,
            'offensive_fouls': 0,
            'defensive_fouls': 0,
            'shooting_fouls': 0,
            'shot_attempt_points': 3,
            'ft_potential_points': 0,
            'transition_take_fouls': 0,
        }

    def test_five_player_lineups_are_aggregated_on_both_sides(self):
        result = aggregate_lineup_records(
            [self.possession], self.players, self.teams, lineup_size=5
        )

        self.assertEqual(len(result), 2)
        offense = next(lineup for lineup in result if lineup['team_id'] == 'team-a')
        defense = next(lineup for lineup in result if lineup['team_id'] == 'team-b')
        self.assertEqual(offense['offensive_possessions'], 1)
        self.assertEqual(offense['offensive_rating'], 300.0)
        self.assertEqual(offense['offensive_efg_pct'], 1.5)
        self.assertEqual(defense['defensive_possessions'], 1)
        self.assertEqual(defense['defensive_rating'], 300.0)

    def test_rate_stats_share_a_zero_to_one_scale(self):
        turnover = {**self.possession, 'turnovers': 1}
        result = aggregate_lineup_records(
            [self.possession, turnover], self.players, self.teams, lineup_size=5
        )

        offense = next(lineup for lineup in result if lineup['team_id'] == 'team-a')
        self.assertEqual(offense['offensive_turnover_pct'], 0.5)

    def test_smaller_lineups_use_combinations_instead_of_truncation(self):
        result = aggregate_lineup_records(
            [self.possession], self.players, self.teams, lineup_size=4
        )

        # Five choose four combinations for each of the two teams.
        self.assertEqual(len(result), 10)
        self.assertTrue(all(len(lineup['player_ids']) == 4 for lineup in result))


if __name__ == '__main__':
    unittest.main()
