import { Link, useSearchParams } from "react-router";
import { Plus, Search, ShoppingBag, Store } from "lucide-react";
import { ListingCard } from "../components/ListingCard";
import { EmptyState, ErrorBox, PageLoader, Pagination } from "../components/ui";
import { CONDITIONS } from "../lib/format";
import { useApi } from "../lib/useApi";

export default function Marketplace() {
  const [params, setParams] = useSearchParams();
  const { data: meta } = useApi("/meta");
  const query = Object.fromEntries(params.entries());
  const { data, error, loading } = useApi("/listings", { page_size: 24, ...query });

  const update = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  };

  return (
    <div className="container-page py-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Buy and sell</p>
          <h1 className="page-title">Marketplace</h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">Used and new parts sold by Partify members across Jordan.</p>
        </div>
        <div className="flex gap-2">
          <Link to="/shops" className="btn btn-secondary"><Store className="h-4 w-4" /> Browse shops</Link>
          <Link to="/marketplace/new" className="btn btn-primary"><Plus className="h-4 w-4" /> Sell an item</Link>
        </div>
      </div>

      <div className="card mt-6 grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-6">
        <form
          className="relative lg:col-span-2"
          onSubmit={(e) => {
            e.preventDefault();
            update("q", new FormData(e.currentTarget).get("q"));
          }}
        >
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500 dark:text-ink-400" />
          <input name="q" defaultValue={params.get("q") || ""} placeholder="Search listings…" className="input pl-9" aria-label="Search listings" />
        </form>
        <select className="input" value={params.get("category") || ""} onChange={(e) => update("category", e.target.value)} aria-label="Category">
          <option value="">All categories</option>
          {meta?.listing_categories.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
        </select>
        <select className="input" value={params.get("condition") || ""} onChange={(e) => update("condition", e.target.value)} aria-label="Condition">
          <option value="">Any condition</option>
          {Object.entries(CONDITIONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select className="input" value={params.get("city") || ""} onChange={(e) => update("city", e.target.value)} aria-label="City">
          <option value="">All cities</option>
          {meta?.cities.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select className="input" value={params.get("sort") || "newest"} onChange={(e) => update("sort", e.target.value)} aria-label="Sort">
          <option value="newest">Newest first</option>
          <option value="price_asc">Lowest price</option>
          <option value="price_desc">Highest price</option>
        </select>
      </div>
      <ErrorBox error={error} className="mt-4" />
      {!data && loading && <PageLoader />}
      {data?.items.length === 0 && (
        <div className="mt-6">
          <EmptyState icon={ShoppingBag} title="No listings yet" action={<Link to="/marketplace/new" className="btn btn-primary">Post the first one</Link>}>
            Upgrading your PC? Sell your old parts to someone who needs them.
          </EmptyState>
        </div>
      )}
      <div className={`mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 ${loading && data ? "opacity-50" : ""}`}>
        {data?.items.map((l) => <ListingCard key={l.id} listing={l} />)}
      </div>
      {data && <Pagination page={data.page} pages={data.pages} onChange={(n) => update("page", n)} />}
    </div>
  );
}
