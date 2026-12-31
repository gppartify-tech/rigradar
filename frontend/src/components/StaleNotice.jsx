import { AlertTriangle } from "lucide-react";
import { timeAgo } from "../lib/format";

// Stores are checked every 6 hours, so a day without a successful check means something is wrong.
const STALE_AFTER_MS = 24 * 60 * 60 * 1000;

export function isStale(store) {
  return Boolean(store.last_scraped_at) && Date.now() - new Date(store.last_scraped_at).getTime() > STALE_AFTER_MS;
}

export default function StaleNotice({ stores }) {
  const stale = (stores || []).filter(isStale);
  if (!stale.length) return null;
  const which = stale.length === stores.length ? "Prices" : `Prices from ${new Intl.ListFormat("en-GB").format(stale.map((s) => s.name))}`;
  const oldest = stale.map((s) => s.last_scraped_at).sort()[0];
  return (
    <div role="status" className="border-b border-amber-200 bg-amber-50 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-950 dark:text-amber-100">
      <div className="container-page flex items-start gap-2 py-2.5">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <p>
          {which} may be out of date, last checked {timeAgo(oldest)}. Confirm with the store before buying.
        </p>
      </div>
    </div>
  );
}
