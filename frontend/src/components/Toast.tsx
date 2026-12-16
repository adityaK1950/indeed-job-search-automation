import { X, CheckCircle, AlertCircle, Info } from "lucide-react";
import clsx from "clsx";
import type { ToastMessage } from "../hooks/useToast";

const ICONS = { success: CheckCircle, error: AlertCircle, info: Info };
const STYLES = {
  success: "bg-green-50 dark:bg-green-900/30 border-green-200 dark:border-green-800 text-green-800 dark:text-green-300",
  error:   "bg-red-50 dark:bg-red-900/30 border-red-200 dark:border-red-800 text-red-800 dark:text-red-300",
  info:    "bg-blue-50 dark:bg-blue-900/30 border-blue-200 dark:border-blue-800 text-blue-800 dark:text-blue-300",
};

export default function Toast({ toast, onDismiss }: { toast: ToastMessage; onDismiss: (id: string) => void }) {
  const Icon = ICONS[toast.type];
  return (
    <div className={clsx("flex items-start gap-3 px-4 py-3 rounded-lg border shadow-lg max-w-sm text-sm animate-in slide-in-from-right", STYLES[toast.type])}>
      <Icon size={16} className="mt-0.5 shrink-0" />
      <span className="flex-1">{toast.message}</span>
      <button onClick={() => onDismiss(toast.id)} className="shrink-0 opacity-70 hover:opacity-100">
        <X size={14} />
      </button>
    </div>
  );
}
