import { useExtremesContext } from "../api/extremesContext";
import { useAppStore } from "../store/appStore";
import { useGeometryDatasetsQuery } from "../api/queries";
import { loadedGeometryAttributions } from "../lib/geometryAttribution";

export function AttributionBar() {
  const geometryQuery = useGeometryDatasetsQuery();
  const exploring = useAppStore((s) => Boolean(s.extremes));
  const context = useExtremesContext(exploring);
  const geometryAttributions = exploring && context.data
    ? context.data.attributions
    : loadedGeometryAttributions(geometryQuery.data?.datasets);

  return (
    <footer className="flex max-h-[15dvh] min-h-9 flex-wrap overflow-auto items-center justify-between gap-x-4 gap-y-1 border-t border-border bg-card px-4 py-2 text-xs text-muted-foreground">
      <span>Źródło danych: IMGW-PIB.</span>
      {geometryAttributions.map((attribution) => (
        <span key={attribution}>{attribution}</span>
      ))}
      <span>Dane IMGW-PIB zostały przetworzone przez MeteoLens.</span>
    </footer>
  );
}
