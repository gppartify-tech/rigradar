import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { LayoutGrid, List, PackageSearch, SlidersHorizontal, X } from "lucide-react";
import { ListingCard } from "../components/ListingCard";
import { ProductCard, ProductRow } from "../components/ProductCard";
import { EmptyState, ErrorBox, PageHeader, Pagination, PageLoader } from "../components/ui";
import { CATEGORY, specLabel, specValue } from "../lib/format";
import { useApi } from "../lib/useApi";

const SORTS = [
  { value: "price_asc", label: "Lowest price" },
  { value: "price_desc", label: "Highest price" },
  { value: "stores", label: "Sold by most stores" },
  { value: "performance", label: "Fastest first", only: ["cpu", "gpu"] },
  { value: "performance", label: "Highest refresh rate", only: ["monitor"] },
  { value: "newest", label: "Newest" },
  { value: "name", label: "Name" },
];

function CheckList({ title, values, selected, onToggle, format = (v) => v, limit = 8 }) {
  const [all, setAll] = useState(false);
  if (!values?.length) return null;
  const shown = all ? values : values.slice(0, limit);
  return (
    <fieldset className="py-4 shadow-[0_-1px_0] shadow-ink-100 dark:shadow-ink-800 [&>legend]:float-left [&>legend]:w-full [&>legend+*]:clear-both">
      <legend className="mb-2 text-sm font-semibold text-ink-900 dark:text-ink-50">{title}</legend>
      <div className="space-y-1.5">
        {shown.map(({ value, count }) => (
          <label key={value} className="flex cursor-pointer items-center gap-2 text-sm text-ink-700 dark:text-ink-200">
            <input
              type="checkbox"
              className="h-4 w-4 rounded accent-brand-600"
              checked={selected.includes(value)}
              onChange={() => onToggle(value)}
            />
            <span className="flex-1 truncate">{format(value)}</span>
            <span className="text-xs text-ink-500 dark:text-ink-400">{count}</span>
          </label>
        ))}
      </div>
      {values.length > limit && (
        <button className="mt-2 text-xs font-semibold text-brand-700 dark:text-brand-400" onClick={() => setAll((a) => !a)}>
          {all ? "Show less" : `Show all ${values.length}`}
        </button>
      )}
    </fieldset>
  );
}

const STORE_NAMES = { igeek: "iGeek Megastore", compujordan: "CompuJordan", oriental: "Oriental Store" };
const VIEW_KEY = "partify_view";

function filterLabel(key, value) {
  if (key === "in_stock") return "In stock";
  if (key === "min_price") return `From JOD ${value}`;
  if (key === "max_price") return `Up to JOD ${value}`;
  if (key === "store") return STORE_NAMES[value] || value;
  if (!key.startsWith("spec_")) return value;
  const spec = key.slice(5);
  if (value === "true" || value === "false") return `${specLabel(spec)}: ${value === "true" ? "yes" : "no"}`;
  return String(specValue(spec, isNaN(value) ? value : Number(value)));
}

function storedView() {
  try {
    return localStorage.getItem(VIEW_KEY) === "list" ? "list" : "grid";
  } catch {
    return "grid";
  }
}

export default function Browse() {
  const { category } = useParams();
  const [params, setParams] = useSearchParams();
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [view, setView] = useState(storedView);
  const chooseView = (next) => {
    setView(next);
    try {
      localStorage.setItem(VIEW_KEY, next);
    } catch {
      /* private mode */
    }
  };
  const meta = category ? CATEGORY[category] : null;

  const q = params.get("q") || "";
  const page = Number(params.get("page") || 1);
  const sort = params.get("sort") || "price_asc";
  const inStock = params.get("in_stock") === "true";
  const brands = params.getAll("brand");
  const stores = params.getAll("store");
  const specParams = {};
  for (const [key, value] of params.entries()) {
    if (key.startsWith("spec_")) (specParams[key] ||= []).push(value);
  }

  const query = {
    category, q, page, sort, in_stock: inStock || undefined, brand: brands, store: stores,
    min_price: params.get("min_price") || undefined, max_price: params.get("max_price") || undefined,
    page_size: 24, ...specParams,
  };
  const { data, loading, error } = useApi("/products", query);
  // A search also covers what shops and members sell, not only the three stores.
  const searching = !category && q.trim() !== "";
  const { data: listings } = useApi(searching ? "/listings" : null, { q, page_size: 8 });
  const members = searching && page === 1 && listings?.items.length ? listings : null;
  const { data: facets } = useApi(category ? "/products/facets" : null, { category });

  const update = (changes) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      next.delete(key);
      if (Array.isArray(value)) value.forEach((v) => next.append(key, v));
      else if (value !== undefined && value !== null && value !== "" && value !== false) next.set(key, value);
    }
    if (!("page" in changes)) next.delete("page");
    setParams(next);
  };
  const toggle = (key, value) => {
    const current = params.getAll(key);
    update({ [key]: current.includes(value) ? current.filter((v) => v !== value) : [...current, value] });
  };
  const chosenFilters = [...params.entries()].filter(([k]) => !["q", "page", "sort"].includes(k));
  const activeFilters = chosenFilters.length;
  const remove = (key, value) => update({ [key]: params.getAll(key).filter((v) => v !== value) });

  const filters = (
    <div>
      <label className="flex cursor-pointer items-center justify-between py-2 text-sm font-medium">
        In stock only
        <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={inStock} onChange={(e) => update({ in_stock: e.target.checked ? "true" : "" })} />
      </label>
      <fieldset className="py-4 shadow-[0_-1px_0] shadow-ink-100 dark:shadow-ink-800 [&>legend]:float-left [&>legend]:w-full [&>legend+*]:clear-both">
        <legend className="mb-2 text-sm font-semibold text-ink-900 dark:text-ink-50">Price (JOD)</legend>
        <form
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            update({ min_price: f.get("min"), max_price: f.get("max") });
          }}
        >
          <input name="min" type="number" min="0" placeholder="Min" defaultValue={params.get("min_price") || ""} className="input py-1.5" />
          <span className="text-ink-500 dark:text-ink-400">–</span>
          <input name="max" type="number" min="0" placeholder="Max" defaultValue={params.get("max_price") || ""} className="input py-1.5" />
          <button className="btn btn-secondary btn-sm">Go</button>
        </form>
      </fieldset>
      {facets && (
        <>
          <CheckList title="Store" values={facets.stores} selected={stores} onToggle={(v) => toggle("store", v)}
            format={(v) => STORE_NAMES[v] || v} />
          {Object.entries(facets.specs).map(([key, values]) => (
            <CheckList key={key} title={specLabel(key)} values={values} selected={params.getAll(`spec_${key}`)}
              onToggle={(v) => toggle(`spec_${key}`, v)}
              format={(v) => (v === "true" ? "Yes" : v === "false" ? "No" : specValue(key, isNaN(v) ? v : Number(v)))} />
          ))}
          <CheckList title="Brand" values={facets.brands} selected={brands} onToggle={(v) => toggle("brand", v)} />
        </>
      )}
      {activeFilters > 0 && (
        <button className="btn btn-ghost btn-sm mt-2 w-full" onClick={() => setParams(q ? { q } : {})}>
          <X className="h-4 w-4" /> Clear all filters
        </button>
      )}
    </div>
  );

  const title = meta ? meta.name : q ? `Results for “${q}”` : "All parts";
  const viewButton = (value, label, Icon) => (
    <button
      type="button"
      onClick={() => chooseView(value)}
      aria-pressed={view === value}
      aria-label={label}
      title={label}
      className={`rounded-md p-2 ${view === value ? "bg-ink-900 text-white dark:bg-ink-100 dark:text-ink-900" : "text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800"}`}
    >
      <Icon className="h-4 w-4" />
    </button>
  );
  return (
    <div className="container-page py-8">
      <PageHeader
        eyebrow={meta ? "Price comparison" : "Search"}
        title={title}
        actions={
          <>
            {meta && (
              <button className="btn btn-secondary lg:hidden" onClick={() => setFiltersOpen((o) => !o)} aria-expanded={filtersOpen}>
                <SlidersHorizontal className="h-4 w-4" /> Filters {activeFilters > 0 && `(${activeFilters})`}
              </button>
            )}
            <select className="input w-0 min-w-0 flex-1 sm:w-auto sm:flex-none" value={sort} onChange={(e) => update({ sort: e.target.value })} aria-label="Sort by">
              {SORTS.filter((s) => !s.only || s.only.includes(category)).map((s) => (
                <option key={s.label} value={s.value}>{s.label}</option>
              ))}
            </select>
            <div className="flex rounded-lg border border-ink-300 bg-white p-1 dark:border-ink-700 dark:bg-ink-900">
              {viewButton("grid", "Grid view", LayoutGrid)}
              {viewButton("list", "List view", List)}
            </div>
          </>
        }
      >
        {data ? `${data.total.toLocaleString()} products${searching ? " from the stores" : ""}` : " "}
        {meta && " · best price across iGeek, CompuJordan and Oriental Store"}
      </PageHeader>

      {activeFilters > 0 && (
        <ul className="mt-4 flex flex-wrap gap-2" aria-label="Active filters">
          {chosenFilters.map(([key, value]) => (
            <li key={`${key}-${value}`}>
              <button
                onClick={() => remove(key, value)}
                className="inline-flex min-h-9 items-center gap-1.5 rounded-full bg-brand-600 px-3 text-xs font-semibold text-white hover:bg-brand-700"
              >
                {filterLabel(key, value)} <X className="h-3.5 w-3.5" aria-label="remove filter" />
              </button>
            </li>
          ))}
          <li>
            <button className="btn btn-ghost btn-sm" onClick={() => setParams(q ? { q } : {})}>Clear all</button>
          </li>
        </ul>
      )}

      <div className={`mt-6 grid gap-6 ${meta ? "lg:grid-cols-[260px_1fr]" : ""}`}>
        {meta && (
          <aside className={`${filtersOpen ? "block" : "hidden"} lg:block`} aria-label="Filters">
            <div className="card p-4">{filters}</div>
          </aside>
        )}
        <section className="min-w-0">
          <ErrorBox error={error} />
          {!data && loading && <PageLoader />}
          {members && (
            <div className="mb-8">
              <h2 className="mb-3 text-lg font-bold">
                Sold by shops and members <span className="text-sm font-normal text-ink-500 dark:text-ink-400">({members.total})</span>
              </h2>
              <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 lg:grid-cols-4">
                {members.items.map((l) => <ListingCard key={l.id} listing={l} />)}
              </div>
              {members.total > members.items.length && (
                <Link to={`/marketplace?q=${encodeURIComponent(q)}`} className="link mt-3 inline-block text-sm">
                  See all {members.total} in the marketplace
                </Link>
              )}
              {data?.items.length > 0 && <h2 className="mt-8 text-lg font-bold">From the stores</h2>}
            </div>
          )}
          {data && data.items.length === 0 && !members && (
            <EmptyState icon={PackageSearch} title="Nothing matches">
              Try removing a filter, or search for a shorter name (e.g. “4060” instead of the full model).
            </EmptyState>
          )}
          <div
            className={`transition-opacity ${loading && data ? "opacity-50" : ""} ${
              view === "list" ? "space-y-3" : `grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 ${meta ? "xl:grid-cols-4" : "lg:grid-cols-4 xl:grid-cols-5"}`
            }`}
          >
            {data?.items.map((p) => (view === "list" ? <ProductRow key={p.id} product={p} /> : <ProductCard key={p.id} product={p} />))}
          </div>
          {data && <Pagination page={data.page} pages={data.pages} onChange={(n) => update({ page: n })} />}
        </section>
      </div>
    </div>
  );
}
