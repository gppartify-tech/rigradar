import { Link, useSearchParams } from "react-router";
import { Search, Store } from "lucide-react";
import { ShopCard } from "../components/ShopCard";
import { EmptyState, ErrorBox, PageLoader, Pagination } from "../components/ui";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";

export default function Shops() {
  const [params, setParams] = useSearchParams();
  const { user } = useAuth();
  const { data: meta } = useApi("/meta");
  const { data, error, loading } = useApi("/shops", Object.fromEntries(params.entries()));
  const searching = params.get("q") || params.get("city");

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
          <p className="eyebrow">Community</p>
          <h1 className="page-title">Shops</h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">Members who sell on Partify. Open a shop to see everything it has for sale.</p>
        </div>
        {user?.shop ? (
          <Link to={`/shops/${user.shop.slug}`} className="btn btn-primary"><Store className="h-4 w-4" /> My shop</Link>
        ) : (
          <Link to="/shops/new" className="btn btn-primary"><Store className="h-4 w-4" /> Open your shop</Link>
        )}
      </div>

      <div className="card mt-6 grid gap-3 p-4 sm:grid-cols-[1fr_200px]">
        <form
          className="relative"
          onSubmit={(e) => {
            e.preventDefault();
            update("q", new FormData(e.currentTarget).get("q").trim());
          }}
        >
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500 dark:text-ink-400" />
          <input name="q" defaultValue={params.get("q") || ""} placeholder="Search shops…" className="input pl-9" aria-label="Search shops" />
        </form>
        <select className="input" value={params.get("city") || ""} onChange={(e) => update("city", e.target.value)} aria-label="City">
          <option value="">All cities</option>
          {meta?.cities.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>

      <ErrorBox error={error} className="mt-4" />
      {!data && loading && <PageLoader />}
      {data?.items.length === 0 && (
        <div className="mt-6">
          <EmptyState icon={Store} title={searching ? "No shops found" : "No shops yet"} action={!user?.shop && <Link to="/shops/new" className="btn btn-primary">Open your shop</Link>}>
            {searching ? "Try another name or city." : "Be the first: it's free and takes a minute."}
          </EmptyState>
        </div>
      )}
      <div className={`mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 ${loading && data ? "opacity-50" : ""}`}>
        {data?.items.map((s) => <ShopCard key={s.id} shop={s} />)}
      </div>
      {data && <Pagination page={data.page} pages={data.pages} onChange={(n) => update("page", n)} />}
    </div>
  );
}
