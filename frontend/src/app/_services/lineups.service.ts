import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';
import { map } from 'rxjs/operators';

import { BaseService } from './base.service';

export interface LineupPlayer {
  player_id: string;
  name: string;
}

export interface LineupSummary {
  team_id: string;
  team_name: string;
  player_ids: string[];
  players: LineupPlayer[];
  offensive_possessions: number;
  defensive_possessions: number;
  total_possessions: number;
  offensive_rating: number;
  defensive_rating: number;
  net_rating: number;
  offensive_efg_pct: number;
  defensive_efg_pct: number;
  offensive_rebound_pct: number;
  defensive_rebound_pct: number;
  offensive_turnover_pct: number;
  forced_turnover_pct: number;
}

export interface LineupQueryOptions {
  minPossessions?: number;
  sortBy?: string;
  sortOrder?: 'asc' | 'desc';
  limit?: number;
  teamId?: string;
}

@Injectable({ providedIn: 'root' })
export class LineupsService extends BaseService {
  constructor(protected override http: HttpClient) {
    super(http);
  }

  private buildQueryParams(queryParams: Record<string, string | number>): HttpParams {
    return Object.entries(queryParams).reduce(
      (params, [key, value]) => params.set(key, String(value)),
      new HttpParams(),
    );
  }

  private buildDisplayedEndpointWithParams(
    endpoint: string,
    queryParams: Record<string, string | number>,
  ): string {
    const queryString = new URLSearchParams(
      Object.entries(queryParams).map(([key, value]) => [key, String(value)]),
    ).toString();
    return queryString ? `${endpoint}?${queryString}` : endpoint;
  }

  getLineupsLeagueSummary(
    lineupSize: number = 5,
    options: LineupQueryOptions = {},
  ): Observable<{
    endpoint: string;
    apiResponse: LineupSummary[];
  }> {
    const endpoint = `${this.baseUrl}/lineups`;
    const queryParams: Record<string, string | number> = {
      lineup_size: lineupSize,
      min_possessions: options.minPossessions ?? 0,
      sort_by: options.sortBy ?? 'net_rating',
      sort_order: options.sortOrder ?? 'desc',
      limit: options.limit ?? 250,
    };
    if (options.teamId) {
      queryParams['team_id'] = options.teamId;
    }
    const params = this.buildQueryParams(queryParams);
    const displayedEndpointWithParams = this.buildDisplayedEndpointWithParams(endpoint, queryParams);

    return this.get(endpoint, params).pipe(
      map((data) => ({
        endpoint: displayedEndpointWithParams,
        apiResponse: data as LineupSummary[],
      })),
    );
  }
}
