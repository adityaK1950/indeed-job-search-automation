import { useQuery } from "@tanstack/react-query";
import { Briefcase, TrendingUp, Copy, Bookmark, Play, Clock } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { getDashboard, getSessions, getSearchStatus, getConfigs } from "../api";
import StatCard from "../components/StatCard";

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    completed: "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400",
    partial:   "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400",
    running:   "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400",
    failed:    "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400",
    cancelled: "bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-400",
  };
  return (
    <span className={`badge ${styles[status] || styles.cancelled}`}>
      {status}
    </span>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { data: stats, isLoading: statsLoading } = useQuery({ queryKey: ["dashboard"], queryFn: getDashboard, refetchInterval: 10_000 });
  const { data: sessions } = useQuery({ queryKey: ["sessions"], queryFn: () => getSessions(5), refetchInterval: 15_000 });
  const { data: searchStatus } = useQuery({ queryKey: ["search-status"], queryFn: getSearchStatus, refetchInterval: 2_000 });
  const { data: configs } = useQuery({ queryKey: ["configs"], queryFn: getConfigs });

  const isRunning = searchStatus?.running;
  const hasSavedConfig = Boolean(configs?.some(config => config.selected_titles.length > 0));

  if (statsLoading) {
    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
          {Array(5).fill(0).map((_, i) => (
            <div key={i} className="card p-5 animate-pulse">
              <div className="h-4 bg-gray-200 dark:bg-gray-700 rounded w-20 mb-3" />
              <div className="h-7 bg-gray-200 dark:bg-gray-700 rounded w-12" />
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-6xl">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-gray-900 dark:text-white">Dashboard</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
            {stats?.last_session
              ? `Last search: ${new Date(stats.last_session.started_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`
              : "No searches yet"}
          </p>
        </div>
        <button
          className="btn-primary"
          onClick={() => navigate(hasSavedConfig ? "/search" : "/config")}
          disabled={isRunning}
        >
          <Play size={15} />
          {isRunning ? "Search Running…" : hasSavedConfig ? "Set Up Search" : "Configure Search"}
        </button>
      </div>

      {/* Running banner */}
      {isRunning && searchStatus && (
        <div className="card p-4 border-brand-200 dark:border-brand-800 bg-brand-50 dark:bg-brand-900/20">
          <div className="flex items-center gap-3">
            <div className="w-2.5 h-2.5 rounded-full bg-brand-500 animate-pulse" />
            <div className="flex-1">
              <p className="text-sm font-medium text-brand-800 dark:text-brand-300">
                Searching "{searchStatus.current_title}" ({searchStatus.current_index}/{searchStatus.total_titles})
              </p>
              <div className="mt-2 h-1.5 bg-brand-200 dark:bg-brand-800 rounded-full overflow-hidden">
                <div
                  className="h-full bg-brand-500 rounded-full transition-all duration-500"
                  style={{ width: `${searchStatus.total_titles ? (searchStatus.current_index / searchStatus.total_titles) * 100 : 0}%` }}
                />
              </div>
            </div>
            <div className="text-right text-xs text-brand-700 dark:text-brand-400">
              <div>{searchStatus.found} found</div>
              <div>{searchStatus.duplicates} dupes</div>
            </div>
          </div>
        </div>
      )}

      {/* Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <StatCard label="Total Jobs"   value={stats?.total_jobs ?? 0}  icon={Briefcase} color="brand"  />
        <StatCard label="New Jobs"     value={stats?.new_jobs ?? 0}    icon={TrendingUp} color="green" />
        <StatCard label="Applied"      value={stats?.applied ?? 0}     icon={Bookmark}  color="purple" />
        <StatCard label="Saved"        value={stats?.saved ?? 0}       icon={Bookmark}  color="yellow" />
        <StatCard label="Duplicates"   value={stats?.duplicates ?? 0}  icon={Copy}      color="gray"   />
      </div>

      {/* Recent sessions */}
      <div className="card">
        <div className="px-5 py-4 border-b border-gray-200 dark:border-gray-800 flex items-center justify-between">
          <h2 className="font-medium text-gray-900 dark:text-white text-sm">Recent Searches</h2>
          <button onClick={() => navigate("/search")} className="text-xs text-brand-600 dark:text-brand-400 hover:underline">
            View all →
          </button>
        </div>
        {!sessions?.length ? (
          <div className="p-10 text-center text-gray-400 dark:text-gray-600">
            <Clock size={28} className="mx-auto mb-2 opacity-50" />
            <p className="text-sm">No search history yet</p>
          </div>
        ) : (
          <div className="divide-y divide-gray-100 dark:divide-gray-800">
            {sessions.map(s => (
              <div key={s.id} className="px-5 py-3 flex items-center gap-4 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <StatusBadge status={s.status} />
                    <span className="text-xs text-gray-500 dark:text-gray-400">
                      {new Date(s.started_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
                    </span>
                  </div>
                  <p className="text-sm text-gray-700 dark:text-gray-300 mt-0.5">
                    {s.titles_succeeded}/{s.titles_total} titles · {s.unique_records} unique jobs
                  </p>
                </div>
                {s.report_path && (
                  <a
                    href={`/api/reports/${s.report_path.split(/[\\/]/).pop()}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn-secondary text-xs"
                  >
                    View Report
                  </a>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
