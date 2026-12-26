import { Suspense, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import {
  Bell, Bot, ChevronDown, Heart, LogOut, Menu, Radar, Search, Settings, ShieldCheck, ShoppingBag, Store, User, Wrench, X, Moon, Sun, Tag,
} from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { ACCESSORY_CATEGORIES, PART_CATEGORIES, storeDot, timeAgo } from "../lib/format";
import { useTheme } from "../lib/theme";
import { useApi } from "../lib/useApi";
import { Avatar, PageLoader } from "./ui";

const NAV = [
  { to: "/builder", label: "PC Builder", icon: Wrench },
  { to: "/assistant", label: "AI Assistant", icon: Bot },
  { to: "/marketplace", label: "Marketplace", icon: ShoppingBag },
  { to: "/shops", label: "Shops", icon: Store },
];

function Logo({ className = "" }) {
  return (
    <Link to="/" className={`flex shrink-0 items-center gap-2 ${className}`}>
      <span className="rounded-lg bg-brand-700 p-1.5 text-white dark:bg-brand-400 dark:text-ink-950">
        <Radar className="h-5 w-5" aria-hidden="true" />
      </span>
      <span className="font-display text-xl font-bold tracking-tight">Partify</span>
      <span className="hidden rounded bg-accent-500 px-1 py-0.5 text-[10px] font-bold text-ink-950 sm:inline">JO</span>
    </Link>
  );
}

function SearchBox({ className = "", onDone }) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  return (
    <form
      className={`relative ${className}`}
      onSubmit={(e) => {
        e.preventDefault();
        if (!q.trim()) return;
        navigate(`/search?q=${encodeURIComponent(q.trim())}`);
        onDone?.();
      }}
      role="search"
    >
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500 dark:text-ink-400" />
      <input
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search parts, e.g. RTX 5070"
        aria-label="Search parts"
        className="min-h-11 w-full rounded-lg border border-ink-200 bg-ink-100 py-2 pl-9 pr-3 text-base text-ink-900 placeholder:text-ink-500 focus:border-brand-600 focus:bg-white focus:outline-2 focus:outline-brand-600/30 sm:text-sm dark:border-ink-700 dark:bg-ink-800 dark:text-ink-50 dark:placeholder:text-ink-400 dark:focus:bg-ink-950"
      />
    </form>
  );
}

function ThemeToggle() {
  const { isDark, toggle } = useTheme();
  return (
    <button
      onClick={toggle}
      className="rounded-lg p-2.5 text-ink-600 hover:bg-ink-100 hover:text-ink-900 dark:text-ink-300 dark:hover:bg-ink-800 dark:hover:text-white"
      aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
      title={isDark ? "Light mode" : "Dark mode"}
    >
      {isDark ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
    </button>
  );
}

function NotificationBell() {
  const [unread, setUnread] = useState(0);
  const location = useLocation();
  useEffect(() => {
    let alive = true;
    const load = () =>
      api("/notifications/unread-count")
        .then((d) => alive && setUnread(d.unread))
        .catch(() => {});
    load();
    const timer = setInterval(load, 60_000); // poll once a minute
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [location.pathname]);
  return (
    <Link to="/notifications" className="relative rounded-lg p-2.5 text-ink-600 hover:bg-ink-100 hover:text-ink-900 dark:text-ink-300 dark:hover:bg-ink-800 dark:hover:text-white" aria-label={`Notifications (${unread} unread)`}>
      <Bell className="h-5 w-5" />
      {unread > 0 && (
        <span className="absolute -right-0.5 -top-0.5 flex h-5 min-w-5 items-center justify-center rounded-full bg-accent-500 px-1 text-[11px] font-bold text-ink-950">
          {unread > 9 ? "9+" : unread}
        </span>
      )}
    </Link>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const navigate = useNavigate();
  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const items = [
    { to: `/u/${user.username}`, label: "My profile & listings", icon: User },
    user.shop
      ? { to: `/shops/${user.shop.slug}`, label: "My shop", icon: Store }
      : { to: "/shops/new", label: "Open a shop", icon: Store },
    { to: "/wishlist", label: "Wishlist & alerts", icon: Heart },
    { to: "/notifications", label: "Notifications", icon: Bell },
    { to: "/settings", label: "Settings", icon: Settings },
    ...(user.is_admin ? [{ to: "/admin", label: "Admin dashboard", icon: ShieldCheck }] : []),
  ];
  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="flex min-h-11 items-center gap-2 rounded-lg p-1 pr-2 hover:bg-ink-100 dark:hover:bg-ink-800" aria-expanded={open}>
        <Avatar user={user} size="h-8 w-8" />
        <ChevronDown className="h-4 w-4 text-ink-500 dark:text-ink-400" />
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-60 overflow-hidden rounded-2xl border border-ink-200 dark:border-ink-800 bg-white dark:bg-ink-900 py-1 text-ink-700 dark:text-ink-200 shadow-xl">
          <div className="border-b border-ink-100 dark:border-ink-800 px-4 py-3">
            <div className="font-semibold text-ink-900 dark:text-ink-50">{user.display_name}</div>
            <div className="text-xs text-ink-500 dark:text-ink-400">@{user.username}</div>
          </div>
          {items.map(({ to, label, icon: Icon }) => (
            <Link key={to} to={to} onClick={() => setOpen(false)} className="flex items-center gap-3 px-4 py-2 text-sm hover:bg-ink-50 dark:hover:bg-ink-800">
              <Icon className="h-4 w-4 text-ink-500 dark:text-ink-400" /> {label}
            </Link>
          ))}
          <button
            onClick={() => {
              logout();
              setOpen(false);
              navigate("/");
            }}
            className="flex w-full items-center gap-3 border-t border-ink-100 dark:border-ink-800 px-4 py-2 text-left text-sm hover:bg-ink-50 dark:hover:bg-ink-800"
          >
            <LogOut className="h-4 w-4 text-ink-500 dark:text-ink-400" /> Log out
          </button>
        </div>
      )}
    </div>
  );
}

function Navbar() {
  const { user } = useAuth();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);
  const active = (item) => location.pathname.startsWith(item.match || item.to);
  const mobileNav = [{ to: "/parts/gpu", label: "Browse parts" }, ...NAV, { to: "/marketplace/new", label: "Sell an item" }];

  return (
    <header className="sticky top-0 z-30 border-b border-ink-200 bg-white dark:border-ink-800 dark:bg-ink-900">
      <div className="container-page flex h-16 items-center gap-3 lg:gap-5">
        <Logo />
        <SearchBox className="hidden max-w-md flex-1 md:block" />
        <nav className="ml-auto hidden items-center gap-1 lg:flex" aria-label="Main">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={`whitespace-nowrap rounded-lg px-2.5 py-2 text-sm font-semibold transition-colors ${active(item) ? "bg-brand-50 text-brand-800 dark:bg-brand-500/15 dark:text-brand-300" : "text-ink-600 hover:bg-ink-100 hover:text-ink-900 dark:text-ink-300 dark:hover:bg-ink-800 dark:hover:text-white"}`}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-1 lg:ml-0">
          <ThemeToggle />
          {user ? (
            <>
              <NotificationBell />
              <UserMenu />
            </>
          ) : (
            <div className="hidden items-center gap-1 sm:flex">
              <Link to="/login" className="btn btn-ghost">Log in</Link>
              <Link to="/register" className="btn btn-primary xl:hidden">Sign up</Link>
            </div>
          )}
          <Link to="/marketplace/new" className="btn btn-accent ml-1 hidden whitespace-nowrap xl:inline-flex">
            <Tag className="h-4 w-4" aria-hidden="true" /> Sell an item
          </Link>
          <button
            className="rounded-lg p-2.5 text-ink-700 hover:bg-ink-100 lg:hidden dark:text-ink-200 dark:hover:bg-ink-800"
            onClick={() => setMobileOpen((o) => !o)}
            aria-label="Menu"
            aria-expanded={mobileOpen}
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>
      {mobileOpen && (
        <div className="border-t border-ink-200 lg:hidden dark:border-ink-800">
          <div className="container-page space-y-1 py-3">
            <SearchBox className="mb-2 md:hidden" onDone={() => setMobileOpen(false)} />
            {mobileNav.map((item) => (
              <Link key={item.label} to={item.to} className="block rounded-lg px-3 py-3 text-sm font-semibold text-ink-800 hover:bg-ink-100 dark:text-ink-100 dark:hover:bg-ink-800">
                {item.label}
              </Link>
            ))}
            {!user && (
              <div className="flex gap-2 pt-2">
                <Link to="/login" className="btn btn-secondary flex-1">Log in</Link>
                <Link to="/register" className="btn btn-primary flex-1">Sign up</Link>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
}

function CategoryBar() {
  const location = useLocation();
  return (
    <nav className="border-b border-ink-200 bg-white dark:border-ink-800 dark:bg-ink-900" aria-label="Categories">
      <div className="container-page flex gap-1 overflow-x-auto xl:gap-0 xl:overflow-visible">
        {[...PART_CATEGORIES, null, ...ACCESSORY_CATEGORIES].map((category) => {
          if (!category) return <span key="divider" className="mx-1 my-2.5 w-px shrink-0 self-stretch bg-ink-200 dark:bg-ink-700" />;
          const { slug, name, icon: Icon } = category;
          const active = location.pathname === `/parts/${slug}`;
          return (
            <Link
              key={slug}
              to={`/parts/${slug}`}
              aria-current={active ? "page" : undefined}
              className={`-mb-px flex shrink-0 items-center gap-1.5 border-b-[3px] px-2.5 py-2.5 text-sm font-medium transition-colors xl:gap-1 xl:px-1.5 xl:text-[13px] ${active ? "border-accent-500 text-ink-900 dark:text-white" : "border-transparent text-ink-600 hover:border-ink-300 hover:text-ink-900 dark:text-ink-300 dark:hover:border-ink-600 dark:hover:text-white"}`}
            >
              <Icon className="h-4 w-4 xl:h-3.5 xl:w-3.5" aria-hidden="true" /> {name}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

function FooterColumn({ title, children }) {
  return (
    <div>
      <h3 className="text-sm font-bold uppercase tracking-widest text-brand-300">{title}</h3>
      <ul className="mt-4 space-y-2 text-sm text-brand-50">{children}</ul>
    </div>
  );
}

function Footer() {
  const { data: stores } = useApi("/stores");
  const links = [
    ["/builder", "PC Builder"], ["/assistant", "AI Assistant"], ["/marketplace", "Marketplace"], ["/shops", "Shops"],
    ["/marketplace/new", "Sell an item"], ["/wishlist", "Price alerts"],
  ];
  return (
    <footer className="mt-20 bg-brand-950 text-white dark:border-t dark:border-ink-800">
      <div className="container-page grid gap-10 py-12 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_1fr_1.2fr]">
        <div>
          <Logo className="text-white" />
          <p className="mt-4 text-sm leading-relaxed text-brand-100">
            PC part and accessory prices across Jordanian stores, price-drop alerts, a build assistant and a marketplace for used gear.
          </p>
        </div>
        <FooterColumn title="Explore">
          {links.map(([to, label]) => (
            <li key={to}><Link to={to} className="hover:underline">{label}</Link></li>
          ))}
        </FooterColumn>
        <FooterColumn title="Stores we track">
          {(stores || []).map((s) => (
            <li key={s.id}>
              <a href={s.base_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 hover:underline">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: storeDot(s) }} /> {s.name}
              </a>
              <span className="block pl-[18px] text-xs text-brand-200">updated {timeAgo(s.last_scraped_at)}</span>
            </li>
          ))}
        </FooterColumn>
        <div className="text-sm leading-relaxed text-brand-100">
          <h3 className="text-sm font-bold uppercase tracking-widest text-brand-300">About the data</h3>
          <p className="mt-4">
            Prices come from the stores' public pages, following each store's robots.txt and at a gentle request rate. Always
            confirm the price on the store's website before buying.
          </p>
        </div>
      </div>
      <div className="border-t border-white/10 py-4 text-center text-xs text-brand-200">
        Partify · Graduation project · Prices in Jordanian Dinar (JOD)
      </div>
    </footer>
  );
}

export default function Layout() {
  const location = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [location.pathname]);
  const hideCategories = location.pathname.startsWith("/assistant");
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#content" className="btn btn-primary sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:px-4 focus:py-2">
        Skip to content
      </a>
      <Navbar />
      {!hideCategories && <CategoryBar />}
      <main id="content" tabIndex={-1} className="flex-1 focus:outline-none">
        <Suspense fallback={<PageLoader />}>
          <Outlet />
        </Suspense>
      </main>
      {!hideCategories && <Footer />}
    </div>
  );
}
