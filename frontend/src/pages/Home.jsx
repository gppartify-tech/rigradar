import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { ArrowRight, Bell, Bot, Search, ShoppingBag, Store, TrendingDown, Wrench } from "lucide-react";
import { ProductCard } from "../components/ProductCard";
import { ProductImage } from "../components/ui";
import { ACCESSORY_CATEGORIES, PART_CATEGORIES, formatPrice, storeDot, timeAgoShort } from "../lib/format";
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
const STEPS = [
  { icon: Search, title: "Compare", text: "One page per item with every store's price and stock." },
  { icon: Bell, title: "Get alerted", text: "Set a target price. We tell you when a store reaches it." },
  { icon: Bot, title: "Ask", text: "Describe your budget and games, in English or Arabic." },
  { icon: ShoppingBag, title: "Trade", text: "Sell the parts you replace, or buy from other builders." },
];

const discount = (deal) => `−${Math.round(deal.drop_pct)}%`;

function DealBadge({ deal }) {
  return <span className="rounded-md bg-accent-500 px-2 py-0.5 text-xs font-bold text-ink-950">{discount(deal)}</span>;
}

// Rings like the logo's radar: flat decoration, hidden from screen readers.
function Rings() {
  return (
    <svg aria-hidden="true" className="pointer-events-none absolute -right-40 -top-40 h-[640px] w-[640px] text-white/10" viewBox="0 0 100 100" fill="none" stroke="currentColor" strokeWidth="0.4">
      {[12, 24, 36, 48].map((r) => <circle key={r} cx="50" cy="50" r={r} />)}
      <path d="M50 50 L84 16" />
    </svg>
  );
}

function Hero({ deals }) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const { data: stores } = useApi("/stores");
  const { data: cats } = useApi("/categories");
  const tracked = (cats || []).reduce((n, c) => n + c.product_count, 0);
  const lastUpdate = (stores || []).map((s) => s.last_scraped_at).filter(Boolean).sort().pop();
  return (
    <section className="relative overflow-hidden bg-brand-900 text-white dark:bg-brand-950">
      <Rings />
      <div className={`container-page relative grid gap-10 py-12 sm:py-16 ${deals.length ? "lg:grid-cols-[1.25fr_1fr] lg:items-center" : ""}`}>
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-brand-300">PC prices in Jordan, side by side</p>
          <h1 className="mt-3 text-4xl font-bold leading-[1.08] tracking-tight sm:text-6xl">
            Find the lowest price for any <span className="text-accent-400">PC part</span>
          </h1>
          <form
            className="mt-7 flex flex-col gap-2 rounded-xl bg-white p-2 sm:flex-row dark:bg-ink-900"
            role="search"
            onSubmit={(e) => {
              e.preventDefault();
              if (q.trim()) navigate(`/search?q=${encodeURIComponent(q.trim())}`);
            }}
          >
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-ink-500 dark:text-ink-400" />
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                className="min-h-12 w-full rounded-lg bg-transparent pl-11 pr-3 text-base text-ink-900 placeholder:text-ink-500 focus:outline-2 focus:outline-brand-600 dark:text-ink-50 dark:placeholder:text-ink-400"
                placeholder="Search a part, e.g. RTX 5070 Ti"
                aria-label="Search parts"
              />
            </div>
            <button className="btn btn-accent min-h-12 px-8 text-base">Search</button>
          </form>
          <div className="mt-4 flex flex-wrap gap-2">
            {QUICK.map((term) => (
              <Link key={term} to={`/search?q=${encodeURIComponent(term)}`} className="rounded-full border border-white/25 px-3 py-1.5 text-xs font-medium text-brand-50 transition-colors hover:border-white hover:bg-white/10">
                {term}
              </Link>
            ))}
          </div>
          <dl className="mt-9 flex flex-wrap gap-x-10 gap-y-4">
            {[
              ["Products tracked", tracked ? tracked.toLocaleString() : "—"],
              ["Stores compared", stores?.length ?? "—"],
              ["Last price check", lastUpdate ? timeAgoShort(lastUpdate) : "—"],
            ].map(([label, value]) => (
              <div key={label}>
                <dd className="font-display text-3xl font-bold">{value}</dd>
                <dt className="text-xs font-medium text-brand-200">{label}</dt>
              </div>
            ))}
          </dl>
        </div>

        {deals.length > 0 && (
          <div className="rounded-2xl bg-white p-2 text-ink-900 dark:bg-ink-900 dark:text-ink-50">
            <h2 className="flex items-center gap-2 px-3 py-2 text-sm font-bold uppercase tracking-widest">
              <TrendingDown className="h-4 w-4 text-accent-600" aria-hidden="true" /> Biggest price drops
            </h2>
            <ul>
              {deals.map((deal) => (
                <li key={deal.product.id} className="border-t border-ink-200 dark:border-ink-800">
                  <Link to={`/product/${deal.product.id}`} className="flex items-center gap-3 rounded-lg p-3 transition-colors hover:bg-ink-100 dark:hover:bg-ink-800">
                    <ProductImage src={deal.product.image_url} category={deal.product.category} className="h-14 w-14 shrink-0 rounded-lg p-1" />
                    <span className="min-w-0 flex-1">
                      <span className="line-clamp-1 text-sm font-semibold">{deal.product.name}</span>
                      <span className="mt-0.5 flex items-center gap-1.5 text-xs text-ink-500 dark:text-ink-400">
                        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: storeDot(deal.store) }} /> {deal.store.name}
                      </span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className="price block text-lg">{formatPrice(deal.price)}</span>
                      <DealBadge deal={deal} />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}

function SectionHeader({ eyebrow, title, to, link }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h2 className="section-title mt-1">{title}</h2>
      </div>
      {to && (
        <Link to={to} className="link flex items-center gap-1 text-sm">
          {link} <ArrowRight className="h-4 w-4" />
        </Link>
      )}
    </div>
  );
}

// "Bento" grid: graphics cards get the big block, the build tool gets the orange one.
function Categories() {
  const { data } = useApi("/categories");
  const stats = Object.fromEntries((data || []).map((c) => [c.slug, c]));
  const [cpu, gpu, ...parts] = PART_CATEGORIES;
  const tiles = [cpu, ...parts];
  const summary = (slug) => (stats[slug] ? `${stats[slug].in_stock_count} in stock · from ${formatPrice(stats[slug].min_price)}` : " ");

  const Tile = ({ slug, name, icon: Icon }) => (
    <Link to={`/parts/${slug}`} className="card card-link flex min-h-32 flex-col justify-between gap-3 p-4">
      <Icon className="h-7 w-7 text-brand-700 dark:text-brand-400" aria-hidden="true" />
      <span>
        <span className="block font-display font-bold">{name}</span>
        <span className="mt-0.5 block text-xs text-ink-500 dark:text-ink-400">{summary(slug)}</span>
      </span>
    </Link>
  );

  return (
    <section className="container-page mt-14">
      <SectionHeader eyebrow="Browse" title="What are you looking for?" />
      <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Link to={`/parts/${gpu.slug}`} className="col-span-2 flex min-h-40 flex-col justify-between rounded-2xl bg-brand-700 p-6 text-white transition-colors hover:bg-brand-800 lg:row-span-2">
          <gpu.icon className="h-14 w-14 lg:h-20 lg:w-20" strokeWidth={1.5} aria-hidden="true" />
          <span>
            <span className="block font-display text-3xl font-bold">{gpu.name}</span>
            <span className="mt-1 flex items-center gap-2 text-sm text-brand-100">
              {summary(gpu.slug)} <ArrowRight className="h-4 w-4" />
            </span>
          </span>
        </Link>
        {tiles.map((c) => <Tile key={c.slug} {...c} />)}
        <Link to="/builder" className="flex min-h-32 flex-col justify-between gap-3 rounded-2xl bg-accent-500 p-4 text-ink-950 transition-colors hover:bg-accent-400">
          <Wrench className="h-7 w-7" aria-hidden="true" />
          <span>
            <span className="block font-display text-lg font-bold leading-tight">Build a whole PC</span>
            <span className="mt-0.5 flex items-center gap-1 text-xs font-semibold">Parts that fit together <ArrowRight className="h-3.5 w-3.5" /></span>
          </span>
        </Link>
        {ACCESSORY_CATEGORIES.map((c) => <Tile key={c.slug} {...c} />)}
      </div>
    </section>
  );
}

function Deals({ deals }) {
  if (!deals.length) return null;
  return (
    <section className="container-page mt-16">
      <SectionHeader eyebrow="Deals" title="More prices that just dropped" />
      <div className="mt-6 grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-4">
        {deals.map((deal) => (
          <ProductCard
            key={deal.product.id}
            product={{ ...deal.product, best_price: deal.price, best_store: deal.store }}
            badge={<DealBadge deal={deal} />}
          />
        ))}
      </div>
    </section>
  );
}

function BuildPresets() {
  return (
    <section className="container-page mt-16">
      <SectionHeader eyebrow="PC Builder" title="Get a build in one click" to="/assistant" link="Or ask the assistant" />
      <p className="mt-2 max-w-2xl text-sm text-ink-600 dark:text-ink-300">
        We check socket, memory, power and case size, and only pick parts that are in stock today.
      </p>
      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {PRESETS.map((p) => (
          <Link key={p.title} to={`/builder?budget=${p.budget}&use=${p.use}${p.resolution ? `&res=${p.resolution}` : ""}`} className="card card-link group p-5">
            <span className="price block text-3xl">{formatPrice(p.budget)}</span>
            <span className="mt-3 block font-display font-bold">{p.title}</span>
            <span className="mt-0.5 block text-sm text-ink-500 dark:text-ink-400">{p.text}</span>
            <span className="mt-4 flex items-center gap-1 text-sm font-semibold text-ink-700 group-hover:underline dark:text-ink-200">
              Build it <ArrowRight className="h-4 w-4" />
            </span>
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
          <SectionHeader eyebrow="Community" title="Shops run by members" to="/shops" link="All shops" />
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {shops.items.map((s) => <ShopCard key={s.id} shop={s} />)}
          </div>
        </section>
      )}
      {listings?.items?.length > 0 && (
        <section className="container-page mt-16">
          <SectionHeader eyebrow="Marketplace" title="Just listed" to="/marketplace" link="All listings" />
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {listings.items.map((l) => <ListingCard key={l.id} listing={l} />)}
          </div>
        </section>
      )}
    </>
  );
}

function HowItWorks() {
  return (
    <section className="container-page mt-16">
      <div className="card p-6 sm:p-8">
        <ol className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(({ icon: Icon, title, text }) => (
            <li key={title}>
              <span className="inline-flex rounded-lg bg-brand-100 p-2.5 text-brand-800 dark:bg-brand-500/15 dark:text-brand-300">
                <Icon className="h-5 w-5" aria-hidden="true" />
              </span>
              <h3 className="mt-3 font-bold">{title}</h3>
              <p className="mt-1 text-sm text-ink-600 dark:text-ink-300">{text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function SellBanner() {
  return (
    <section className="container-page mt-4">
      <div className="flex flex-wrap items-center justify-between gap-5 rounded-2xl bg-ink-900 p-6 text-white sm:p-8 dark:border dark:border-ink-800">
        <div>
          <h2 className="text-2xl font-bold">Upgrading? Sell what you replace.</h2>
          <p className="mt-1 text-sm text-ink-300">List single items, or open a shop with its own page.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/marketplace/new" className="btn btn-accent">Sell an item</Link>
          <Link to="/shops/new" className="btn border border-ink-600 text-white hover:border-white"><Store className="h-4 w-4" /> Open a shop</Link>
        </div>
      </div>
    </section>
  );
}

export default function Home() {
  const { data } = useApi("/deals", { limit: 12 });
  const deals = data || [];
  return (
    <>
      <Hero deals={deals.slice(0, 4)} />
      <Categories />
      <Deals deals={deals.slice(4, 12)} />
      <BuildPresets />
      <Community />
      <HowItWorks />
      <SellBanner />
    </>
  );
}
