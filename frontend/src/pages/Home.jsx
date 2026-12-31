import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { Search, Store } from "lucide-react";
import { isStale } from "../components/StaleNotice";
import StoreComparison, { inStockOffers } from "../components/StoreComparison";
import { ProductImage, Spinner } from "../components/ui";
import { ACCESSORY_CATEGORIES, PART_CATEGORIES, formatPrice, storeDot, timeAgo } from "../lib/format";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";
import { ListingCard } from "../components/ListingCard";
import { ShopCard } from "../components/ShopCard";

const QUICK = ["RTX 5060", "RX 9070 XT", "7800X3D", "DDR5 32GB", "NVMe 1TB", "Logitech G502", "144Hz"];
const PRESETS = [
  { budget: 900, use: "gaming", resolution: "1080p", title: "1080p gaming", text: "Esports and new games at 1080p" },
  { budget: 1500, use: "gaming", resolution: "1440p", title: "1440p gaming", text: "High settings, high refresh rate" },
  { budget: 2000, use: "creator", title: "Creator", text: "Video editing, 3D and streaming" },
  { budget: 550, use: "office", title: "Study & office", text: "Quiet and efficient, no graphics card" },
];
const EXAMPLES = [
  { category: "cpu", label: "Processor" },
  { category: "monitor", label: "Monitor" },
  { category: "gpu", label: "Graphics card" },
];

// A real part where the choice of store matters: of the most widely sold ones in the category,
// the one with the widest gap between its cheapest and dearest store.
function useWidestGap(category) {
  const [result, setResult] = useState({ category: null, product: null });
  useEffect(() => {
    let alive = true;
    api("/products", { params: { category, sort: "stores", in_stock: true, page_size: 8 } })
      .then((list) => Promise.all(list.items.map((p) => api(`/products/${p.id}`))))
      .then((products) => {
        const gap = (p) => {
          const rows = inStockOffers(p.offers);
          return rows.length < 2 ? -1 : (rows[rows.length - 1].price - rows[0].price) / rows[rows.length - 1].price;
        };
        const product = products.sort((a, b) => gap(b) - gap(a))[0];
        if (alive) setResult({ category, product: product && gap(product) > 0 ? product : null });
      })
      .catch(() => alive && setResult({ category, product: null }));
    return () => {
      alive = false;
    };
  }, [category]);
  return { product: result.product, loading: result.category !== category };
}

function Comparison() {
  const [category, setCategory] = useState(EXAMPLES[0].category);
  const { product, loading } = useWidestGap(category);
  const rows = inStockOffers(product?.offers);
  return (
    <div className="rounded-2xl bg-white p-5 text-ink-900 sm:p-6 dark:bg-ink-900 dark:text-ink-50">
      <div className="flex flex-wrap gap-1" role="group" aria-label="Example part">
        {EXAMPLES.map((e) => (
          <button
            key={e.category}
            onClick={() => setCategory(e.category)}
            aria-pressed={category === e.category}
            className={`min-h-9 rounded-lg px-3 text-sm font-semibold ${category === e.category ? "bg-brand-900 text-white dark:bg-ink-100 dark:text-ink-900" : "text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"}`}
          >
            {e.label}
          </button>
        ))}
      </div>
      <div className="mt-4 min-h-72">
        {loading ? (
          <div className="flex justify-center py-24"><Spinner /></div>
        ) : !product ? (
          <p className="py-24 text-center text-sm text-ink-500 dark:text-ink-400">No part here is in stock at two stores today. Try another type.</p>
        ) : (
          <>
            <Link to={`/product/${product.id}`} className="group flex items-center gap-4">
              <ProductImage src={product.image_url} category={product.category} className="h-16 w-16 shrink-0 rounded-lg p-1 sm:h-24 sm:w-24" />
              <span className="line-clamp-3 font-display text-xl font-bold leading-snug group-hover:underline">{product.name}</span>
            </Link>
            <StoreComparison key={product.id} offers={product.offers} className="mt-5" />
            <p className="mt-5 text-sm">
              Buying at {rows[0].store.name} saves you{" "}
              <strong className="font-bold">{formatPrice(rows[rows.length - 1].price - rows[0].price)}</strong>.
            </p>
          </>
        )}
      </div>
    </div>
  );
}

function Hero() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const { data: stores } = useApi("/stores");
  const { data: cats } = useApi("/categories");
  const tracked = (cats || []).reduce((n, c) => n + c.product_count, 0);
  const lastUpdate = (stores || []).map((s) => s.last_scraped_at).filter(Boolean).sort().pop();
  return (
    <section className="on-board bg-brand-900 text-white dark:bg-brand-950">
      <div className="container-page grid gap-x-10 gap-y-6 pb-10 pt-6 sm:pb-14 sm:pt-14 lg:grid-cols-[1.1fr_1fr] lg:gap-y-0">
        <div className="lg:self-end">
          <h1 className="text-4xl font-bold leading-none sm:text-6xl lg:text-7xl">See which store sells your part for less</h1>
          <p className="mt-3 max-w-xl text-base text-brand-100 sm:mt-5 sm:text-lg">
            {tracked ? `${tracked.toLocaleString()} PC parts and accessories` : "PC parts and accessories"} from iGeek,
            CompuJordan and Oriental Store, with every price change kept.
          </p>
          <form
            className="mt-5 flex max-w-xl gap-2 sm:mt-7"
            role="search"
            onSubmit={(e) => {
              e.preventDefault();
              if (q.trim()) navigate(`/search?q=${encodeURIComponent(q.trim())}`);
            }}
          >
            <div className="relative min-w-0 flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-ink-500" />
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                className="min-h-13 w-full rounded-lg bg-white pl-11 pr-3 text-base text-ink-900 placeholder:text-ink-500 focus:outline-2 focus:outline-offset-2 focus:outline-brand-400"
                placeholder="e.g. RTX 5070 Ti"
                aria-label="Search parts"
              />
            </div>
            <button className="btn btn-accent min-h-13 px-4 text-base sm:px-7">
              <span>Search<span className="hidden sm:inline"> prices</span></span>
            </button>
          </form>
        </div>
        <div className="lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-center">
          <Comparison />
        </div>
        <div className="lg:col-start-1 lg:self-start">
          <p className="mt-4 flex max-w-xl flex-wrap gap-x-4 gap-y-2 text-sm text-brand-100">
            {QUICK.map((term) => (
              <Link key={term} to={`/search?q=${encodeURIComponent(term)}`} className="underline decoration-white/30 underline-offset-4 hover:text-white hover:decoration-brand-400">
                {term}
              </Link>
            ))}
          </p>
          {lastUpdate && !(stores || []).some(isStale) && <p className="mt-8 text-sm text-brand-200">Prices last checked {timeAgo(lastUpdate)}.</p>}
        </div>
      </div>
    </section>
  );
}

function SectionHeader({ title, to, link }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-3">
      <h2 className="section-title">{title}</h2>
      {to && <Link to={to} className="link text-sm">{link}</Link>}
    </div>
  );
}

function CategoryRows({ title, categories, stats }) {
  return (
    <div>
      <h3 className="border-b-2 border-brand-900 pb-2 text-lg font-bold dark:border-brand-400">{title}</h3>
      <ul className={`grid gap-x-8 ${categories.length > 4 ? "sm:grid-cols-2" : ""}`}>
        {categories.map(({ slug, name, icon: Icon }) => (
          <li key={slug} className="border-b border-ink-200 dark:border-ink-800">
            <Link to={`/parts/${slug}`} className="group flex min-h-16 items-center gap-3 py-3">
              <Icon className="h-6 w-6 shrink-0 text-brand-700 dark:text-brand-400" strokeWidth={1.75} aria-hidden="true" />
              <span className="min-w-0 flex-1">
                <span className="block font-semibold group-hover:underline">{name}</span>
                <span className="block text-xs text-ink-500 dark:text-ink-400">{stats[slug] ? `${stats[slug].in_stock_count} in stock` : "\u00a0"}</span>
              </span>
              {stats[slug] && (
                <span className="shrink-0 text-right">
                  <span className="block text-xs text-ink-500 dark:text-ink-400">from</span>
                  <span className="price block text-lg">{formatPrice(stats[slug].min_price)}</span>
                </span>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Categories() {
  const { data } = useApi("/categories");
  const stats = Object.fromEntries((data || []).map((c) => [c.slug, c]));
  return (
    <section className="container-page mt-12 grid gap-10 lg:grid-cols-[2fr_1fr]" aria-label="Browse by type">
      <CategoryRows title="Parts for your build" categories={PART_CATEGORIES} stats={stats} />
      <CategoryRows title="Accessories" categories={ACCESSORY_CATEGORIES} stats={stats} />
    </section>
  );
}

// A drop we recorded gets the discount badge. A store's own "was" price is only its claim,
// so it is listed apart, attributed to the store and without a percentage.
function DealRow({ deal }) {
  const recorded = deal.kind === "price_drop";
  return (
    <li className="-mt-px border-t border-ink-200 md:odd:border-r dark:border-ink-800">
      <Link to={`/product/${deal.product.id}`} className="flex h-full items-center gap-3 p-3 hover:bg-ink-50 sm:gap-4 sm:px-4 dark:hover:bg-ink-800">
        <ProductImage src={deal.product.image_url} category={deal.product.category} className="h-16 w-16 shrink-0 rounded-lg p-1" />
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2 text-sm font-semibold">{deal.product.name}</span>
          <span className="mt-1 flex items-center gap-1.5 text-xs text-ink-500 dark:text-ink-400">
            <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: storeDot(deal.store) }} /> {deal.store.name}
          </span>
        </span>
        <span className="shrink-0 text-right">
          <span className="price block text-xl">{formatPrice(deal.price)}</span>
          <span className="block text-xs text-ink-500 dark:text-ink-400">
            {recorded ? <><span className="sr-only">was </span><s>{formatPrice(deal.reference_price)}</s></> : `Store says was ${formatPrice(deal.reference_price)}`}
          </span>
        </span>
        {recorded && (
          <span className="tabular w-14 shrink-0 rounded-md bg-brand-600 py-1 text-center font-display text-sm font-bold text-white">
            −{Math.round(deal.drop_pct)}%
          </span>
        )}
      </Link>
    </li>
  );
}

function DealList({ title, note, deals }) {
  if (!deals.length) return null;
  return (
    <section className="container-page mt-16">
      <SectionHeader title={title} />
      <p className="mt-2 max-w-2xl text-sm text-ink-600 dark:text-ink-300">{note}</p>
      <ul className="card mt-5 grid overflow-hidden md:grid-cols-2">
        {deals.map((deal) => <DealRow key={deal.product.id} deal={deal} />)}
      </ul>
    </section>
  );
}

function Deals({ deals }) {
  return (
    <>
      <DealList
        title="Prices that just dropped"
        note="Drops we recorded ourselves in the last 14 days."
        deals={deals.filter((d) => d.kind === "price_drop")}
      />
      <DealList
        title="On sale at the stores"
        note="The earlier price is the store's own claim. We haven't checked it."
        deals={deals.filter((d) => d.kind === "store_sale")}
      />
    </>
  );
}

function BuildPresets() {
  return (
    <section className="container-page mt-16">
      <SectionHeader title="Start from a budget" to="/assistant" link="Or describe it to the assistant" />
      <p className="mt-2 max-w-2xl text-sm text-ink-600 dark:text-ink-300">
        We check socket, memory, power and case size, and only pick parts that are in stock.
      </p>
      <div className="card mt-5 grid overflow-hidden sm:grid-cols-2 lg:grid-cols-4">
        {PRESETS.map((p) => (
          <Link key={p.title} to={`/builder?budget=${p.budget}&use=${p.use}${p.resolution ? `&res=${p.resolution}` : ""}`} className="group -ml-px -mt-px border-l border-t border-ink-200 p-5 hover:bg-brand-50 dark:border-ink-800 dark:hover:bg-ink-800">
            <span className="price block text-4xl">{formatPrice(p.budget)}</span>
            <span className="mt-2 block font-display text-lg font-bold group-hover:underline">{p.title}</span>
            <span className="block text-sm text-ink-500 dark:text-ink-400">{p.text}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}

function Community() {
  const { data: shops } = useApi("/shops", { page_size: 3 });
  const { data: listings } = useApi("/listings", { page_size: 4 });
  return (
    <>
      {shops?.items?.length > 0 && (
        <section className="container-page mt-16">
          <SectionHeader title="Shops run by members" to="/shops" link="All shops" />
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {shops.items.map((s) => <ShopCard key={s.id} shop={s} />)}
          </div>
        </section>
      )}
      {listings?.items?.length > 0 && (
        <section className="container-page mt-16">
          <SectionHeader title="Just listed" to="/marketplace" link="All listings" />
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {listings.items.map((l) => <ListingCard key={l.id} listing={l} />)}
          </div>
        </section>
      )}
    </>
  );
}

function SellBanner() {
  return (
    <section className="container-page mt-16">
      <div className="flex flex-wrap items-center justify-between gap-5 border-y-2 border-brand-900 py-7 dark:border-brand-400">
        <div>
          <h2 className="text-2xl font-bold">Upgrading? Sell what you replace.</h2>
          <p className="mt-1 text-sm text-ink-600 dark:text-ink-300">List single items, or open a shop with its own page.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/marketplace/new" className="btn btn-primary">Sell an item</Link>
          <Link to="/shops/new" className="btn btn-secondary"><Store className="h-4 w-4" /> Open a shop</Link>
        </div>
      </div>
    </section>
  );
}

export default function Home() {
  const { data } = useApi("/deals", { limit: 8 });
  return (
    <>
      <Hero />
      <Categories />
      <Deals deals={data || []} />
      <BuildPresets />
      <Community />
      <SellBanner />
    </>
  );
}
