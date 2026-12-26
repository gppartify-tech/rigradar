import { Link } from "react-router";
import { MapPin, Package } from "lucide-react";
import { ShopLogo } from "./ui";

export function ShopCard({ shop }) {
  return (
    <Link to={`/shops/${shop.slug}`} className="card group flex flex-col overflow-hidden card-link">
      {shop.cover_url ? (
        <img src={shop.cover_url} alt="" loading="lazy" className="h-28 w-full object-cover" />
      ) : (
        <div className="h-28 shop-cover" />
      )}
      <div className="flex flex-1 flex-col px-5 pb-5">
        <ShopLogo shop={shop} size="h-16 w-16" className="-mt-8 border-4 border-white text-xl dark:border-ink-900" />
        <h2 className="mt-2 line-clamp-1 text-lg font-bold group-hover:text-brand-700 dark:group-hover:text-brand-300" dir="auto">{shop.name}</h2>
        <p className="mt-1 line-clamp-2 flex-1 text-sm text-ink-500 dark:text-ink-400" dir="auto">{shop.description || `Run by ${shop.owner.display_name}`}</p>
        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          <span className="chip"><Package className="h-3 w-3" /> {shop.item_count} item{shop.item_count === 1 ? "" : "s"} for sale</span>
          {shop.city && <span className="chip"><MapPin className="h-3 w-3" /> {shop.city}</span>}
        </div>
      </div>
    </Link>
  );
}
