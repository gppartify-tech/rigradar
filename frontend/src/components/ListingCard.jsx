import { Link } from "react-router";
import { MapPin, Store } from "lucide-react";
import { CONDITIONS, formatPrice, timeAgo } from "../lib/format";
import { ProductImage } from "./ui";

export function ListingCard({ listing, showShop = true }) {
  return (
    <Link to={`/marketplace/${listing.id}`} className="card group overflow-hidden card-link">
      <div className="relative">
        <ProductImage src={listing.cover_image} category={listing.category} alt={listing.title} className="aspect-[4/3] w-full object-cover" />
        {listing.status === "sold" && (
          <span className="absolute left-3 top-3 rounded-full bg-ink-900 px-2 py-0.5 text-xs font-bold text-white">SOLD</span>
        )}
      </div>
      <div className="p-4">
        <h3 className="line-clamp-1 font-semibold group-hover:text-brand-700 dark:group-hover:text-brand-300">{listing.title}</h3>
        <div className="mt-1 flex items-center gap-2">
          <span className="price text-xl">{formatPrice(listing.price)}</span>
          {listing.negotiable && <span className="text-xs text-ink-500 dark:text-ink-400">negotiable</span>}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-ink-500 dark:text-ink-400">
          <span className="chip">{CONDITIONS[listing.condition]}</span>
          {listing.city && <span className="flex items-center gap-0.5"><MapPin className="h-3 w-3" /> {listing.city}</span>}
          <span>· {timeAgo(listing.created_at)}</span>
        </div>
        {showShop && listing.shop && (
          <div className="mt-2 flex items-center gap-1 text-xs font-medium text-brand-700 dark:text-brand-400">
            <Store className="h-3.5 w-3.5 shrink-0" /> <span className="line-clamp-1" dir="auto">{listing.shop.name}</span>
          </div>
        )}
      </div>
    </Link>
  );
}
