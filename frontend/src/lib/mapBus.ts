/**
 * Lightweight window-event bus for imperative map commands, so components can
 * ask the map to move without prop-drilling a MapLibre instance through the tree.
 */
export const FLY_TO_EVENT = "meteolens:flyto";
export const CAPTURE_PNG_EVENT = "meteolens:capture-png";

export interface FlyToDetail {
  lng: number;
  lat: number;
  zoom?: number;
}

export function flyTo(detail: FlyToDetail): void {
  window.dispatchEvent(new CustomEvent<FlyToDetail>(FLY_TO_EVENT, { detail }));
}

export function captureMapPng(): void {
  window.dispatchEvent(new CustomEvent(CAPTURE_PNG_EVENT));
}

export const REPORT_VIEW_EVENT = "meteolens:report-view";
export interface ReportView {
  bbox: string;
  product_id?: string;
  frame_time?: string;
}

/** Read the current bounds on demand, including after a viewport resize.
 * Never send the PNG, tile addresses or product download URL. */
export function readReportView(): ReportView | undefined {
  const detail: { view?: ReportView } = {};
  window.dispatchEvent(new CustomEvent(REPORT_VIEW_EVENT, { detail }));
  return detail.view;
}
