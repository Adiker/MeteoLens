import { useEffect } from "react";

import { focusExtremesToggle } from "../map/extremes";
import { LAYERS } from "../lib/layers";
import { useAppStore } from "../store/appStore";

export const FOCUS_SEARCH_EVENT = "meteolens:focus-search";

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  );
}

const LAYER_BY_HOTKEY = new Map(LAYERS.map((layer) => [layer.hotkey, layer.key]));

/** Global keyboard shortcuts. Never hijacks text inputs. */
export function useKeyboardShortcuts(): void {
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      // A native modal handles its own keyboard navigation, including Escape
      // while the focused submit button becomes disabled during a download.
      if (document.querySelector("dialog[open]")) return;
      const store = useAppStore.getState();

      if (store.extremes) {
        if (event.key === "Escape") {
          store.setExtremes(null);
          focusExtremesToggle();
        }
        // Layer and timeline controls are hidden in the archive view.
        return;
      }

      // Escape works everywhere: close help, then clear selection.
      if (event.key === "Escape") {
        if (store.shortcutHelpOpen) {
          store.setShortcutHelpOpen(false);
        } else if (store.selection) {
          store.clearSelection();
        }
        return;
      }

      if (isTypingTarget(event.target) || event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }

      if (event.key === "/") {
        event.preventDefault();
        window.dispatchEvent(new CustomEvent(FOCUS_SEARCH_EVENT));
        return;
      }

      if (event.key === "?") {
        event.preventDefault();
        store.setShortcutHelpOpen(!store.shortcutHelpOpen);
        return;
      }

      if (store.timeline.focused && store.timeline.activeLayerKey) {
        if (event.key === " " || event.code === "Space") {
          event.preventDefault();
          store.toggleTimelinePlaying();
          return;
        }
        if (event.key === "ArrowLeft") {
          event.preventDefault();
          store.stepTimelineFrame(-1);
          return;
        }
        if (event.key === "ArrowRight") {
          event.preventDefault();
          store.stepTimelineFrame(1);
          return;
        }
      }

      const layerKey = LAYER_BY_HOTKEY.get(event.key);
      if (layerKey) {
        event.preventDefault();
        store.toggleLayer(layerKey);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);
}
