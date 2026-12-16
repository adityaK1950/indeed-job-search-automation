import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Play, Square, Clock, CheckCircle, XCircle, AlertTriangle } from "lucide-react";
import { getSearchStatus, startSearch, cancelSearch, resumeSearch, getSessions, getConfigs, getSettings } from "../api";
import { type ToastMessage } from "../hooks/useToast";

function SessionRow({ s }: { s: any }) {
  const statusIcons: Record<string, React.ReactNode> = {
    completed: <CheckCircle size={14} className="text-green-500" />,
    failed:    <XCircle    size={14} className="text-red-500" />,
    partial:   <AlertTriangle size={14} className="text-yellow-500" />,
    running:   <div className="w-3.5 h-3.5 rounded-full border-2 border-brand-500 border-t-transparent animate-spin" />,
    cancelled: <Square size={14} className="text-gray-400" />,
  };
  return (
    <div className="px-4 py-3 flex items-center gap-3 border-b border-gray-100 dark:border-gray-800 last:border-0">
      <div className="shrink-0">{statusIcons[s.status] || statusIcons.cancelled}</div>
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-gray-800 dark:text-gray-200">
          {s.titles_searched}/{s.titles_total} titles · {s.unique_records} unique · {s.duplicate_count} dupes
        </p>
        <p className="text-xs text-gray-500 dark:text-gray-400">
          {new Date(s.started_at).toLocaleString("en-IN")}
          {s.finished_at && ` · finished ${new Date(s.finished_at).toLocaleTimeString("en-IN")}`}
        </p>
      </div>
      {s.report_path && (
        <a
          href={`/api/reports/${encodeURIComponent(s.report_path.split(/[\\/]/).pop() || "")}`}
          target="_blank"
          rel="noopener noreferrer"
          className="text-xs text-brand-600 dark:text-brand-400 hover:underline shrink-0"
        >
          Report ↗
        </a>
      )}
    </div>
  );
}

export default function SearchPage({ addToast }: { addToast: (type: ToastMessage["type"], msg: string) => void }) {
  const qc = useQueryClient();
  const [configSelection, setConfigSelection] = useState("");
  const { data: status } = useQuery({
    queryKey: ["search-status"],
    queryFn: getSearchStatus,
    refetchInterval: 2_000,
  });
  const { data: sessions } = useQuery({
    queryKey: ["sessions"],
    queryFn: () => getSessions(20),
    refetchInterval: 10_000,
  });
  const { data: configs } = useQuery({
    queryKey: ["configs"],
    queryFn: getConfigs,
  });
  const { data: settings } = useQuery({
    queryKey: ["settings"],
    queryFn: getSettings,
  });
  const indeedSearchReady = Boolean(
    settings?.indeed_browser_search_enabled
    && settings?.indeed_written_authorization_confirmed,
  );
  const defaultConfig = configs?.find(c => c.is_default) ?? configs?.[0];
  const selectedConfigId = configs?.some(c => String(c.id) === configSelection)
    ? configSelection
    : String(defaultConfig?.id ?? "");
  const selectedConfig = configs?.find(c => String(c.id) === selectedConfigId);

  const startMut = useMutation({
    mutationFn: () => {
      if (typeof selectedConfig?.id !== "number") {
        throw new Error("Save a search configuration before starting a search.");
      }
      return startSearch({ config_id: selectedConfig.id });
    },
    onSuccess: () => {
      addToast("success", "Search started successfully");
      qc.invalidateQueries({ queryKey: ["search-status"] });
    },
    onError: (err: any) => addToast("error", err?.response?.data?.detail || "Failed to start search"),
  });

  const cancelMut = useMutation({
    mutationFn: cancelSearch,
    onSuccess: () => addToast("info", "Cancellation requested"),
  });
  const resumeMut = useMutation({
    mutationFn: resumeSearch,
    onSuccess: () => addToast("info", "Checking whether verification is complete"),
    onError: (err: any) => addToast("error", err?.response?.data?.detail || "Could not resume search"),
  });

  const isRunning = status?.running;
  const isPausedForVerification = status?.status === "paused_verification";
  const isCheckingVerification = status?.status === "checking_verification";
  const pct = status && status.total_titles > 0
    ? Math.round((status.current_index / status.total_titles) * 100)
    : 0;

  return (
    <div className="max-w-3xl space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-gray-900 dark:text-white">Search</h1>
      </div>

      {/* Control card */}
      <div className="card p-5 space-y-5">
        {!indeedSearchReady && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
            <p className="font-semibold">Indeed search is currently blocked.</p>
            <p className="mt-1">
              Configure both access switches only if you have written authorization from Indeed.
              A manual login is not permission.
            </p>
            <Link
              to="/config"
              className="mt-2 inline-flex text-xs font-medium text-brand-700 underline dark:text-brand-300"
            >
              Read the authorization guidance in Configure
            </Link>
          </div>
        )}
        <div className="flex items-center gap-3">
          <div className={`w-3 h-3 rounded-full ${isRunning ? "bg-green-500 animate-pulse" : "bg-gray-300 dark:bg-gray-600"}`} />
          <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
            {isPausedForVerification
              ? "Paused: manual verification required"
              : isCheckingVerification
                ? "Checking verification…"
                : isRunning
                  ? `Searching: "${status?.current_title}"`
                  : "Ready"}
          </span>
          <span className="text-xs text-gray-400 dark:text-gray-500 ml-auto">
            {status?.status || "idle"}
          </span>
        </div>

        <div>
          <label className="label" htmlFor="search-config">Search configuration</label>
          <select
            id="search-config"
            className="select"
            value={selectedConfigId}
            onChange={event => setConfigSelection(event.target.value)}
            disabled={!configs?.length}
          >
            {!configs?.length && <option value="">No saved configurations</option>}
            {configs?.map(config => (
              <option key={config.id} value={String(config.id)}>
                {config.name} ({config.selected_titles.length} titles)
              </option>
            ))}
          </select>
          {!configs?.length && (
            <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
              Save a search configuration on the Configure page before starting.
            </p>
          )}
        </div>

        {/* Progress bar */}
        <div>
          <div className="flex justify-between text-xs text-gray-500 dark:text-gray-400 mb-1.5">
            <span>{isRunning ? `Title ${status.current_index} of ${status.total_titles}` : "No search running"}</span>
            <span>{pct}%</span>
          </div>
          <div className="h-2 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden">
            <div
              className="h-full bg-brand-500 rounded-full transition-all duration-500"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>

        {/* Stats row */}
        {isRunning && (
          <div className="grid grid-cols-3 gap-3 text-center">
            {[
              { label: "Jobs Found",  value: status.found },
              { label: "Duplicates",  value: status.duplicates },
              { label: "Elapsed",     value: `${status.elapsed_seconds}s` },
            ].map(({ label, value }) => (
              <div key={label} className="bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                <p className="text-xs text-gray-500 dark:text-gray-400">{label}</p>
                <p className="text-lg font-semibold text-gray-900 dark:text-white mt-0.5">{value}</p>
              </div>
            ))}
          </div>
        )}

        {status?.error && (
          <div className={`text-sm rounded-lg px-3 py-2 ${
            isPausedForVerification || isCheckingVerification
              ? "text-amber-900 dark:text-amber-100 bg-amber-50 dark:bg-amber-900/20"
              : "text-red-600 dark:text-red-400 bg-red-50 dark:bg-red-900/20"
          }`}>
            {status.error}
          </div>
        )}

        {/* Actions */}
        <div className="flex gap-3">
          <button
            className="btn-primary flex-1"
            onClick={() => startMut.mutate()}
            disabled={
              isRunning
              || startMut.isPending
              || !selectedConfig
              || selectedConfig.selected_titles.length === 0
              || !indeedSearchReady
            }
          >
            <Play size={15} />
            {startMut.isPending
              ? "Starting…"
              : `Start Search (${selectedConfig?.selected_titles.length ?? 0} titles)`}
          </button>
          {isPausedForVerification && (
            <button
              className="btn-primary flex-1"
              onClick={() => resumeMut.mutate()}
              disabled={resumeMut.isPending}
            >
              <CheckCircle size={15} />
              {resumeMut.isPending ? "Checking…" : "I've completed verification — Resume"}
            </button>
          )}
          {isRunning && (
            <button className="btn-danger" onClick={() => cancelMut.mutate()}>
              <Square size={15} />
              Cancel
            </button>
          )}
        </div>

        <p className="text-xs text-gray-400 dark:text-gray-500">
          Search uses the selected configuration and its saved filters.
        </p>
      </div>

      {/* Session history */}
      <div className="card">
        <div className="px-4 py-3 border-b border-gray-200 dark:border-gray-800">
          <h2 className="text-sm font-medium text-gray-900 dark:text-white flex items-center gap-2">
            <Clock size={15} /> History
          </h2>
        </div>
        {!sessions?.length ? (
          <div className="p-8 text-center text-sm text-gray-400 dark:text-gray-600">No search history</div>
        ) : (
          sessions.map(s => <SessionRow key={s.id} s={s} />)
        )}
      </div>
    </div>
  );
}
