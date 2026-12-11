import type { VehicleCondition } from "@/api/drivewise";

/** `s` names the guided decision a page shows; any string is accepted and the API decides whether it exists. */
export type DecisionSearch = { s?: string };

/**
 * `spec` names the version to show; `s` the guided decision that scored it; `condition` the
 * Advisor group (new or used) the link came from, when the decision ranks both.
 */
export type VehicleSearch = DecisionSearch & { spec?: string; condition?: VehicleCondition };

export function searchString(value: unknown): string | undefined {
  return typeof value === "string" ? value : undefined;
}

export function validateDecisionSearch(search: Record<string, unknown>): DecisionSearch {
  return { s: searchString(search["s"]) };
}

export function validateVehicleSearch(search: Record<string, unknown>): VehicleSearch {
  const condition = search["condition"];
  return {
    spec: searchString(search["spec"]),
    s: searchString(search["s"]),
    condition: condition === "new" || condition === "used" ? condition : undefined,
  };
}

export function reportLink(decisionId: string | undefined) {
  return { to: "/app/report", search: { s: decisionId } } as const;
}

export function vehicleLink(id: string, search: VehicleSearch = {}) {
  return { to: "/app/vehicle/$id", params: { id }, search } as const;
}

const VEHICLE_PATH = /^\/app\/vehicle\/([^/]*)/;

/** The vehicle id in a `/app/vehicle/$id` pathname, the inverse of `vehicleLink`. */
export function vehicleIdFromPath(pathname: string): string | undefined {
  return VEHICLE_PATH.exec(pathname)?.[1];
}
