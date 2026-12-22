import { BookOpenCheck, BrainCircuit, RefreshCw, Search, Sparkles, ThumbsDown, ThumbsUp, Trash2 } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import {
  createIdeaFromResearch,
  deleteOwnXResearchData,
  deleteResearchRun,
  getResearchHistory,
  getSourceItems,
  getWebSearchStatus,
  getWorkspaceMemory,
  rateResearchRun,
  runWorkspaceResearch,
  saveWorkspaceMemory,
  syncOwnXResearchPosts,
} from "../lib/api";
import type { ResearchRunData, SourceItemData } from "../types";

export function ResearchWorkspace() {
  const [sources, setSources] = useState<SourceItemData[]>([]);
  const [runs, setRuns] = useState<ResearchRunData[]>([]);
  const [memory, setMemory] = useState("");
  const [savedMemory, setSavedMemory] = useState("");
  const [question, setQuestion] = useState("");
  const [selectedSourceIds, setSelectedSourceIds] = useState<number[]>([]);
  const [includeXPosts, setIncludeXPosts] = useState(false);
  const [includeWebSearch, setIncludeWebSearch] = useState(false);
  const [webSearchAvailable, setWebSearchAvailable] = useState(false);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [deletingXData, setDeletingXData] = useState(false);
  const [savingMemory, setSavingMemory] = useState(false);
  const [notice, setNotice] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [feedback, setFeedback] = useState<Record<number, string>>({});
  const [savingIdea, setSavingIdea] = useState<string | null>(null);

  const loadWorkspace = async () => {
    try {
      const [sourceItems, history, saved, webSearchStatus] = await Promise.all([
        getSourceItems(),
        getResearchHistory(),
        getWorkspaceMemory(),
        getWebSearchStatus(),
      ]);
      setSources(sourceItems);
      setRuns(history);
      setMemory(saved.content);
      setSavedMemory(saved.content);
      setWebSearchAvailable(webSearchStatus.available);
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Could not load research workspace.",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadWorkspace();
  }, []);

  const handleSyncX = async () => {
    setSyncing(true);
    setNotice(null);
    try {
      const result = await syncOwnXResearchPosts();
      setNotice({
        type: "success",
        text: `Saved ${result.posts_observed} recent posts from your @${result.username} X account.`,
      });
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Could not sync your X posts.",
      });
    } finally {
      setSyncing(false);
    }
  };

  const handleDeleteXData = async () => {
    if (!window.confirm(
      "Delete your synced X posts and metrics? Research briefs that cite those posts will also be deleted, and their citations will be removed from saved ideas.",
    )) return;
    setDeletingXData(true);
    setNotice(null);
    try {
      const result = await deleteOwnXResearchData();
      setRuns(await getResearchHistory());
      setNotice({
        type: "success",
        text: `Deleted ${result.posts_deleted} synced X posts and ${result.research_runs_deleted} research briefs that cited them.`,
      });
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Could not delete synced X research data.",
      });
    } finally {
      setDeletingXData(false);
    }
  };

  const handleSaveMemory = async () => {
    setSavingMemory(true);
    setNotice(null);
    try {
      const saved = await saveWorkspaceMemory(memory);
      setMemory(saved.content);
      setSavedMemory(saved.content);
      setNotice({ type: "success", text: "Workspace memory saved." });
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Could not save workspace memory.",
      });
    } finally {
      setSavingMemory(false);
    }
  };

  const handleResearch = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setRunning(true);
    setNotice(null);
    try {
      const result = await runWorkspaceResearch({
        question: question.trim(),
        source_item_ids: selectedSourceIds,
        include_own_x_posts: includeXPosts,
        include_web_search: includeWebSearch,
      });
      setRuns((existing) => [result, ...existing.filter((run) => run.id !== result.id)]);
      setQuestion("");
      setNotice({ type: "success", text: "Research brief created and saved." });
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Research could not be completed.",
      });
    } finally {
      setRunning(false);
    }
  };

  const handleFeedback = async (runId: number, rating: "useful" | "not_useful") => {
    try {
      await rateResearchRun(runId, rating);
      setFeedback((previous) => ({ ...previous, [runId]: rating }));
      setNotice({ type: "success", text: "Thanks. Canta will use this feedback in later briefs." });
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Could not save feedback.",
      });
    }
  };

  const handleSaveIdea = async (runId: number, index: number, title: string) => {
    const key = `${runId}-${index}`;
    setSavingIdea(key);
    try {
      await createIdeaFromResearch(runId, index);
      setNotice({ type: "success", text: `"${title}" was saved to the Ideas workspace.` });
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Could not save this idea.",
      });
    } finally {
      setSavingIdea(null);
    }
  };

  const handleDeleteRun = async (runId: number) => {
    if (!window.confirm("Delete this research brief and its feedback?")) return;
    try {
      await deleteResearchRun(runId);
      setRuns((existing) => existing.filter((run) => run.id !== runId));
      setNotice({ type: "success", text: "Research brief deleted." });
    } catch (error) {
      setNotice({
        type: "error",
        text: error instanceof Error ? error.message : "Could not delete the research brief.",
      });
    }
  };

  if (loading) return <div className="workspace-card">Loading research workspace...</div>;

  return (
    <div className="workspace-container">
      <header className="workspace-header">
        <div>
          <h2>Research &amp; Learn</h2>
          <p>Ask a question, ground the answer in your workspace evidence, and turn recommendations into draftable ideas.</p>
        </div>
        <div className="research-actions">
          <button type="button" className="secondary-button" onClick={() => void handleSyncX()} disabled={syncing || deletingXData}>
            <RefreshCw size={15} />
            {syncing ? "Syncing X..." : "Sync my X posts"}
          </button>
          <button type="button" className="secondary-button" onClick={() => void handleDeleteXData()} disabled={deletingXData || syncing}>
            {deletingXData ? "Deleting..." : "Delete my synced X data"}
          </button>
        </div>
      </header>

      {notice && <div className={`notice ${notice.type}`} role="status">{notice.text}</div>}

      <section className="workspace-card">
        <h3><BrainCircuit size={18} /> Workspace memory</h3>
        <p className="research-help">
          Save preferences and corrections you want Canta to remember. This memory belongs only to your workspace and is included in research requests to your configured AI provider.
        </p>
        <div className="form-group">
          <label htmlFor="workspace-memory">What should Canta remember about your content?</label>
          <textarea
            id="workspace-memory"
            rows={4}
            maxLength={5000}
            value={memory}
            onChange={(event) => setMemory(event.target.value)}
            placeholder="For example: prioritize practical examples, explain technical terms, and avoid sales-oriented hooks."
          />
          <div className="research-actions">
            <span>{memory.length}/5000 characters{savedMemory !== memory ? " · Unsaved changes" : ""}</span>
            <button type="button" className="secondary-button" onClick={() => void handleSaveMemory()} disabled={savingMemory || savedMemory === memory}>
              {savingMemory ? "Saving..." : "Save memory"}
            </button>
          </div>
        </div>
      </section>

      <section className="workspace-card margin-top">
        <h3><Search size={18} /> Run evidence-based research</h3>
        <p className="research-help">
          Canta searches selected or matching sources, your saved performance metrics, and optionally your own recent X posts. You can also opt in to a Tavily web search for this question.
        </p>
        <form className="form-group" onSubmit={(event) => void handleResearch(event)}>
          <label htmlFor="research-question">What do you want to understand?</label>
          <textarea
            id="research-question"
            rows={3}
            minLength={8}
            maxLength={500}
            required
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="e.g. Which practical lessons from my sources fit the patterns in my recent X posts?"
          />
          <div className="research-source-picker">
            <div className="research-source-picker-heading">
              <span>Select sources (optional; up to 5)</span>
              <span>{selectedSourceIds.length}/5 selected</span>
            </div>
            {sources.length > 0 ? (
              <div className="research-source-list" role="group" aria-label="Research sources">
                {sources.map((source) => {
                  const selected = selectedSourceIds.includes(source.id);
                  return (
                    <label className="research-source-option" key={source.id}>
                      <input
                        type="checkbox"
                        checked={selected}
                        disabled={!selected && selectedSourceIds.length >= 5}
                        onChange={(event) => {
                          const checked = event.currentTarget.checked;
                          setSelectedSourceIds((current) => {
                            if (checked && current.length < 5) return [...current, source.id];
                            return current.filter((id) => id !== source.id);
                          });
                        }}
                      />
                      <span className="research-source-option-copy">
                        <strong>{source.title}</strong>
                        {source.url && <span>{source.url}</span>}
                        {source.content && <p>{source.content.slice(0, 180)}</p>}
                      </span>
                    </label>
                  );
                })}
              </div>
            ) : (
              <p className="research-help">No source items yet. Add a note, URL, or RSS source in Sources first.</p>
            )}
          </div>
          <label className="research-checkbox">
            <input
              type="checkbox"
              checked={includeXPosts}
              onChange={(event) => setIncludeXPosts(event.target.checked)}
            />
            Include my previously synced X posts and their observed public metrics
          </label>
          <label className="research-checkbox">
            <input
              type="checkbox"
              checked={includeWebSearch}
              onChange={(event) => setIncludeWebSearch(event.target.checked)}
              disabled={!webSearchAvailable}
            />
            Search the web for supporting sources (uses Tavily; only this question is sent)
          </label>
          {!webSearchAvailable && (
            <p className="research-help">
              Web search is not configured. The backend operator must set TAVILY_API_KEY to enable it.
            </p>
          )}
          <button type="submit" className="primary-button" disabled={running}>
            <Sparkles size={16} /> {running ? "Researching..." : "Research and recommend"}
          </button>
        </form>
        <p className="research-disclosure">
          On your request, Canta sends the question and limited relevant workspace evidence to the AI provider configured by the operator. If web search is enabled, Canta also sends the question to Tavily and includes a limited set of returned excerpts and source links in the brief. Social tokens are never sent. Recommendations are evidence-linked suggestions, not guarantees; Canta never publishes them automatically.
        </p>
      </section>

      <section className="workspace-card margin-top">
        <h3><BookOpenCheck size={18} /> Saved research ({runs.length})</h3>
        {runs.length === 0 ? (
          <p className="empty-state">No research briefs yet. Your saved briefs are private to this workspace and expire after 12 months.</p>
        ) : (
          <div className="research-run-list">
            {runs.map((run) => {
              const evidenceById = new Map(run.evidence_catalog.map((item) => [item.id, item]));
              return (
                <article className="research-run-card" key={run.id}>
                  <div className="research-run-heading">
                    <div>
                      <p className="research-run-date">{new Date(run.created_at).toLocaleString()}</p>
                      <h4>{run.question}</h4>
                    </div>
                    <button className="icon-button" type="button" aria-label="Delete research brief" onClick={() => void handleDeleteRun(run.id)}>
                      <Trash2 size={16} />
                    </button>
                  </div>
                  <p>{run.summary}</p>

                  <h5>Findings</h5>
                  <ul className="research-findings">
                    {run.findings.map((finding, index) => (
                      <li key={`${run.id}-finding-${index}`}>
                        <strong>{finding.statement}</strong>
                        <p>Limit: {finding.limitation}</p>
                        <EvidenceLinks ids={finding.evidence_ids} evidenceById={evidenceById} />
                      </li>
                    ))}
                  </ul>

                  <h5>Content directions</h5>
                  <div className="research-recommendations">
                    {run.recommendations.map((recommendation, index) => (
                      <div className="research-recommendation" key={`${run.id}-recommendation-${index}`}>
                        <div className="research-recommendation-heading">
                          <h4>{recommendation.title}</h4>
                          <span className={`confidence-tag ${recommendation.confidence}`}>{recommendation.confidence} confidence</span>
                        </div>
                        <p>{recommendation.rationale}</p>
                        <blockquote>{recommendation.draft_brief}</blockquote>
                        <EvidenceLinks ids={recommendation.evidence_ids} evidenceById={evidenceById} />
                        <button
                          type="button"
                          className="secondary-button small"
                          disabled={savingIdea === `${run.id}-${index}`}
                          onClick={() => void handleSaveIdea(run.id, index, recommendation.title)}
                        >
                          {savingIdea === `${run.id}-${index}` ? "Saving..." : "Save as idea"}
                        </button>
                      </div>
                    ))}
                  </div>

                  <details className="research-evidence-details">
                    <summary>View evidence used ({run.evidence_catalog.length})</summary>
                    {run.evidence_catalog.map((evidence) => (
                      <div key={evidence.id} className="research-evidence">
                        <strong>{evidence.title}</strong>
                        <span>{evidence.kind.replaceAll("-", " ")}</span>
                        {evidence.published_at && (
                          <p>
                            {evidence.kind === "web-search-result" ? "Provider-estimated date" : "Published"}:{" "}
                            {evidence.published_at}
                          </p>
                        )}
                        {evidence.url && <a href={evidence.url} target="_blank" rel="noreferrer">Open source</a>}
                        {evidence.excerpt && <p>{evidence.excerpt}</p>}
                        {evidence.observed_metrics && <p>Observed metrics: {Object.entries(evidence.observed_metrics).map(([key, value]) => `${key.replaceAll("_", " ")} ${value}`).join(" · ")}</p>}
                      </div>
                    ))}
                  </details>

                  <div className="research-feedback">
                    <span>Was this brief useful?</span>
                    <button type="button" className="secondary-button small" aria-label="Mark research useful" onClick={() => void handleFeedback(run.id, "useful")} disabled={feedback[run.id] === "useful"}>
                      <ThumbsUp size={14} /> Useful
                    </button>
                    <button type="button" className="secondary-button small" aria-label="Mark research not useful" onClick={() => void handleFeedback(run.id, "not_useful")} disabled={feedback[run.id] === "not_useful"}>
                      <ThumbsDown size={14} /> Not useful
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

function EvidenceLinks({
  ids,
  evidenceById,
}: {
  ids: string[];
  evidenceById: Map<string, ResearchRunData["evidence_catalog"][number]>;
}) {
  return (
    <div className="research-citations">
      {ids.map((id) => {
        const evidence = evidenceById.get(id);
        if (!evidence) return <span key={id}>Evidence unavailable</span>;
        return evidence.url ? (
          <a key={id} href={evidence.url} target="_blank" rel="noreferrer">{evidence.title}</a>
        ) : (
          <span key={id}>{evidence.title}</span>
        );
      })}
    </div>
  );
}
