import {
  Activity,
  BarChart3,
  BrainCircuit,
  BookOpenText,
  CalendarDays,
  CircleHelp,
  FilePenLine,
  Inbox,
  LayoutDashboard,
  Menu,
  Settings,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";

import { Brand } from "./components/Brand";
import { Login } from "./components/Login";
import { SetPassword } from "./components/SetPassword";
import { useAuth } from "./components/auth-context";
import { getSettings, getStrategy, saveSettings, saveStrategy } from "./lib/api";
import {
  emptyStrategy,
  type AppSettings,
  type ReleaseLevel,
  type Strategy,
} from "./types";

const CalendarWorkspace = lazy(() =>
  import("./components/CalendarWorkspace").then((module) => ({
    default: module.CalendarWorkspace,
  })),
);
const SettingsWorkspace = lazy(() =>
  import("./components/SettingsWorkspace").then((module) => ({
    default: module.SettingsWorkspace,
  })),
);
const ContentWorkspace = lazy(() =>
  import("./components/ContentWorkspace").then((module) => ({
    default: module.ContentWorkspace,
  })),
);
const IdeasWorkspace = lazy(() =>
  import("./components/IdeasWorkspace").then((module) => ({
    default: module.IdeasWorkspace,
  })),
);
const SourcesWorkspace = lazy(() =>
  import("./components/SourcesWorkspace").then((module) => ({
    default: module.SourcesWorkspace,
  })),
);
const StrategyWorkspace = lazy(() =>
  import("./components/StrategyWorkspace").then((module) => ({
    default: module.StrategyWorkspace,
  })),
);
const AnalyticsWorkspace = lazy(() =>
  import("./components/AnalyticsWorkspace").then((module) => ({
    default: module.AnalyticsWorkspace,
  })),
);
const EngagementWorkspace = lazy(() =>
  import("./components/EngagementWorkspace").then((module) => ({
    default: module.EngagementWorkspace,
  })),
);
const DirectMessagesWorkspace = lazy(() =>
  import("./components/DirectMessagesWorkspace").then((module) => ({
    default: module.DirectMessagesWorkspace,
  })),
);
const OverviewWorkspace = lazy(() =>
  import("./components/OverviewWorkspace").then((module) => ({
    default: module.OverviewWorkspace,
  })),
);
const ResearchWorkspace = lazy(() =>
  import("./components/ResearchWorkspace").then((module) => ({
    default: module.ResearchWorkspace,
  })),
);

const releaseLevels: Array<{ value: ReleaseLevel; label: string }> = [
  { value: "observe", label: "Observe" },
  { value: "draft", label: "Draft" },
  { value: "approve", label: "Approve" },
  { value: "integrate", label: "Integrate" },
  { value: "schedule", label: "Schedule" },
];

type WorkspaceTab =
  | "overview"
  | "strategy"
  | "sources"
  | "ideas"
  | "research"
  | "content"
  | "calendar"
  | "engagement"
  | "inbox"
  | "analytics"
  | "settings";

const workspacePaths: Record<WorkspaceTab, string> = {
  overview: "/",
  strategy: "/strategy",
  sources: "/sources",
  ideas: "/ideas",
  research: "/research",
  content: "/content",
  calendar: "/calendar",
  engagement: "/engagement",
  inbox: "/inbox",
  analytics: "/analytics",
  settings: "/settings",
};

function workspaceTabFromPath(pathname: string): WorkspaceTab {
  const entry = Object.entries(workspacePaths).find(([, path]) => path === pathname);
  return (entry?.[0] as WorkspaceTab | undefined) ?? "overview";
}

export default function App() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>(() =>
    workspaceTabFromPath(window.location.pathname.replace(/\/$/, "") || "/"),
  );
  const [strategy, setStrategy] = useState<Strategy>(emptyStrategy);
  const [settings, setSettings] = useState<AppSettings>({
    release_level: "observe",
    publishing_enabled: false,
  });
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [strategyReady, setStrategyReady] = useState(false);
  const [strategySaveState, setStrategySaveState] = useState<
    "pending" | "saving" | "saved" | "error"
  >("saved");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const strategyVersion = useRef(0);
  const savedStrategySnapshot = useRef("");
  const strategySaveQueue = useRef<Promise<void>>(Promise.resolve());
  const [notice, setNotice] = useState<{ type: "success" | "error"; text: string } | null>(
    null,
  );
  const {
    session,
    signOut,
    requiresPasswordSetup,
    inviteError,
    completePasswordSetup,
  } = useAuth();

  const navigateToTab = (tab: WorkspaceTab) => {
    setActiveTab(tab);
    setMobileNavOpen(false);
    if (window.location.pathname !== workspacePaths[tab]) {
      window.history.pushState({}, "", workspacePaths[tab]);
    }
  };

  useEffect(() => {
    const handlePopState = () => {
      setActiveTab(
        workspaceTabFromPath(window.location.pathname.replace(/\/$/, "") || "/"),
      );
      setMobileNavOpen(false);
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    if (!session) return;

    Promise.all([getStrategy(), getSettings()])
      .then(([strategyData, settingsData]) => {
        savedStrategySnapshot.current = JSON.stringify(strategyData);
        setStrategy(strategyData);
        setSettings(settingsData);
        setStrategyReady(true);
      })
      .catch((error: Error) => setNotice({ type: "error", text: error.message }))
      .finally(() => setLoading(false));
  }, [session]);

  const saveStrategySnapshot = useCallback((snapshot: Strategy, version: number) => {
    const operation = strategySaveQueue.current.then(async () => {
      if (
        version !== strategyVersion.current
        || JSON.stringify(snapshot) === savedStrategySnapshot.current
      ) return;
      setSaving(true);
      setStrategySaveState("saving");
      try {
        const saved = await saveStrategy(snapshot);
        if (version === strategyVersion.current) {
          savedStrategySnapshot.current = JSON.stringify(saved);
          setStrategy(saved);
          setStrategySaveState("saved");
          setNotice(null);
        }
      } catch (error) {
        if (version === strategyVersion.current) {
          setStrategySaveState("error");
          setNotice({
            type: "error",
            text: error instanceof Error ? error.message : "Unable to save strategy.",
          });
        }
      } finally {
        setSaving(false);
      }
    });
    strategySaveQueue.current = operation;
    return operation;
  }, []);

  const updateStrategy = (next: Strategy) => {
    strategyVersion.current += 1;
    setStrategy(next);
    setStrategySaveState("pending");
  };

  const handleSave = () => {
    void saveStrategySnapshot(strategy, strategyVersion.current);
  };

  useEffect(() => {
    if (!strategyReady || JSON.stringify(strategy) === savedStrategySnapshot.current) return;
    const snapshot = strategy;
    const version = strategyVersion.current;
    setStrategySaveState("pending");
    const timeout = window.setTimeout(
      () => void saveStrategySnapshot(snapshot, version),
      800,
    );
    return () => window.clearTimeout(timeout);
  }, [strategy, strategyReady, saveStrategySnapshot]);

  const updateReleaseLevel = async (releaseLevel: ReleaseLevel) => {
    const previous = settings;
    const next = { ...settings, release_level: releaseLevel };
    setSettings(next);
    try {
      setSettings(await saveSettings(next));
      setNotice({ type: "success", text: `Release level set to ${releaseLevel}.` });
    } catch (error) {
      setSettings(previous);
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Unable to update release level.",
      });
    }
  };

  const togglePublishing = async () => {
    const previous = settings;
    const next = { ...settings, publishing_enabled: !settings.publishing_enabled };
    setSettings(next);
    try {
      setSettings(await saveSettings(next));
      setNotice({
        type: "success",
        text: next.publishing_enabled
          ? "Publishing controls enabled."
          : "Publishing kill switch activated.",
      });
    } catch (error) {
      setSettings(previous);
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Unable to update publishing.",
      });
    }
  };

  if (requiresPasswordSetup && session) {
    return <SetPassword onComplete={completePasswordSetup} />;
  }

  if (!session) {
    return <Login authError={inviteError} />;
  }

  if (loading) {
    return (
      <div className="loading-screen">
        <span className="spinner large" />
        <span>Loading workspace</span>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <aside className={mobileNavOpen ? "sidebar open" : "sidebar"}>
        <div className="brand-mark">
          <Brand />
          <button
            className="icon-button mobile-close"
            type="button"
            onClick={() => setMobileNavOpen(false)}
            aria-label="Close navigation"
          >
            <X size={19} />
          </button>
        </div>

        <nav className="main-nav">
          <NavItem
            icon={<LayoutDashboard size={18} />}
            label="Overview"
            active={activeTab === "overview"}
            onClick={() => navigateToTab("overview")}
          />
          <NavItem
            icon={<ShieldCheck size={18} />}
            label="Strategy"
            active={activeTab === "strategy"}
            onClick={() => navigateToTab("strategy")}
          />
          <NavItem
            icon={<BookOpenText size={18} />}
            label="Sources"
            active={activeTab === "sources"}
            onClick={() => navigateToTab("sources")}
          />
          <NavItem
            icon={<Sparkles size={18} />}
            label="Ideas"
            active={activeTab === "ideas"}
            onClick={() => navigateToTab("ideas")}
          />
          <NavItem
            icon={<BrainCircuit size={18} />}
            label="Research"
            active={activeTab === "research"}
            onClick={() => navigateToTab("research")}
          />
          <NavItem
            icon={<FilePenLine size={18} />}
            label="Content"
            active={activeTab === "content"}
            onClick={() => navigateToTab("content")}
          />
          <NavItem
            icon={<CalendarDays size={18} />}
            label="Calendar"
            active={activeTab === "calendar"}
            onClick={() => navigateToTab("calendar")}
          />
          <NavItem
            icon={<Users size={18} />}
            label="Engagement"
            active={activeTab === "engagement"}
            onClick={() => navigateToTab("engagement")}
          />
          <NavItem
            icon={<Inbox size={18} />}
            label="X Inbox"
            active={activeTab === "inbox"}
            onClick={() => navigateToTab("inbox")}
          />
          <NavItem
            icon={<BarChart3 size={18} />}
            label="Analytics"
            active={activeTab === "analytics"}
            onClick={() => navigateToTab("analytics")}
          />
        </nav>

        <div className="sidebar-footer">
          <NavItem 
            icon={<Settings size={18} />} 
            label="Settings" 
            active={activeTab === "settings"}
            onClick={() => navigateToTab("settings")}
          />
          <NavItem icon={<CircleHelp size={18} />} label="Help" disabled />
        </div>
      </aside>

      {mobileNavOpen && (
        <button
          className="nav-scrim"
          type="button"
          onClick={() => setMobileNavOpen(false)}
          aria-label="Close navigation"
        />
      )}

      <div className="main-column">
        <header className="topbar">
          <button
            className="icon-button menu-button"
            type="button"
            onClick={() => setMobileNavOpen(true)}
            aria-label="Open navigation"
          >
            <Menu size={20} />
          </button>
          <div className="connection-state">
            <Activity size={16} />
            <span>Cloud workspace</span>
          </div>
          <div className="release-controls">
            <button 
              onClick={() => void signOut()} 
              className="text-xs text-gray-500 underline mr-4 hover:text-gray-900"
            >
              Sign out
            </button>
            <label htmlFor="release-level">Release level</label>
            <select
              id="release-level"
              value={settings.release_level}
              onChange={(event) =>
                void updateReleaseLevel(event.target.value as ReleaseLevel)
              }
            >
              {releaseLevels.map((level) => (
                <option value={level.value} key={level.value}>
                  {level.label}
                </option>
              ))}
            </select>
            <label className="switch-control">
              <input
                type="checkbox"
                checked={settings.publishing_enabled}
                onChange={() => void togglePublishing()}
              />
              <span className="switch" />
              <span>
                {settings.publishing_enabled ? "Publishing enabled" : "Publishing blocked"}
              </span>
            </label>
          </div>
        </header>

        {notice && (
          <div className={`notice ${notice.type}`} role="status">
            <span>{notice.text}</span>
            <button
              className="icon-button"
              type="button"
              onClick={() => setNotice(null)}
              aria-label="Dismiss notification"
            >
              <X size={16} />
            </button>
          </div>
        )}

        <main>
          <Suspense fallback={<div className="workspace-card">Loading workspace...</div>}>
            {activeTab === "overview" && (
              <OverviewWorkspace onNavigate={navigateToTab} />
            )}
            {activeTab === "strategy" && (
              <StrategyWorkspace
                strategy={strategy}
                saving={saving}
                saveState={strategySaveState}
                onChange={updateStrategy}
                onSave={() => void handleSave()}
              />
            )}
            {activeTab === "sources" && <SourcesWorkspace />}
            {activeTab === "ideas" && <IdeasWorkspace />}
            {activeTab === "research" && <ResearchWorkspace />}
            {activeTab === "content" && <ContentWorkspace />}
            {activeTab === "calendar" && <CalendarWorkspace />}
            {activeTab === "engagement" && <EngagementWorkspace />}
            {activeTab === "inbox" && <DirectMessagesWorkspace />}
            {activeTab === "analytics" && <AnalyticsWorkspace />}
            {activeTab === "settings" && <SettingsWorkspace />}
          </Suspense>
        </main>
      </div>
    </div>
  );
}

function NavItem({
  icon,
  label,
  active = false,
  disabled = false,
  onClick,
}: {
  icon: React.ReactNode;
  label: string;
  active?: boolean;
  disabled?: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      className={active ? "nav-item active" : "nav-item"}
      disabled={disabled}
      onClick={onClick}
    >
      {icon}
      <span>{label}</span>
      {disabled && <small>Soon</small>}
    </button>
  );
}
