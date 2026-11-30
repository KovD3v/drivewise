import { useEffect, useState } from "react";
import type { VehicleType } from "@/api/drivewise";
import { EMPTY_DECISION_REPORT, loadDecisionReport, loadGuidedDecisionReport, type DecisionReport } from "@/lib/decision-engine";
import type { DecisionProfile } from "@/lib/decision-profile";
import { loadState } from "@/lib/decision-state";

export type DecisionReportLoad =
  | { status: "loading"; profile: DecisionProfile | null }
  | { status: "ready"; profile: DecisionProfile | null; report: DecisionReport }
  | { status: "failed"; profile: DecisionProfile | null; error: string };

/**
 * The decision a page shows: the one `decisionId` names, read from the Guided Decision API alone so a
 * shared link works in any browser; without it, the last decision saved in this browser.
 * `localVehicleType` keeps only a saved decision for that vehicle type.
 */
export function useDecisionReport(decisionId: string | undefined, localVehicleType?: VehicleType): DecisionReportLoad {
  const [load, setLoad] = useState<DecisionReportLoad>({ status: "loading", profile: null });

  useEffect(() => {
    let alive = true;
    const fail = (profile: DecisionProfile | null) => (e: unknown) => {
      if (alive) setLoad({ status: "failed", profile, error: e instanceof Error ? e.message : "Report non disponibile." });
    };

    if (decisionId) {
      setLoad({ status: "loading", profile: null });
      void loadGuidedDecisionReport(decisionId).then((report) => {
        if (alive) setLoad({ status: "ready", profile: report.profile, report });
      }).catch(fail(null));
    } else {
      const state = loadState();
      if (!state || (localVehicleType && state.profile.vehicleType !== localVehicleType)) {
        setLoad({ status: "ready", profile: null, report: EMPTY_DECISION_REPORT });
      } else {
        const { profile } = state;
        setLoad({ status: "loading", profile });
        // Ranking and confidence come from the Guided Decision API, never from local storage.
        void loadDecisionReport(profile).then((report) => {
          if (alive) setLoad({ status: "ready", profile, report });
        }).catch(fail(profile));
      }
    }

    return () => {
      alive = false;
    };
  }, [decisionId, localVehicleType]);

  return load;
}
