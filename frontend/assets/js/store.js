/* Small shared client-side store. */
import { api } from "./api.js";

export const appState = {
  user: null,
  maps: [],
  currentMapId: null,
  summary: null,
  systemInfo: null,
  page: "dashboard",
};

const MAP_KEY = "aitms.mapId";

export async function loadMaps(force = false) {
  if (!force && appState.maps.length) return appState.maps;
  appState.maps = await api.get("/api/maps");
  const saved = Number(localStorage.getItem(MAP_KEY));
  const exists = appState.maps.some((item) => item.id === saved);
  const fallback = appState.maps.find((item) => item.is_default) || appState.maps[0];
  appState.currentMapId = exists ? saved : fallback?.id ?? null;
  if (appState.currentMapId) localStorage.setItem(MAP_KEY, String(appState.currentMapId));
  return appState.maps;
}

export function setCurrentMap(mapId) {
  appState.currentMapId = Number(mapId);
  localStorage.setItem(MAP_KEY, String(mapId));
}

export function mapName(mapId = appState.currentMapId) {
  return appState.maps.find((item) => item.id === Number(mapId))?.name || "No map selected";
}

export async function loadSummary() {
  appState.summary = await api.get("/api/dashboard/summary");
  return appState.summary;
}

export async function loadSystemInfo() {
  if (appState.systemInfo) return appState.systemInfo;
  appState.systemInfo = await api.get("/api/system/info");
  return appState.systemInfo;
}

export function currentQuery() {
  const hash = location.hash || "";
  const index = hash.indexOf("?");
  return new URLSearchParams(index >= 0 ? hash.slice(index + 1) : "");
}

export function userCan(role) {
  const current = appState.user?.role;
  if (!current) return false;
  if (role === "admin") return current === "admin";
  if (role === "operator") return current === "admin" || current === "operator";
  return true;
}
