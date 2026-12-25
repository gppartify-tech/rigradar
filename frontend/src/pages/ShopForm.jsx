import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { Camera, ImagePlus, Trash2 } from "lucide-react";
import { ErrorBox, Field, PageLoader, ShopLogo } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useApi } from "../lib/useApi";

const EMPTY = { name: "", description: "", city: "", address: "", phone: "", website: "" };

// One form for both pages: /shops/new and /shops/edit (a user has one shop).
export default function ShopForm({ editing = false }) {
  const { user, refresh } = useAuth();
  const navigate = useNavigate();
  const { data: meta } = useApi("/meta");
  const { data: shop } = useApi(editing && user.shop ? `/shops/${user.shop.slug}` : null);
  const { data: mine } = useApi(editing ? null : `/users/${user.username}`);
  const [form, setForm] = useState({ ...EMPTY, city: user.city || "", phone: user.phone || "" });
  const [addExisting, setAddExisting] = useState(true);
  const [pictures, setPictures] = useState({}); // { logo: {file, url}, cover: {file, url} }
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!shop) return;
    setForm(Object.fromEntries(Object.keys(EMPTY).map((key) => [key, shop[key] || ""])));
  }, [shop]);

  if (editing && !user.shop && !busy) return <Navigate to="/shops/new" replace />;
  if (!editing && user.shop && !busy) return <Navigate to={`/shops/${user.shop.slug}`} replace />;
  if (editing && !shop) return <PageLoader />; // also while leaving the page after closing the shop

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const pick = (kind) => (e) => {
    const file = e.target.files[0];
    if (file) setPictures((p) => ({ ...p, [kind]: { file, url: URL.createObjectURL(file) } }));
  };
  const cover = pictures.cover?.url || shop?.cover_url;

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    let saved = null;
    try {
      saved = editing
        ? await api(`/shops/${shop.slug}`, { method: "PATCH", body: form })
        : await api("/shops", { method: "POST", body: { ...form, city: form.city || null, add_existing_listings: addExisting } });
      for (const [kind, { file }] of Object.entries(pictures)) {
        const data = new FormData();
        data.append("file", file);
        await api(`/shops/${saved.slug}/${kind}`, { method: "POST", form: data });
      }
      await refresh();
      navigate(`/shops/${saved.slug}`);
    } catch (err) {
      setError(err);
      if (saved && !editing) {
        // The shop exists, only a picture failed: go on in edit mode instead of "you already have a shop".
        await refresh();
        navigate("/shops/edit", { replace: true });
      }
      setBusy(false);
    }
  };
  const remove = async () => {
    if (!window.confirm("Close your shop? Its page disappears. Your items stay online as normal listings.")) return;
    setBusy(true); // no redirects from this page while we leave it
    try {
      await api(`/shops/${shop.slug}`, { method: "DELETE" });
      navigate(`/u/${user.username}`);
      await refresh();
    } catch (err) {
      setError(err);
      setBusy(false);
    }
  };

  return (
    <div className="container-page max-w-3xl py-8">
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{editing ? "Edit your shop" : "Open your shop"}</h1>
      <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Your shop gets its own page with all the items you sell. Anyone can open it.</p>

      <form onSubmit={submit} className="card mt-6 overflow-hidden">
        <label className="group relative block h-36 cursor-pointer bg-gradient-to-br from-indigo-500 to-violet-600 dark:from-indigo-700 dark:to-violet-900 sm:h-44">
          {cover && <img src={cover} alt="" className="h-full w-full object-cover" />}
          <span className="absolute right-3 top-3 flex items-center gap-1.5 rounded-lg bg-slate-900/70 px-2.5 py-1.5 text-xs font-semibold text-white group-hover:bg-slate-900">
            <ImagePlus className="h-4 w-4" /> {cover ? "Change cover" : "Add a cover photo"}
          </span>
          <input type="file" accept="image/*" className="sr-only" onChange={pick("cover")} aria-label="Cover photo" />
        </label>
        <div className="space-y-5 p-6">
          <div className="-mt-16 flex items-end gap-4">
            <ShopLogo shop={{ name: form.name, logo_url: pictures.logo?.url || shop?.logo_url }} size="h-24 w-24" className="relative border-4 border-white text-3xl dark:border-slate-900" />
            <label className="btn btn-secondary btn-sm cursor-pointer">
              <Camera className="h-4 w-4" /> {pictures.logo || shop?.logo_url ? "Change logo" : "Add a logo"}
              <input type="file" accept="image/*" className="sr-only" onChange={pick("logo")} aria-label="Logo" />
            </label>
          </div>
          <Field label="Shop name">
            <input className="input" required minLength={3} maxLength={80} dir="auto" value={form.name} onChange={set("name")} placeholder="e.g. Amman PC Parts" />
          </Field>
          <Field label="About the shop" hint="What you sell, opening hours, delivery, warranty…">
            <textarea className="input min-h-28" maxLength={3000} dir="auto" value={form.description} onChange={set("description")} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="City">
              <select className="input" value={form.city} onChange={set("city")}>
                <option value="">Select a city</option>
                {meta?.cities.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Address (optional)"><input className="input" maxLength={200} dir="auto" value={form.address} onChange={set("address")} placeholder="Street or building" /></Field>
            <Field label="Phone (shown to logged-in buyers)"><input className="input" maxLength={30} value={form.phone} onChange={set("phone")} placeholder="07X XXX XXXX" /></Field>
            <Field label="Website or social page (optional)"><input className="input" maxLength={300} value={form.website} onChange={set("website")} placeholder="https://…" /></Field>
          </div>
          {!editing && mine?.active_listings > 0 && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4 accent-indigo-600" checked={addExisting} onChange={(e) => setAddExisting(e.target.checked)} />
              Put my {mine.active_listings} current listing{mine.active_listings === 1 ? "" : "s"} in the shop
            </label>
          )}
          <ErrorBox error={error} />
          <div className="flex flex-wrap items-center justify-end gap-2">
            {editing && <button type="button" className="btn btn-danger mr-auto" onClick={remove}><Trash2 className="h-4 w-4" /> Close shop</button>}
            <Link to={editing ? `/shops/${shop.slug}` : "/shops"} className="btn btn-ghost">Cancel</Link>
            <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : editing ? "Save changes" : "Open my shop"}</button>
          </div>
        </div>
      </form>
    </div>
  );
}
