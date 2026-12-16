import axios from "axios";

export const api = axios.create();

// Types
export interface Browser {
  name: string;
  browser_id: string;
  executable: string;
  user_data_dir: string | null;
  detection_method: string;
  is_default: boolean;
  playwright_engine: string;
  supports_persistent_context: boolean;
}

export interface AppSettings {
  browser_id: string;
  browser_headless: boolean;
  indeed_browser_search_enabled: boolean;
  indeed_written_authorization_confirmed: boolean;
  indeed_url: string;
  results_per_search: number;
  request_delay_seconds: number;
  login_wait_seconds: number;
  inter_title_pause_every: number;
  inter_title_long_pause: number;
  output_dir: string;
  report_title: string;
  open_report_after_run: boolean;
}

export interface SearchConfig {
  id?: number;
  name: string;
  is_default: boolean;
  selected_titles: string[];
  experience_level: string;
  job_type: string;
  work_mode: string;
  date_posted: string;
  job_location: string;
  results_per_search: number;
}

export interface SearchSession {
  id: number;
  config_id: number | null;
  started_at: string;
  finished_at: string | null;
  status: string;
  titles_total: number;
  titles_searched: number;
  titles_succeeded: number;
  titles_blocked: number;
  raw_records: number;
  unique_records: number;
  duplicate_count: number;
  report_path: string | null;
  error_message: string | null;
  provider: string;
}

export interface Job {
  id: number;
  session_id: number;
  job_id: string | null;
  fingerprint: string;
  job_url: string | null;
  title: string | null;
  company: string | null;
  location: string | null;
  description: string | null;
  salary: string | null;
  job_type: string | null;
  work_mode: string | null;
  experience_level: string | null;
  date_posted: string | null;
  date_found: string;
  search_keyword: string | null;
  source: string;
  application_status: string;
  is_duplicate: boolean;
}

export interface SearchStatus {
  running: boolean;
  session_id: number | null;
  current_title: string;
  current_index: number;
  total_titles: number;
  found: number;
  duplicates: number;
  status: string;
  error: string | null;
  elapsed_seconds: number;
  verification_required: boolean;
}

export interface DashboardStats {
  total_jobs: number;
  new_jobs: number;
  applied: number;
  saved: number;
  duplicates: number;
  last_session: SearchSession | null;
}

export interface Report {
  filename: string;
  path: string;
  size_kb: number;
  created_at: string;
}

// API functions
export const getBrowsers       = () => api.get<{ browsers: Browser[] }>("/api/browsers").then(r => r.data.browsers);
export const getSettings       = () => api.get<AppSettings>("/api/settings").then(r => r.data);
export const updateSettings    = (s: Partial<AppSettings>) => api.put<AppSettings>("/api/settings", s).then(r => r.data);
export const getTitles         = () => api.get<{ groups: Record<string, string[]>; all: string[]; total: number }>("/api/titles").then(r => r.data);
export const getConfigs        = () => api.get<{ configs: SearchConfig[] }>("/api/configs").then(r => r.data.configs);
export const saveConfig        = (c: Omit<SearchConfig, "id">) => api.post<{ id: number; name: string }>("/api/configs", c).then(r => r.data);
export const deleteConfig      = (id: number) => api.delete(`/api/configs/${id}`);
export const getSessions       = (limit = 20) => api.get<{ sessions: SearchSession[] }>("/api/sessions", { params: { limit } }).then(r => r.data.sessions);
export const getSession        = (id: number) => api.get<SearchSession & { errors: any[] }>(`/api/sessions/${id}`).then(r => r.data);
export const getSearchStatus   = () => api.get<SearchStatus>("/api/search/status").then(r => r.data);
export const startSearch       = (body: { config_id?: number; titles?: string[] }) => api.post<{ session_id: number }>("/api/search/start", body).then(r => r.data);
export const cancelSearch      = () => api.post("/api/search/cancel");
export const resumeSearch      = () => api.post("/api/search/resume");
export const getJobs           = (params?: { session_id?: number; keyword?: string; status?: string; limit?: number; offset?: number }) =>
  api.get<{ jobs: Job[]; total: number }>("/api/jobs", { params }).then(r => r.data);
export const updateJobStatus   = (id: number, status: string) => api.patch(`/api/jobs/${id}/status`, { status });
export const getDashboard      = () => api.get<DashboardStats>("/api/dashboard").then(r => r.data);
export const getReports        = () => api.get<{ reports: Report[] }>("/api/reports").then(r => r.data.reports);

export const APPLICATION_STATUSES = ["Not Applied", "Saved", "Applied", "Interview", "Rejected", "Offer"];

export const STATUS_COLORS: Record<string, string> = {
  "Not Applied": "bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300",
  "Saved":       "bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300",
  "Applied":     "bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300",
  "Interview":   "bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-300",
  "Rejected":    "bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300",
  "Offer":       "bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-300",
};
