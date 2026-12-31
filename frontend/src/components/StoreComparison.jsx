import { formatPrice, storeDot } from "../lib/format";

export function inStockOffers(offers = []) {
  return offers.filter((o) => o.is_active && o.in_stock && o.price).sort((a, b) => a.price - b.price);
}

// One line per store, drawn like a trace on a board. Lengths start at zero, so they compare
// honestly; the cheapest store ends on a blue contact and the others say how much more they ask.
export default function StoreComparison({ offers, className = "" }) {
  const rows = inStockOffers(offers);
  if (rows.length < 2) return null;
  const max = Number(rows[rows.length - 1].price);
  const min = Number(rows[0].price);
  return (
    <ul className={`space-y-3 ${className}`} aria-label="Price at each store">
      {rows.map((offer, i) => {
        const extra = Number(offer.price) - min;
        const best = extra === 0;
        return (
          <li key={offer.id}>
            <a href={offer.url} target="_blank" rel="noreferrer noopener" className="group block">
              <span className="flex items-baseline justify-between gap-3">
                <span className="flex min-w-0 items-center gap-2 text-sm">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: storeDot(offer.store) }} />
                  <span className="truncate group-hover:underline">{offer.store.name}</span>
                </span>
                <span className="tabular shrink-0 font-display text-lg font-bold">
                  {!best && <span className="mr-2 text-sm font-semibold text-ink-500 dark:text-ink-400">+{formatPrice(extra)}</span>}
                  {formatPrice(offer.price)}
                </span>
              </span>
              <span className="mt-1 block" aria-hidden="true">
                <span className="trace flex items-center" style={{ width: `${(Number(offer.price) / max) * 100}%`, animationDelay: `${i * 90}ms` }}>
                  <span className={`h-0.5 flex-1 ${best ? "bg-brand-600 dark:bg-brand-400" : "bg-ink-300 dark:bg-ink-700"}`} />
                  <span className={`h-3 w-3 shrink-0 rounded-sm ${best ? "bg-brand-600 ring-2 ring-brand-400 dark:bg-brand-400 dark:ring-brand-300" : "bg-ink-300 dark:bg-ink-700"}`} />
                </span>
              </span>
            </a>
          </li>
        );
      })}
    </ul>
  );
}
