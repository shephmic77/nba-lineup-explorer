import { DecimalPipe } from '@angular/common';
import { ChangeDetectorRef, Component, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';

import { LineupSummary, LineupsService } from '../_services/lineups.service';

interface LineupSizeOption {
  value: number;
  label: string;
}

interface SortOption {
  value: string;
  label: string;
  order: 'asc' | 'desc';
}

@Component({
  selector: 'lineups-summary-component',
  imports: [DecimalPipe, FormsModule],
  templateUrl: './lineups-summary.component.html',
  styleUrl: './lineups-summary.component.scss',
})
export class LineupsSummaryComponent implements OnInit {
  private readonly lineupsService = inject(LineupsService);
  private readonly cdr = inject(ChangeDetectorRef);

  readonly lineupSizes: LineupSizeOption[] = [
    { value: 5, label: '5-player units' },
    { value: 4, label: '4-player groups' },
    { value: 3, label: '3-player groups' },
    { value: 2, label: '2-player pairs' },
    { value: 1, label: 'Individual players' },
  ];

  readonly sortOptions: SortOption[] = [
    { value: 'net_rating', label: 'Net rating', order: 'desc' },
    { value: 'offensive_rating', label: 'Offensive rating', order: 'desc' },
    { value: 'defensive_rating', label: 'Defensive rating', order: 'asc' },
    { value: 'defensive_rebound_pct', label: 'Defensive rebounding', order: 'desc' },
    { value: 'offensive_rebound_pct', label: 'Offensive rebounding', order: 'desc' },
    { value: 'total_possessions', label: 'Possessions played', order: 'desc' },
  ];

  lineups: LineupSummary[] = [];
  lineupSize = 5;
  minPossessions = 100;
  sortBy = 'net_rating';
  teamId = '';
  searchText = '';
  loading = true;
  errorMessage = '';

  ngOnInit(): void {
    this.fetchLineups();
  }

  get teams(): { id: string; name: string }[] {
    const uniqueTeams = new Map<string, string>();
    this.lineups.forEach((lineup) => uniqueTeams.set(lineup.team_id, lineup.team_name));
    return [...uniqueTeams.entries()]
      .map(([id, name]) => ({ id, name }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  get visibleLineups(): LineupSummary[] {
    const search = this.searchText.trim().toLowerCase();
    return this.lineups.filter((lineup) => {
      const matchesTeam = !this.teamId || lineup.team_id === this.teamId;
      const matchesSearch =
        !search ||
        lineup.team_name.toLowerCase().includes(search) ||
        lineup.players.some((player) => player.name.toLowerCase().includes(search));
      return matchesTeam && matchesSearch;
    });
  }

  get bestOverall(): LineupSummary | undefined {
    return this.maxBy(this.lineups, 'net_rating');
  }

  get bestOffense(): LineupSummary | undefined {
    return this.maxBy(this.lineups, 'offensive_rating');
  }

  get bestDefense(): LineupSummary | undefined {
    const eligible = this.lineups.filter((lineup) => lineup.defensive_possessions > 0);
    return eligible.reduce<LineupSummary | undefined>(
      (best, lineup) =>
        !best || lineup.defensive_rating < best.defensive_rating ? lineup : best,
      undefined,
    );
  }

  fetchLineups(): void {
    this.loading = true;
    this.errorMessage = '';
    const selectedSort =
      this.sortOptions.find((option) => option.value === this.sortBy) ?? this.sortOptions[0];

    this.lineupsService
      .getLineupsLeagueSummary(this.lineupSize, {
        minPossessions: this.minPossessions,
        sortBy: selectedSort.value,
        sortOrder: selectedSort.order,
        limit: 500,
      })
      .subscribe({
        next: ({ apiResponse }) => {
          this.lineups = apiResponse;
          if (this.teamId && !this.teams.some((team) => team.id === this.teamId)) {
            this.teamId = '';
          }
          this.loading = false;
          this.cdr.detectChanges();
        },
        error: (error) => {
          this.errorMessage =
            error?.errorMessages?.[0] ?? 'The lineup data could not be loaded. Please try again.';
          this.loading = false;
          this.cdr.detectChanges();
        },
      });
  }

  playerNames(lineup: LineupSummary | undefined): string {
    return lineup?.players.map((player) => player.name).join(' · ') ?? '—';
  }

  signed(value: number | undefined): string {
    if (value === undefined) return '—';
    return `${value > 0 ? '+' : ''}${value.toFixed(1)}`;
  }

  trackLineup(_index: number, lineup: LineupSummary): string {
    return `${lineup.team_id}-${lineup.player_ids.join('-')}`;
  }

  private maxBy(
    lineups: LineupSummary[],
    field: 'net_rating' | 'offensive_rating',
  ): LineupSummary | undefined {
    return lineups.reduce<LineupSummary | undefined>(
      (best, lineup) => (!best || lineup[field] > best[field] ? lineup : best),
      undefined,
    );
  }
}
