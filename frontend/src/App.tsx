import { Routes, Route, NavLink } from "react-router-dom";
import { useEffect, useState } from "react";
import {
  LayoutDashboard, Search, Settings, Briefcase, FileText,
  Moon, Sun, Menu, X,
} from "lucide-react";
import clsx from "clsx";

import Dashboard   from "./pages/Dashboard";
import SearchPage  from "./pages/SearchPage";
import JobsPage    from "./pages/JobsPage";
import ConfigPage  from "./pages/ConfigPage";
import ReportsPage from "./pages/ReportsPage";
import Toast from "./components/Toast";
import { useToast } from "./hooks/useToast";

const NAV = [
  { to: "/",        icon: LayoutDashboard, label: "Dashboard"   },
  { to: "/search",  icon: Search,          label: "Search"       },
  { to: "/jobs",    icon: Briefcase,       label: "Jobs"         },
  { to: "/config",  icon: Settings,        label: "Configure"    },
  { to: "/reports", icon: FileText,        label: "Reports"      },
];

export default function App() {
  const [dark, setDark] = useState(() => localStorage.getItem("theme") === "dark");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { toasts, addToast, removeToast } = useToast();

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);

  return (
    <div className="min-h-screen flex">
      {/* Sidebar */}
      <aside
        className={clsx(
          "fixed inset-y-0 left-0 z-30 w-60 bg-white dark:bg-gray-900 border-r border-gray-200 dark:border-gray-800 flex flex-col transition-transform duration-200",
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        {/* Logo */}
        <div className="h-16 flex items-center px-5 border-b border-gray-200 dark:border-gray-800 gap-3">
          <div className="w-8 h-8 rounded-lg bg-brand-600 flex items-center justify-center">
            <Search size={16} className="text-white" />
          </div>
          <span className="font-semibold text-gray-900 dark:text-white text-sm leading-tight">
            Job Search<br />
            <span className="font-normal text-gray-500 dark:text-gray-400">India</span>
          </span>
        </div>

        {/* Nav */}
        <nav className="flex-1 px-3 py-4 space-y-1">
          {NAV.map(({ to, icon: Icon, label }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) => clsx("nav-link", isActive && "active")}
              onClick={() => setSidebarOpen(false)}
            >
              <Icon size={17} />
              {label}
            </NavLink>
          ))}
        </nav>

        {/* Footer */}
        <div className="p-3 border-t border-gray-200 dark:border-gray-800">
          <button
            onClick={() => setDark(d => !d)}
            className="w-full nav-link justify-center"
          >
            {dark ? <Sun size={16} /> : <Moon size={16} />}
            {dark ? "Light mode" : "Dark mode"}
          </button>
        </div>
      </aside>

      {/* Sidebar overlay (mobile) */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-20 bg-black/40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Main */}
      <div className="flex-1 lg:pl-60 flex flex-col min-h-screen">
        {/* Top bar (mobile) */}
        <header className="lg:hidden h-14 flex items-center px-4 border-b border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 gap-3">
          <button onClick={() => setSidebarOpen(o => !o)} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800">
            {sidebarOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
          <span className="font-semibold text-sm">Indeed Job Search</span>
        </header>

        <main className="flex-1 p-6">
          <Routes>
            <Route path="/"        element={<Dashboard />} />
            <Route path="/search"  element={<SearchPage addToast={addToast} />} />
            <Route path="/jobs"    element={<JobsPage />} />
            <Route path="/config"  element={<ConfigPage addToast={addToast} />} />
            <Route path="/reports" element={<ReportsPage />} />
          </Routes>
        </main>
      </div>

      {/* Toasts */}
      <div className="fixed bottom-5 right-5 space-y-2 z-50">
        {toasts.map(t => (
          <Toast key={t.id} toast={t} onDismiss={removeToast} />
        ))}
      </div>
    </div>
  );
}
