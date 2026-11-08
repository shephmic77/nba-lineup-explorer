from __future__ import annotations

"""Helpers for the league-wide lineup summary API."""

from functools import lru_cache
from itertools import combinations
from typing import Any, Iterable, Mapping

LineupRecord = dict[str, Any]

# Possession-level values summed for each lineup.
# ``period`` is intentionally excluded because summing period numbers has no
# basketball meaning. Seconds are retained to give the UI playing-time context.
COUNTING_FIELDS = (
    'seconds',
    'points',
    'shot_attempts',
    'fg2_made',
    'fg2_attempted',
    'fg3_made',
    'fg3_attempted',
    'fg_made',
    'fg_attempted',
    'ft_made',
    'ft_attempted',
    'rebounds_offense',
    'rebounds_defense',
    'rebound_opportunities',
    'assists',
    'steals',
    'turnovers',
    'blocks',
    'offensive_fouls',
    'defensive_fouls',
    'shooting_fouls',
    'shot_attempt_points',
    'ft_potential_points',
    'transition_take_fouls',
)

SORTABLE_FIELDS = {
    'total_possessions',
    'offensive_possessions',
    'defensive_possessions',
    'offensive_rating',
    'defensive_rating',
    'net_rating',
    'offensive_efg_pct',
    'defensive_efg_pct',
    'offensive_rebound_pct',
    'defensive_rebound_pct',
    'offensive_turnover_pct',
    'forced_turnover_pct',
}


def _normalize_lineup_size(lineup_size: Any) -> int:
    try:
        normalized_lineup_size = int(lineup_size)
    except (TypeError, ValueError):
        return 5
    return max(1, min(5, normalized_lineup_size))


def _safe_divide(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _round_metric(value: float) -> float:
    return round(value, 3)


def _empty_summary(team_id: str, player_ids: tuple[str, ...]) -> LineupRecord:
    summary: LineupRecord = {
        'team_id': team_id,
        'player_ids': list(player_ids),
        'offensive_possessions': 0,
        'defensive_possessions': 0,
    }
    for side in ('offensive', 'defensive'):
        for field in COUNTING_FIELDS:
            summary[f'{side}_{field}'] = 0
    return summary


def _add_totals(summary: LineupRecord, totals: Mapping[str, Any], side: str) -> None:
    summary[f'{side}_possessions'] += totals['possessions']
    for field in COUNTING_FIELDS:
        summary[f'{side}_{field}'] += totals[field]


def _five_player_totals(
    possessions: Iterable[Mapping[str, Any]],
) -> dict[tuple[str, tuple[str, ...], str], dict[str, Any]]:
    """Sum possessions by five-player unit first, so a full season stays fast to aggregate."""
    totals: dict[tuple[str, tuple[str, ...], str], dict[str, Any]] = {}
    for possession in possessions:
        for side in ('offensive', 'defensive'):
            key = (
                str(possession[f'{side}_team_id']),
                tuple(sorted(str(player_id) for player_id in possession[f'{side}_player_ids'])),
                side,
            )
            unit = totals.get(key)
            if unit is None:
                unit = totals[key] = dict.fromkeys(COUNTING_FIELDS, 0)
                unit['possessions'] = 0
            unit['possessions'] += 1
            for field in COUNTING_FIELDS:
                unit[field] += possession[field]
    return totals


def _add_derived_metrics(summary: LineupRecord) -> None:
    offensive_possessions = summary['offensive_possessions']
    defensive_possessions = summary['defensive_possessions']

    summary['total_possessions'] = offensive_possessions + defensive_possessions
    summary['total_seconds'] = _round_metric(
        summary['offensive_seconds'] + summary['defensive_seconds']
    )

    for side in ('offensive', 'defensive'):
        field_goals_attempted = summary[f'{side}_fg_attempted']
        two_pointers_attempted = summary[f'{side}_fg2_attempted']
        three_pointers_attempted = summary[f'{side}_fg3_attempted']

        summary[f'{side}_fg_pct'] = _round_metric(
            _safe_divide(summary[f'{side}_fg_made'], field_goals_attempted)
        )
        summary[f'{side}_fg2_pct'] = _round_metric(
            _safe_divide(summary[f'{side}_fg2_made'], two_pointers_attempted)
        )
        summary[f'{side}_fg3_pct'] = _round_metric(
            _safe_divide(summary[f'{side}_fg3_made'], three_pointers_attempted)
        )
        summary[f'{side}_efg_pct'] = _round_metric(
            _safe_divide(
                summary[f'{side}_fg_made'] + 0.5 * summary[f'{side}_fg3_made'],
                field_goals_attempted,
            )
        )

    summary['offensive_rating'] = _round_metric(
        100 * _safe_divide(summary['offensive_points'], offensive_possessions)
    )
    summary['defensive_rating'] = _round_metric(
        100 * _safe_divide(summary['defensive_points'], defensive_possessions)
    )
    summary['net_rating'] = _round_metric(
        summary['offensive_rating'] - summary['defensive_rating']
    )
    summary['offensive_rebound_pct'] = _round_metric(
        _safe_divide(
            summary['offensive_rebounds_offense'],
            summary['offensive_rebound_opportunities'],
        )
    )
    summary['defensive_rebound_pct'] = _round_metric(
        _safe_divide(
            summary['defensive_rebounds_defense'],
            summary['defensive_rebound_opportunities'],
        )
    )
    summary['offensive_turnover_pct'] = _round_metric(
        _safe_divide(summary['offensive_turnovers'], offensive_possessions)
    )
    summary['forced_turnover_pct'] = _round_metric(
        _safe_divide(summary['defensive_turnovers'], defensive_possessions)
    )


def aggregate_lineup_records(
    possessions: Iterable[Mapping[str, Any]],
    players_by_id: Mapping[str, str],
    teams_by_id: Mapping[str, str],
    lineup_size: int = 5,
) -> list[LineupRecord]:
    """Aggregate raw possession mappings into n-player lineup summaries."""
    return _lineups_from_totals(
        _five_player_totals(possessions), players_by_id, teams_by_id, lineup_size
    )


def _lineups_from_totals(
    five_player_totals: Mapping[tuple[str, tuple[str, ...], str], Mapping[str, Any]],
    players_by_id: Mapping[str, str],
    teams_by_id: Mapping[str, str],
    lineup_size: int,
) -> list[LineupRecord]:
    normalized_size = _normalize_lineup_size(lineup_size)
    summaries: dict[tuple[str, tuple[str, ...]], LineupRecord] = {}

    for (team_id, player_ids, side), totals in five_player_totals.items():
        for lineup_ids in combinations(player_ids, normalized_size):
            key = (team_id, lineup_ids)
            if key not in summaries:
                summaries[key] = _empty_summary(team_id, lineup_ids)
            _add_totals(summaries[key], totals, side)

    result = []
    for summary in summaries.values():
        _add_derived_metrics(summary)
        summary['team_name'] = teams_by_id.get(summary['team_id'], 'Unknown Team')
        summary['players'] = [
            {
                'player_id': player_id,
                'name': players_by_id.get(player_id, 'Unknown Player'),
            }
            for player_id in summary['player_ids']
        ]
        result.append(summary)
    return result


def _filter_and_sort_lineups(
    lineups: list[LineupRecord],
    *,
    team_id: str | None,
    min_possessions: int,
    sort_by: str,
    sort_order: str,
    limit: int,
) -> list[LineupRecord]:
    filtered = [
        lineup
        for lineup in lineups
        if lineup['total_possessions'] >= max(0, min_possessions)
        and (not team_id or lineup['team_id'] == team_id)
    ]
    normalized_sort_by = sort_by if sort_by in SORTABLE_FIELDS else 'net_rating'
    reverse = sort_order.lower() != 'asc'
    if reverse:
        filtered.sort(
            key=lambda lineup: (lineup[normalized_sort_by], lineup['total_possessions']),
            reverse=True,
        )
    else:
        filtered.sort(
            key=lambda lineup: (lineup[normalized_sort_by], -lineup['total_possessions'])
        )
    return filtered[: max(1, min(500, limit))]


@lru_cache(maxsize=1)
def _load_league():
    """Read the league once. Restart the server after loading new data."""
    # Importing the models here keeps the aggregation function independently
    # testable without a configured Django/PostgreSQL environment.
    from app.dbmodels.models import Player, Possession, Team

    possessions = Possession.objects.values(
        'offensive_team_id',
        'defensive_team_id',
        'offensive_player_ids',
        'defensive_player_ids',
        *COUNTING_FIELDS,
    ).iterator(chunk_size=5000)
    players_by_id = {
        str(player_id): name for player_id, name in Player.objects.values_list('id', 'name')
    }
    teams_by_id = {
        str(team_id): name for team_id, name in Team.objects.values_list('id', 'name')
    }
    return _five_player_totals(possessions), players_by_id, teams_by_id


@lru_cache(maxsize=5)
def _all_lineups(lineup_size: int) -> tuple[LineupRecord, ...]:
    return tuple(_lineups_from_totals(*_load_league(), lineup_size))


def get_lineup_league_summary_stats(
    lineup_size: int = 5,
    team_id: str | None = None,
    min_possessions: int = 0,
    sort_by: str = 'net_rating',
    sort_order: str = 'desc',
    limit: int = 100,
) -> list[LineupRecord]:
    """Return filtered lineup summaries across the entire league."""
    return _filter_and_sort_lineups(
        list(_all_lineups(_normalize_lineup_size(lineup_size))),
        team_id=team_id,
        min_possessions=min_possessions,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
    )
