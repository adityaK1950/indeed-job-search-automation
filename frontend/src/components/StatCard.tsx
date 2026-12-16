import clsx from "clsx";
import { type LucideIcon } from "lucide-react";

interface StatCardProps {
  label: string;
  value: number | string;
  icon: LucideIcon;
  color?: string;
  sub?: string;
}

export default function StatCard({ label, value, icon: Icon, color = "brand", sub }: StatCardProps) {
  const colors: Record<string, string> = {
    brand:  "bg-brand-50 dark:bg-brand-900/20 text-brand-600 dark:text-brand-400",
    green:  "bg-green-50 dark:bg-green-900/20 text-green-600 dark:text-green-400",
    yellow: "bg-yellow-50 dark:bg-yellow-900/20 text-yellow-600 dark:text-yellow-400",
    red:    "bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400",
    gray:   "bg-gray-50 dark:bg-gray-800 text-gray-600 dark:text-gray-400",
    purple: "bg-purple-50 dark:bg-purple-900/20 text-purple-600 dark:text-purple-400",
  };
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-gray-500 dark:text-gray-400 uppercase tracking-wide mb-1">
            {label}
          </p>
          <p className="text-2xl font-bold text-gray-900 dark:text-white">{value}</p>
          {sub && <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">{sub}</p>}
        </div>
        <div className={clsx("w-10 h-10 rounded-lg flex items-center justify-center", colors[color] || colors.brand)}>
          <Icon size={20} />
        </div>
      </div>
    </div>
  );
}
