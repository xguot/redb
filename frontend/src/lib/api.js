export function paramsFor(filters) {
  return new URLSearchParams(
    Object.entries(filters).filter(
      ([, value]) => value !== "" && value !== false && value != null,
    ),
  );
}
export async function getJSON(path, signal) {
  const response = await fetch(`/api${path}`, { signal });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : `Request failed (${response.status})`,
    );
  }
  return response.json();
}
export function formatNumber(value, digits = 2) {
  if (value == null) return "—";
  return Number(value).toLocaleString(undefined, {
    maximumFractionDigits: digits,
  });
}
export function k1Label(value) {
  return value == null ? "—" : `${formatNumber(value / 1e6)} MJ/m³`;
}
