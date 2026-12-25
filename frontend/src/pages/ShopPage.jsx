import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { CalendarDays, Check, Globe, Lock, MapPin, Package, Pencil, Phone, Plus, Search, Share2, ShoppingBag } from "lucide-react";
import { EmptyState, ErrorBox, PageLoader, Pagination, ShopLogo } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate } from "../lib/format";
import { useApi } from "../lib/useApi";
import { ListingCard } from "./Marketplace";

function ShareButton() {
  const [copied, setCopied] = useState(false);
  const share = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href.split("?")[0]);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt("Copy the link to this shop:", window.location.href.split("?")[0]); // clipboard needs https or localhost
    }
  };
  return (
    <button className="btn btn-secondary btn-sm" onClick={share}>
      {copied ? <Check className="h-4 w-4" /> : <Share2 className="h-4 w-4" />} {copied ? "Link copied" : "Share"}
    </button>
  );
}

export default function ShopPage() {
  const { slug } = useParams();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [actionError, setActionError] = useState(null);
  const { data: shop, error, loading, setData } = useApi(`/shops/${slug}`);
  const category = params.get("category") || "";
  const sold = params.get("status") === "sold";
  const { data: items, error: itemsError, loading: itemsLoading, reload } = useApi("/listings", {
    shop: slug, page_size: 24, category, q: params.get("q"), sort: params.get("sort") || "newest",
    status: sold ? "sold" : "active", page: params.get("page"),
  });

  if (loading && !shop) return <PageLoader />;
  if (error) return <div className="container-page py-10"><ErrorBox error={error} /></div>;
  if (!shop) return null;
  const isOwner = user?.id === shop.owner.id;

  const update = (changes) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    if (!("page" in changes)) next.delete("page");
    setParams(next, { replace: true });
  };
  const addExisting = async () => {
    setActionError(null);
    try {
      setData(await api(`/shops/${slug}/add-listings`, { method: "POST" }));
      reload();
    } catch (err) {
      setActionError(err);
    }
  };
  const tab = (active) =>
    `shrink-0 rounded-full px-3.5 py-1.5 text-sm font-semibold ${active ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"}`;

  return (
    <div className="container-page py-8">
      <div className="card overflow-hidden">
        {shop.cover_url ? (
          <img src={shop.cover_url} alt="" className="h-36 w-full object-cover sm:h-52" />
        ) : (
          <div className="h-28 bg-gradient-to-br from-indigo-500 to-violet-600 dark:from-indigo-700 dark:to-violet-900 sm:h-36" />
        )}
        <div className="p-5 sm:p-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <ShopLogo shop={shop} size="h-24 w-24" className="-mt-16 border-4 border-white text-3xl dark:border-slate-900 sm:-mt-20" />
            <div className="flex flex-wrap gap-2">
              <ShareButton />
              {isOwner && <Link to="/shops/edit" className="btn btn-secondary btn-sm"><Pencil className="h-4 w-4" /> Edit shop</Link>}
              {isOwner && <Link to="/marketplace/new" className="btn btn-primary btn-sm"><Plus className="h-4 w-4" /> Add an item</Link>}
            </div>
          </div>
          <h1 className="mt-3 text-2xl font-bold tracking-tight sm:text-3xl" dir="auto">{shop.name}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-500 dark:text-slate-400">
            <Link to={`/u/${shop.owner.username}`} className="link">by {shop.owner.display_name}</Link>
            {(shop.address || shop.city) && (
              <span className="flex items-center gap-1"><MapPin className="h-4 w-4 shrink-0" /> <span dir="auto">{[shop.address, shop.city].filter(Boolean).join(", ")}</span></span>
            )}
            <span className="flex items-center gap-1"><CalendarDays className="h-4 w-4" /> Open since {formatDate(shop.created_at)}</span>
          </div>
          {shop.description && <p className="mt-4 max-w-3xl whitespace-pre-wrap text-sm leading-relaxed text-slate-700 dark:text-slate-200" dir="auto">{shop.description}</p>}
          <div className="mt-4 flex flex-wrap gap-2">
            {shop.phone && <a href={`tel:${shop.phone}`} className="btn btn-secondary btn-sm"><Phone className="h-4 w-4" /> {shop.phone}</a>}
            {!shop.phone && shop.has_phone && (
              <Link to={`/login?next=${encodeURIComponent(`/shops/${slug}`)}`} className="btn btn-secondary btn-sm"><Lock className="h-4 w-4" /> Log in to see the phone number</Link>
            )}
            {shop.website && (
              <a href={shop.website} target="_blank" rel="noreferrer noopener nofollow" className="btn btn-secondary btn-sm"><Globe className="h-4 w-4" /> Website</a>
            )}
          </div>
        </div>
      </div>

      {isOwner && shop.unlinked_count > 0 && (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-indigo-200 bg-indigo-50 px-5 py-4 text-sm text-indigo-900 dark:border-indigo-500/30 dark:bg-indigo-500/10 dark:text-indigo-100">
          <span>{shop.unlinked_count === 1 ? "1 of your listings isn't" : `${shop.unlinked_count} of your listings aren't`} in the shop yet.</span>
          <button className="btn btn-primary btn-sm" onClick={addExisting}>Add {shop.unlinked_count === 1 ? "it" : "them all"} to the shop</button>
        </div>
      )}
      <ErrorBox error={actionError} className="mt-4" />

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <div className="flex max-w-full gap-2 overflow-x-auto pb-1">
          <button className={tab(!category && !sold)} onClick={() => update({ category: "", status: "" })}>All items ({shop.item_count})</button>
          {shop.categories.map((c) => (
            <button key={c.slug} className={tab(!sold && category === c.slug)} onClick={() => update({ category: c.slug, status: "" })}>{c.name} ({c.count})</button>
          ))}
          {shop.sold_count > 0 && <button className={tab(sold)} onClick={() => update({ category: "", status: "sold" })}>Sold ({shop.sold_count})</button>}
        </div>
        <div className="flex w-full gap-2 sm:ml-auto sm:w-auto">
          <form
            className="relative flex-1"
            onSubmit={(e) => {
              e.preventDefault();
              update({ q: new FormData(e.currentTarget).get("q").trim() });
            }}
          >
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input name="q" defaultValue={params.get("q") || ""} placeholder="Search this shop…" className="input py-1.5 pl-9" aria-label="Search this shop" />
          </form>
          <select className="input w-auto py-1.5" value={params.get("sort") || "newest"} onChange={(e) => update({ sort: e.target.value })} aria-label="Sort">
            <option value="newest">Newest first</option>
            <option value="price_asc">Lowest price</option>
            <option value="price_desc">Highest price</option>
          </select>
        </div>
      </div>

      <ErrorBox error={itemsError} className="mt-4" />
      {!items && itemsLoading && <PageLoader />}
      {items?.items.length === 0 && (
        <div className="mt-6">
          {params.get("q") ? (
            <EmptyState icon={Package} title="Nothing found in this shop">Try a shorter word.</EmptyState>
          ) : (
            <EmptyState icon={ShoppingBag} title="This shop is empty right now" action={isOwner && <Link to="/marketplace/new" className="btn btn-primary">Add your first item</Link>}>
              {isOwner ? "Items you add show up here for everyone to see." : "Check back later."}
            </EmptyState>
          )}
        </div>
      )}
      <div className={`mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 ${itemsLoading && items ? "opacity-50" : ""}`}>
        {items?.items.map((l) => <ListingCard key={l.id} listing={l} showShop={false} />)}
      </div>
      {items && <Pagination page={items.page} pages={items.pages} onChange={(n) => update({ page: n })} />}
    </div>
  );
}
