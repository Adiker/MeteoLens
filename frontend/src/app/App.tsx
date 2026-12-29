import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense } from "react";

import { AttributionBar } from "../components/AttributionBar";
import { ControlPanel } from "../components/ControlPanel";
import { DetailsPanel } from "../components/DetailsPanel";
import { HeaderBar } from "../components/HeaderBar";
import { ShortcutHelp } from "../components/ShortcutHelp";
import { TimelineBar } from "../components/TimelineBar";
import { useKeyboardShortcuts } from "../hooks/useKeyboardShortcuts";
import { usePermalink } from "../hooks/usePermalink";
import { useTheme } from "../hooks/useTheme";
import { MapShell } from "../map/MapShell";
import { useAppStore } from "../store/appStore";

const ExtremesExplorer = lazy(() => import("../components/extremes/ExtremesExplorer"));

const PowerUserPanel = lazy(async () => ({
  default: (await import("../components/PowerUserPanel")).PowerUserPanel,
}));

const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false } },
});

function AppShell() {
  const exploring = useAppStore((s) => Boolean(s.extremes));
  const showTools = useAppStore((s) => s.mode === "expert" && s.powerPanelOpen);
  useTheme();
  usePermalink();
  useKeyboardShortcuts();

  return (
    <main className="grid h-dvh grid-cols-1 grid-rows-[auto_minmax(0,1fr)_auto_auto] bg-background text-foreground">
      <HeaderBar />
      <section className={exploring
        ? "relative grid min-h-0 grid-rows-[30%_minmax(0,1fr)] overflow-hidden md:grid-cols-[minmax(0,1fr)_clamp(460px,48%,760px)] md:grid-rows-1"
        : "relative min-h-0 overflow-hidden"}>
        <MapShell />
        {exploring ? (
          <Suspense fallback={<span role="status">Ładowanie eksploratora…</span>}>
            <ExtremesExplorer />
          </Suspense>
        ) : (
          <>
            <ControlPanel />
            <DetailsPanel />
            <ShortcutHelp />
          </>
        )}
        {!exploring && showTools && (
          <Suspense fallback={<span role="status">Ładowanie narzędzi...</span>}>
            <PowerUserPanel />
          </Suspense>
        )}
      </section>
      {!exploring && <TimelineBar />}
      <AttributionBar />
    </main>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppShell />
    </QueryClientProvider>
  );
}
