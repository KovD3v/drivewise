import { useCallback, useEffect, useState } from "react";
import { FEATURES, type FeatureKey } from "@/lib/mydrivewise";
import { safeLocal } from "@/lib/safe-storage";

const KEY = "drivewise_me_layout_v1";

export type DashboardLayout = { order: FeatureKey[]; hidden: FeatureKey[] };

const ALL = FEATURES.map((f) => f.slug);

export const defaultLayout = (): DashboardLayout => ({ order: [...ALL], hidden: [] });

function normalize(raw: Partial<DashboardLayout> | null): DashboardLayout {
  if (!raw) return defaultLayout();
  const order = (raw.order ?? []).filter((s) => ALL.includes(s));
  const hidden = (raw.hidden ?? []).filter((s) => ALL.includes(s));
  for (const s of ALL) if (!order.includes(s)) order.push(s);
  return { order, hidden };
}

export function useDashboardLayout() {
  const [layout, setLayout] = useState<DashboardLayout>(defaultLayout);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const stored = safeLocal.getJson(KEY, (value) => normalize(value as Partial<DashboardLayout> | null));
    if (stored) setLayout(stored);
    setHydrated(true);
  }, []);

  const persist = useCallback((next: DashboardLayout) => {
    setLayout(next);
    safeLocal.set(KEY, JSON.stringify(next));
  }, []);

  return { layout, setLayout: persist, hydrated };
}
