import { Link, useSearchParams } from "react-router";
import { MapPin, Package, Search, Store } from "lucide-react";
import { EmptyState, ErrorBox, PageLoader, Pagination, ShopLogo } from "../components/ui";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";

export function ShopCard({ shop }) {
  return (
    <Link to={`/shops/${shop.slug}`} className="card group flex flex-col overflow-hidden transition hover:-translate-y-0.5 hover:shadow-md">
      {shop.cover_url ? (
        <img src={shop.cover_url} alt="" loading="lazy" className="h-28 w-full object-cover" />
      ) : (
        <div className="h-28 bg-gradient-to-br from-indigo-500 to-violet-600 dark:from-indigo-700 dark:to-violet-900" />
      )}
      <div className="flex flex-1 flex-col px-5 pb-5">
        <ShopLogo shop={shop} size="h-16 w-16" className="-mt-8 border-4 border-white text-xl dark:border-slate-900" />
        <h2 className="mt-2 line-clamp-1 text-lg font-bold group-hover:text-indigo-700 dark:group-hover:text-indigo-300" dir="auto">{shop.name}</h2>
        <p className="mt-1 line-clamp-2 flex-1 text-sm text-slate-500 dark:text-slate-400" dir="auto">{shop.description || `Run by ${shop.owner.display_name}`}</p>
        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          <span className="chip"><Package className="h-3 w-3" /> {shop.item_count} item{shop.item_count === 1 ? "" : "s"} for sale</span>
          {shop.city && <span className="chip"><MapPin className="h-3 w-3" /> {shop.city}</span>}
        </div>
      </div>
    </Link>
  );
}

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
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Shops</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Members who sell on Partify. Open a shop to see everything it has for sale.</p>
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
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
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
