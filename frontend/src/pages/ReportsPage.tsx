import { useQuery } from "@tanstack/react-query";
import { FileText, ExternalLink } from "lucide-react";
import { getReports } from "../api";

export default function ReportsPage() {
  const { data: reports, isLoading } = useQuery({ queryKey: ["reports"], queryFn: getReports });

  return (
    <div className="max-w-3xl space-y-5">
      <h1 className="text-xl font-semibold text-gray-900 dark:text-white">Reports</h1>

      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="p-10 text-center text-gray-400">Loading…</div>
        ) : !reports?.length ? (
          <div className="p-10 text-center">
            <FileText size={28} className="mx-auto mb-2 text-gray-300 dark:text-gray-700" />
            <p className="text-sm text-gray-400 dark:text-gray-600">No reports yet. Run a search to generate one.</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-100 dark:divide-gray-800">
            {reports.map(r => (
              <div key={r.filename} className="px-5 py-4 flex items-center gap-4 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors">
                <FileText size={18} className="text-gray-400 dark:text-gray-500 shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 dark:text-gray-200 truncate">{r.filename}</p>
                  <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
                    {new Date(r.created_at).toLocaleString("en-IN")} · {r.size_kb} KB
                  </p>
                </div>
                <a
                  href={`/api/reports/${encodeURIComponent(r.filename)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="btn-secondary text-xs"
                >
                  <ExternalLink size={13} /> Open
                </a>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
