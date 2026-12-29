import { useQuery } from "@tanstack/react-query";

import type { StationType } from "../lib/layers";
import { API_BASE_URL } from "./client";

export interface ArchiveSite {
  type: "Feature";
  id: string;
  geometry: { type: "Point"; coordinates: [number, number] };
  properties: { id: string; name: string; station_type: StationType };
}

export interface ExtremesContext {
  boundaries: GeoJSON.FeatureCollection;
  stations: ArchiveSite[];
  missing_fields: string[];
  attributions: string[];
}

export function useExtremesContext(enabled: boolean) {
  return useQuery({
    enabled,
    queryKey: ["extremes-context"],
    queryFn: async ({ signal }): Promise<ExtremesContext> => {
      const response = await fetch(`${API_BASE_URL}/api/v1/extremes/context`, { signal });
      if (!response.ok) throw new Error("Nie udało się wczytać geometrii archiwum.");
      return response.json();
    },
    staleTime: 300_000,
    retry: 1,
  });
}
