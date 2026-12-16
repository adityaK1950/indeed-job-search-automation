import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Save, Plus, Trash2, Monitor, ShieldAlert, ExternalLink } from "lucide-react";
import {
  getSettings, updateSettings, getTitles, getConfigs,
  saveConfig, deleteConfig, getBrowsers,
  type AppSettings, type SearchConfig,
} from "../api";
import { type ToastMessage } from "../hooks/useToast";

const EXP_LEVELS = ["", "entry_level", "mid_level", "senior_level"];
const JOB_TYPES  = ["", "fulltime", "parttime", "contract", "temporary", "internship"];
const WORK_MODES = ["", "remote", "hybrid", "onsite"];
const DATE_OPTS  = ["", "today", "3days", "week", "month"];
const LOCATIONS  = ["", "India", "Pune", "Mumbai", "Bengaluru", "Hyderabad", "Chennai", "Delhi"];

export default function ConfigPage({
  addToast,
}: {
  addToast: (type: ToastMessage["type"], msg: string) => void;
}) {
  const qc = useQueryClient();
  const { data: settings }   = useQuery({ queryKey: ["settings"],  queryFn: getSettings });
  const { data: titlesData } = useQuery({ queryKey: ["titles"],    queryFn: getTitles });
  const { data: configs }    = useQuery({ queryKey: ["configs"],   queryFn: getConfigs });
  const { data: browsers }   = useQuery({ queryKey: ["browsers"],  queryFn: getBrowsers });

  const [settingsDraft, setSettingsDraft] = useState<Partial<AppSettings>>({});
  const bSettings = { ...(settings ?? {}), ...settingsDraft };

  const settingsMut = useMutation({
    mutationFn: updateSettings,
    onSuccess: savedSettings => {
      setSettingsDraft(savedSettings);
      qc.setQueryData(["settings"], savedSettings);
      addToast("success", "Settings saved");
    },
    onError:   () => addToast("error", "Failed to save settings"),
  });
  const providerSettingsMut = useMutation({
    mutationFn: updateSettings,
    onSuccess: savedSettings => {
      setSettingsDraft(savedSettings);
      qc.setQueryData(["settings"], savedSettings);
      addToast("success", "Indeed access settings saved");
    },
    onError: () => {
      addToast("error", "Could not save Indeed access settings");
      if (settings) setSettingsDraft(settings);
    },
  });

  const updateProviderSetting = (
    field: "indeed_browser_search_enabled" | "indeed_written_authorization_confirmed",
    enabled: boolean,
  ) => {
    if (field === "indeed_written_authorization_confirmed" && !enabled) {
      providerSettingsMut.mutate({
        indeed_written_authorization_confirmed: false,
        indeed_browser_search_enabled: false,
      });
      return;
    }
    providerSettingsMut.mutate({ [field]: enabled });
  };

  const [cfgName,       setCfgName]      = useState("My Search");
  const [selTitles,     setSelTitles]    = useState<string[]>([]);
  const [expLevel,      setExpLevel]     = useState("");
  const [jobType,       setJobType]      = useState("");
  const [workMode,      setWorkMode]     = useState("");
  const [datePosted,    setDatePosted]   = useState("");
  const [location,      setLocation]     = useState("");
  const [maxResults,    setMaxResults]   = useState(30);
  const [customTitle,   setCustomTitle]  = useState("");
  const [customTitles,  setCustomTitles] = useState<string[]>([]);

  const cfgMut = useMutation({
    mutationFn: (c: Omit<SearchConfig, "id">) => saveConfig(c),
    onSuccess: () => { addToast("success", "Config saved"); qc.invalidateQueries({ queryKey: ["configs"] }); },
    onError:   () => addToast("error", "Failed to save config"),
  });

  const delCfgMut = useMutation({
    mutationFn: deleteConfig,
    onSuccess: () => { addToast("info", "Config deleted"); qc.invalidateQueries({ queryKey: ["configs"] }); },
    onError: (err: any) => addToast("error", err?.response?.data?.detail || "Failed to delete config"),
  });

  const allTitles = [...(titlesData?.all ?? []), ...customTitles];
  const groups = titlesData?.groups ?? {};

  const toggleTitle = (t: string) =>
    setSelTitles(ts => ts.includes(t) ? ts.filter(x => x !== t) : [...ts, t]);

  const selectGroup = (titles: string[]) =>
    setSelTitles(ts => [...new Set([...ts, ...titles])]);

  const deselectGroup = (titles: string[]) => {
    const s = new Set(titles);
    setSelTitles(ts => ts.filter(t => !s.has(t)));
  };

  const addCustomTitle = () => {
    const t = customTitle.trim();
    if (t && !allTitles.includes(t)) {
      setCustomTitles(ts => [...ts, t]);
      setSelTitles(ts => [...ts, t]);
    }
    setCustomTitle("");
  };

  const loadConfig = (c: SearchConfig) => {
    setCfgName(c.name);
    setSelTitles(c.selected_titles);
    setExpLevel(c.experience_level);
    setJobType(c.job_type);
    setWorkMode(c.work_mode);
    setDatePosted(c.date_posted);
    setLocation(c.job_location);
    setMaxResults(c.results_per_search);
  };

  return (
    <div className="max-w-4xl space-y-6">
      <h1 className="text-xl font-semibold text-gray-900 dark:text-white">Configure</h1>

      {/* Indeed provider access */}
      <section className="card p-5 space-y-4">
        <h2 className="font-medium text-sm text-gray-900 dark:text-white flex items-center gap-2">
          <ShieldAlert size={16} /> Indeed browser search access
        </h2>
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
          <p className="font-semibold">Important: a login is not permission for automated collection.</p>
          <p className="mt-1">
            Turn these on only after Indeed has given you written authorization that specifically
            covers automated job-listing collection by a browser automation tool, for your intended
            region and use. This app cannot verify permission for you.
          </p>
          <p className="mt-2">
            To request it, use Indeed&apos;s official website and contact/business/partner channels.
            Ask for explicit written approval and keep their response. If you do not have that
            approval, leave both switches off and use an approved provider or import jobs manually.
          </p>
        </div>

        <div className="space-y-3">
          <div className="flex items-center justify-between gap-4 rounded-lg border border-gray-200 p-4 dark:border-gray-700">
            <div>
              <p className="text-sm font-medium text-gray-900 dark:text-gray-100">Enable Indeed browser search</p>
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                Allows this app to start the Indeed browser search workflow. It remains blocked until
                written authorization is also confirmed.
              </p>
            </div>
            <button
              type="button"
              role="switch"
              aria-label="Enable Indeed browser search"
              aria-checked={Boolean(bSettings.indeed_browser_search_enabled)}
              disabled={!settings || providerSettingsMut.isPending}
              onClick={() => updateProviderSetting(
                "indeed_browser_search_enabled",
                !bSettings.indeed_browser_search_enabled,
              )}
              className={`relative inline-flex h-6 w-11 shrink-0 rounded-full transition-colors focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2 ${
                bSettings.indeed_browser_search_enabled ? "bg-brand-600" : "bg-gray-300 dark:bg-gray-600"
              } disabled:cursor-not-allowed disabled:opacity-50`}
            >
              <span className={`inline-block h-5 w-5 translate-y-0.5 rounded-full bg-white shadow transition-transform ${
                bSettings.indeed_browser_search_enabled ? "translate-x-5" : "translate-x-0.5"
              }`} />
            </button>
          </div>

          <div className="flex items-center justify-between gap-4 rounded-lg border border-gray-200 p-4 dark:border-gray-700">
            <div>
              <p className="text-sm font-medium text-gray-900 dark:text-gray-100">I have written authorization from Indeed</p>
              <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
                This is your confirmation, not a verification by the app. Switching it off also disables Indeed browser search.
              </p>
            </div>
            <button
              type="button"
              role="switch"
              aria-label="I have written authorization from Indeed"
              aria-checked={Boolean(bSettings.indeed_written_authorization_confirmed)}
              disabled={!settings || providerSettingsMut.isPending}
              onClick={() => updateProviderSetting(
                "indeed_written_authorization_confirmed",
                !bSettings.indeed_written_authorization_confirmed,
              )}
              className={`relative inline-flex h-6 w-11 shrink-0 rounded-full transition-colors focus:outline-none focus:ring-2 focus:ring-brand-500 focus:ring-offset-2 ${
                bSettings.indeed_written_authorization_confirmed ? "bg-brand-600" : "bg-gray-300 dark:bg-gray-600"
              } disabled:cursor-not-allowed disabled:opacity-50`}
            >
              <span className={`inline-block h-5 w-5 translate-y-0.5 rounded-full bg-white shadow transition-transform ${
                bSettings.indeed_written_authorization_confirmed ? "translate-x-5" : "translate-x-0.5"
              }`} />
            </button>
          </div>
        </div>

        {providerSettingsMut.isPending && (
          <p role="status" className="text-xs text-gray-500 dark:text-gray-400">Saving access settings…</p>
        )}
        {bSettings.indeed_browser_search_enabled && bSettings.indeed_written_authorization_confirmed ? (
          <p role="status" className="text-sm text-amber-700 dark:text-amber-300">
            Both switches are on. The app relies on your confirmation and does not validate Indeed&apos;s permission.
          </p>
        ) : (
          <p role="status" className="text-sm text-gray-600 dark:text-gray-400">
            Indeed search is blocked until both switches are on.
          </p>
        )}
        <a
          href="https://www.indeed.com/"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-xs text-brand-600 hover:underline dark:text-brand-400"
        >
          Open Indeed&apos;s official website to find its contact channels <ExternalLink size={12} />
        </a>
      </section>

      {/* Browser settings */}
      <section className="card p-5 space-y-4">
        <h2 className="font-medium text-sm text-gray-900 dark:text-white flex items-center gap-2">
          <Monitor size={16} /> Browser &amp; Rate Limiting
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Browser</label>
            <select
              className="select"
              value={bSettings.browser_id ?? ""}
              onChange={e => setSettingsDraft(s => ({ ...s, browser_id: e.target.value }))}
              disabled={!browsers?.length}
            >
              {!browsers?.length && <option value="">No supported browser detected</option>}
              {browsers?.map(b => (
                <option key={b.browser_id} value={b.browser_id}>
                  {b.name}{b.is_default ? " (system default)" : ""}
                </option>
              )) ?? <option value="brave">Brave</option>}
            </select>
            <p className="text-xs text-gray-400 mt-1 truncate">
              {browsers?.find(b => b.browser_id === (bSettings.browser_id ?? "brave"))?.executable ?? "Auto-detected"}
            </p>
            {bSettings.browser_id === "brave" && (
              <div
                role="note"
                className="mt-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200"
              >
                <p className="font-medium">Connect to an existing Brave session</p>
                <p className="mt-1">
                  Close all Brave windows, then start Brave from PowerShell with
                  the local debugging port below. Open Indeed manually in that
                  window before starting a search. A normally started Brave
                  session cannot be attached, and the app will not open a
                  fallback browser.
                </p>
                <code className="mt-2 block overflow-x-auto rounded bg-white/70 p-2 dark:bg-black/20">
                  $brave = "$env:LOCALAPPDATA\BraveSoftware\Brave-Browser\Application\brave.exe"
                  <br />
                  if (-not (Test-Path $brave)) {"{"}
                  <br />
                  &nbsp;&nbsp;$brave =
                  "$env:ProgramFiles\BraveSoftware\Brave-Browser\Application\brave.exe"
                  <br />
                  {"}"}
                  <br />
                  &amp; $brave --remote-debugging-address=127.0.0.1
                  --remote-debugging-port=9222
                </code>
                <p className="mt-2">
                  Remote debugging gives local software control of this browser.
                  Close Brave when finished; never copy cookies or disable
                  browser protections to work around an unsupported profile.
                </p>
              </div>
            )}
          </div>

          <div>
            <label className="label">Indeed URL</label>
            <input className="input" value={bSettings.indeed_url ?? ""} onChange={e => setSettingsDraft(s => ({ ...s, indeed_url: e.target.value }))} />
          </div>

          <div>
            <label className="label">Results per title</label>
            <input type="number" min={1} max={100} className="input"
              value={bSettings.results_per_search ?? 30}
              onChange={e => setSettingsDraft(s => ({ ...s, results_per_search: +e.target.value }))} />
          </div>

          <div>
            <label className="label">Page delay (seconds)</label>
            <input type="number" min={0.5} step={0.5} className="input"
              value={bSettings.request_delay_seconds ?? 4}
              onChange={e => setSettingsDraft(s => ({ ...s, request_delay_seconds: +e.target.value }))} />
          </div>

          <div>
            <label className="label">Pause every N titles</label>
            <input type="number" min={1} max={25} className="input"
              value={bSettings.inter_title_pause_every ?? 5}
              onChange={e => setSettingsDraft(s => ({ ...s, inter_title_pause_every: +e.target.value }))} />
          </div>

          <div>
            <label className="label">Long pause duration (s)</label>
            <input type="number" min={5} max={120} className="input"
              value={bSettings.inter_title_long_pause ?? 20}
              onChange={e => setSettingsDraft(s => ({ ...s, inter_title_long_pause: +e.target.value }))} />
          </div>
        </div>

        <button
          className="btn-primary"
          onClick={() => settingsMut.mutate(bSettings)}
          disabled={settingsMut.isPending}
        >
          <Save size={15} />
          {settingsMut.isPending ? "Saving…" : "Save Browser Settings"}
        </button>
      </section>

      {/* Search config */}
      <section className="card p-5 space-y-5">
        <div className="flex items-center justify-between">
          <h2 className="font-medium text-sm text-gray-900 dark:text-white">Search Configuration</h2>
          <span className="text-xs text-gray-400">{selTitles.length} titles selected</span>
        </div>

        {/* Saved configs */}
        {configs && configs.length > 0 && (
          <div className="space-y-1.5">
            <p className="label">Saved configs</p>
            <div className="flex flex-wrap gap-2">
              {configs.map(c => (
                <div key={c.id} className="flex items-center gap-1 bg-gray-100 dark:bg-gray-800 rounded-lg px-3 py-1.5">
                  <button onClick={() => loadConfig(c)} className="text-sm text-gray-700 dark:text-gray-300 hover:text-brand-600 dark:hover:text-brand-400">
                    {c.name}
                  </button>
                  <button onClick={() => c.id && delCfgMut.mutate(c.id)} className="text-gray-400 hover:text-red-500 ml-1">
                    <Trash2 size={12} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Config name */}
        <div>
          <label className="label">Config name</label>
          <input className="input max-w-xs" value={cfgName} onChange={e => setCfgName(e.target.value)} />
        </div>

        {/* Filters */}
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
          <div>
            <label className="label">Experience</label>
            <select className="select" value={expLevel} onChange={e => setExpLevel(e.target.value)}>
              {EXP_LEVELS.map(v => <option key={v} value={v}>{v || "Any"}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Job type</label>
            <select className="select" value={jobType} onChange={e => setJobType(e.target.value)}>
              {JOB_TYPES.map(v => <option key={v} value={v}>{v || "Any"}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Work mode</label>
            <select className="select" value={workMode} onChange={e => setWorkMode(e.target.value)}>
              {WORK_MODES.map(v => <option key={v} value={v}>{v || "Any"}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Date posted</label>
            <select className="select" value={datePosted} onChange={e => setDatePosted(e.target.value)}>
              {DATE_OPTS.map(v => <option key={v} value={v}>{v || "Any date"}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Location</label>
            <select className="select" value={location} onChange={e => setLocation(e.target.value)}>
              {LOCATIONS.map(v => <option key={v} value={v}>{v || "India-wide"}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Max results / title</label>
            <input type="number" min={1} max={100} className="input" value={maxResults} onChange={e => setMaxResults(+e.target.value)} />
          </div>
        </div>

        {/* Title selection */}
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <p className="label mb-0">Job Titles</p>
            <div className="flex gap-2">
              <button onClick={() => setSelTitles(allTitles)} className="text-xs text-brand-600 dark:text-brand-400 hover:underline">Select all</button>
              <span className="text-gray-300 dark:text-gray-600">|</span>
              <button onClick={() => setSelTitles([])} className="text-xs text-gray-500 dark:text-gray-400 hover:underline">Clear</button>
            </div>
          </div>

          {Object.entries(groups).map(([groupName, titles]) => (
            <div key={groupName}>
              <div className="flex items-center gap-2 mb-1.5">
                <span className="text-xs font-medium text-gray-500 dark:text-gray-400">{groupName}</span>
                <button onClick={() => selectGroup(titles as string[])} className="text-xs text-brand-600 dark:text-brand-400 hover:underline">+all</button>
                <button onClick={() => deselectGroup(titles as string[])} className="text-xs text-gray-400 hover:underline">−all</button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(titles as string[]).map(t => (
                  <button
                    key={t}
                    onClick={() => toggleTitle(t)}
                    className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${
                      selTitles.includes(t)
                        ? "bg-brand-100 dark:bg-brand-900/40 border-brand-300 dark:border-brand-700 text-brand-700 dark:text-brand-300"
                        : "border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400 hover:border-gray-300 dark:hover:border-gray-600"
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>
            </div>
          ))}

          {/* Custom titles */}
          {customTitles.length > 0 && (
            <div>
              <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-1.5">Custom</p>
              <div className="flex flex-wrap gap-1.5">
                {customTitles.map(t => (
                  <button
                    key={t}
                    onClick={() => toggleTitle(t)}
                    className={`text-xs px-2.5 py-1 rounded-full border transition-colors ${
                      selTitles.includes(t)
                        ? "bg-brand-100 dark:bg-brand-900/40 border-brand-300 dark:border-brand-700 text-brand-700 dark:text-brand-300"
                        : "border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400"
                    }`}
                  >
                    {t}
                    <span
                      className="ml-1.5 opacity-50 hover:opacity-100"
                      onClick={e => { e.stopPropagation(); setCustomTitles(ts => ts.filter(x => x !== t)); setSelTitles(ts => ts.filter(x => x !== t)); }}
                    >×</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Add custom title */}
          <div className="flex gap-2">
            <input
              className="input flex-1 max-w-xs"
              placeholder="Add custom job title…"
              value={customTitle}
              onChange={e => setCustomTitle(e.target.value)}
              onKeyDown={e => e.key === "Enter" && addCustomTitle()}
            />
            <button onClick={addCustomTitle} className="btn-secondary">
              <Plus size={15} /> Add
            </button>
          </div>
        </div>

        <div className="flex gap-3 pt-2">
          <button
            className="btn-primary"
            disabled={cfgMut.isPending || !cfgName.trim()}
            onClick={() => cfgMut.mutate({
              name: cfgName.trim(),
              is_default: false,
              selected_titles: selTitles,
              experience_level: expLevel,
              job_type: jobType,
              work_mode: workMode,
              date_posted: datePosted,
              job_location: location,
              results_per_search: maxResults,
            })}
          >
            <Save size={15} />
            {cfgMut.isPending ? "Saving…" : "Save Config"}
          </button>
          <button className="btn-secondary" onClick={() => { setSelTitles([]); setExpLevel(""); setJobType(""); setWorkMode(""); setDatePosted(""); setLocation(""); setMaxResults(30); }}>
            Reset
          </button>
        </div>
      </section>
    </div>
  );
}
