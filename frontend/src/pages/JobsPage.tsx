import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Search, ExternalLink, ChevronLeft, ChevronRight } from "lucide-react";
import { getJobs, updateJobStatus, APPLICATION_STATUSES, STATUS_COLORS, type Job } from "../api";

const PAGE_SIZE = 50;

export default function JobsPage() {
  const qc = useQueryClient();
  const [keyword, setKeyword]   = useState("");
  const [status,  setStatus]    = useState("");
  const [offset,  setOffset]    = useState(0);

  const { data, isLoading } = useQuery({
    queryKey: ["jobs", keyword, status, offset],
    queryFn: () => getJobs({ keyword: keyword || undefined, status: status || undefined, limit: PAGE_SIZE, offset }),
  });

  const statusMut = useMutation({
    mutationFn: ({ id, s }: { id: number; s: string }) => updateJobStatus(id, s),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["jobs"] }),
  });

  const jobs = data?.jobs ?? [];
  const total = data?.total ?? 0;
  const totalPages = Math.ceil(total / PAGE_SIZE);
  const currentPage = Math.floor(offset / PAGE_SIZE) + 1;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold text-gray-900 dark:text-white">
          Jobs <span className="text-base font-normal text-gray-400 dark:text-gray-500">({total})</span>
        </h1>
      </div>

      {/* Filters */}
      <div className="card p-4 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-48">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
          <input
            type="text"
            placeholder="Search title, company, location…"
            value={keyword}
            onChange={e => { setKeyword(e.target.value); setOffset(0); }}
            className="input pl-9"
          />
        </div>
        <select
          value={status}
          onChange={e => { setStatus(e.target.value); setOffset(0); }}
          className="select w-44"
        >
          <option value="">All Statuses</option>
          {APPLICATION_STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      {/* Table */}
      <div className="card overflow-hidden">
        {isLoading ? (
          <div className="p-10 text-center text-gray-400">Loading…</div>
        ) : !jobs.length ? (
          <div className="p-10 text-center text-gray-400 dark:text-gray-600 text-sm">
            No jobs found
            {(keyword || status) && (
              <button
                onClick={() => { setKeyword(""); setStatus(""); setOffset(0); }}
                className="block mx-auto mt-2 text-brand-600 dark:text-brand-400 hover:underline"
              >
                Clear filters
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-gray-200 dark:border-gray-700">
                <tr>
                  {["Title", "Company", "Location", "Keyword", "Posted", "Status", ""].map(h => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-medium text-gray-500 dark:text-gray-400 uppercase tracking-wide whitespace-nowrap">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                {jobs.map((job: Job) => (
                  <tr key={job.id} className="hover:bg-gray-50 dark:hover:bg-gray-800/40 transition-colors">
                    <td className="px-4 py-3 font-medium text-gray-900 dark:text-white max-w-xs truncate">
                      {job.title || "—"}
                    </td>
                    <td className="px-4 py-3 text-gray-600 dark:text-gray-300 max-w-[160px] truncate">
                      {job.company || "—"}
                    </td>
                    <td className="px-4 py-3 text-gray-500 dark:text-gray-400 max-w-[160px] truncate">
                      {job.location || "—"}
                    </td>
                    <td className="px-4 py-3 text-gray-500 dark:text-gray-400 whitespace-nowrap">
                      {job.search_keyword || "—"}
                    </td>
                    <td className="px-4 py-3 text-gray-500 dark:text-gray-400 whitespace-nowrap">
                      {job.date_posted || "—"}
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={job.application_status}
                        onChange={e => statusMut.mutate({ id: job.id, s: e.target.value })}
                        className={`text-xs rounded-full px-2.5 py-1 border-0 font-medium cursor-pointer focus:ring-1 focus:ring-brand-500 ${STATUS_COLORS[job.application_status] || STATUS_COLORS["Not Applied"]}`}
                      >
                        {APPLICATION_STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
                      </select>
                    </td>
                    <td className="px-4 py-3">
                      {job.job_url && (
                        <a href={job.job_url} target="_blank" rel="noopener noreferrer"
                           className="text-brand-600 dark:text-brand-400 hover:text-brand-700 dark:hover:text-brand-300">
                          <ExternalLink size={15} />
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between text-sm text-gray-500 dark:text-gray-400">
          <span>Page {currentPage} of {totalPages} · {total} jobs</span>
          <div className="flex gap-2">
            <button
              onClick={() => setOffset(o => Math.max(0, o - PAGE_SIZE))}
              disabled={currentPage === 1}
              className="btn-secondary px-3 py-1.5"
            >
              <ChevronLeft size={15} />
            </button>
            <button
              onClick={() => setOffset(o => o + PAGE_SIZE)}
              disabled={currentPage === totalPages}
              className="btn-secondary px-3 py-1.5"
            >
              <ChevronRight size={15} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
