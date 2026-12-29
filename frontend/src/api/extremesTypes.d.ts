export type ExtremeMetric = "precipitation_sum" | "temperature" | "max_temperature"
  | "min_temperature" | "ground_min_temperature" | "water_level" | "flow" | "water_temperature";

export interface ExtremesQuery {
  station_ids: string[];
  metric: ExtremeMetric;
  start: string;
  end: string;
  compare_start?: string | null;
  reference_start: number;
  reference_end: number;
  direction: "gte" | "lte";
  threshold: number;
  percentile: number;
  limit: number;
}

export interface ExtremeDay {
  day: string;
  value: number | null;
  missing_reason: string | null;
  raw_field: string | null;
  quality_status: string | null;
  source_index: number | null;
  source_value: number | null;
  source_missing: boolean | null;
  interpretation: "no_precipitation" | null;
}

export interface ExtremePeriod {
  start: string;
  end: string;
  days: ExtremeDay[];
  expected_days: number;
  observed_days: number;
  missing_days: number;
  mean: number | null;
  total: number | null;
  dry_days: number | null;
  wet_days: number | null;
  percentile_value: number | null;
  exceedance_days: number;
  spell_count: number;
  ranking: { rank: number; day: string; value: number }[];
  spells: { start: string; end: string; days: number; peak: number }[];
  reference: {
    seasons: { year: number; expected_days: number; observed_days: number; mean: number | null; valid: boolean }[];
    valid_years: number;
    mean: number | null;
    percentile_value: number | null;
    anomaly: number | null;
    reason: string | null;
  };
  overlaps_reference: boolean;
}

export interface ExtremeSource {
  source_station_id: string;
  station_name: string;
  import_run_id: string;
  import_source_url: string;
  retrieved_at: string;
  station_mapping_version: string | null;
  source_file_sha256: string | null;
  source_file_last_modified: string | null;
  station_mapping_status: string | null;
  station_mapping_source_url: string | null;
  station_mapping_retrieved_at: string | null;
}

export interface ExtremeStation {
  station_id: string;
  station_name: string | null;
  target: ExtremePeriod;
  comparison: ExtremePeriod | null;
  sources: ExtremeSource[];
  excluded: Record<string, number>;
}

export interface ExtremesResponse {
  generated_at: string;
  query: ExtremesQuery;
  unit: string;
  source_field: string;
  archive_kind: "synop_daily" | "hydro_daily";
  origin: "archive_import";
  temporal_resolution: "1d";
  algorithm: string;
  attribution: string;
  processed_notice: string;
  disclaimer: string;
  synthetic: boolean;
  stations: ExtremeStation[];
  empty_state: { code: string; message: string; source_keys: string[] } | null;
}
