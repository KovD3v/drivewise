import { useEffect, useState } from "react";
import { loadGuidedDecisionReport, type DecisionReport } from "@/lib/decision-engine";
import { loadState } from "@/lib/decision-state";

export type DecisionReportLoad =
  | { status: "none" }
  | { status: "loading" }
  | { status: "ready"; decisionId: string; report: DecisionReport }
  | { status: "failed"; error: string };

/**
 * The decision a page shows: the one `decisionId` names, else the last one saved in this browser.
 * Either way it is read from the Guided Decision API, so a shared link works in any browser.
 * With `enabled` false the page shows no decision.
 */
export function useDecisionReport(decisionId: string | undefined, enabled = true): DecisionReportLoad {
  const [load, setLoad] = useState<DecisionReportLoad>({ status: "loading" });

  useEffect(() => {
    let alive = true;
    const id = enabled ? decisionId ?? loadState()?.decisionId : undefined;
    if (!id) {
      setLoad({ status: "none" });
    } else {
      setLoad({ status: "loading" });
      void loadGuidedDecisionReport(id).then((report) => {
        if (alive) setLoad({ status: "ready", decisionId: id, report });
      }).catch((e: unknown) => {
        if (alive) setLoad({ status: "failed", error: e instanceof Error ? e.message : "Report non disponibile." });
      });
    }

    return () => {
      alive = false;
    };
  }, [decisionId, enabled]);

  return load;
}
