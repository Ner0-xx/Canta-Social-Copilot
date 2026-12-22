import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  Copy,
  ExternalLink,
  ShieldCheck,
  Image as ImageIcon,
  Trash2,
  X,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { CalendarDays, Send } from "lucide-react";
import { checkDraftQuality, getDrafts, getDraftImage, updateDraftStatus, scheduleDraft, publishManual, confirmManualXPublication, updateDraft, uploadDraftImage, getExperiments, deleteDraft } from "../lib/api";
import type { ContentDraftData, AABExperimentData } from "../types";

const DRAFT_PAGE_SIZE = 50;

function DraftImageViewer({ draftId, onClose }: { draftId: number; onClose: () => void }) {
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    void getDraftImage(draftId)
      .then((image) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(image);
        setImageUrl(objectUrl);
      })
      .catch(() => {
        if (active) setFailed(true);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [draftId]);

  if (failed) {
    return (
      <ImageViewerFrame onClose={onClose}>
        <p role="status">Image preview unavailable.</p>
      </ImageViewerFrame>
    );
  }
  return (
    <ImageViewerFrame onClose={onClose}>
      {imageUrl ? (
        <img src={imageUrl} alt="Full-screen post image attachment" />
      ) : (
        <p role="status">Loading private image...</p>
      )}
    </ImageViewerFrame>
  );
}

function ImageViewerFrame({
  onClose,
  children,
}: {
  onClose: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="draft-image-viewer-backdrop">
      <section
        className="draft-image-viewer"
        role="dialog"
        aria-modal="true"
        aria-label="Full-screen image preview"
      >
        <button type="button" className="draft-image-viewer-back" onClick={onClose}>
          <ChevronLeft size={18} />
          Back to content
        </button>
        <div className="draft-image-viewer-content">{children}</div>
      </section>
    </div>
  );
}

export function ContentWorkspace() {
  const [drafts, setDrafts] = useState<ContentDraftData[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMoreDrafts, setLoadingMoreDrafts] = useState(false);
  const [hasMoreDrafts, setHasMoreDrafts] = useState(false);
  const draftRequestVersion = useRef(0);
  const [filterPlatform, setFilterPlatform] = useState<"all" | "x" | "linkedin">("all");
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [notice, setNotice] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editBody, setEditBody] = useState("");
  const [imagePreviewDraftId, setImagePreviewDraftId] = useState<number | null>(null);
  const [scheduleTime, setScheduleTime] = useState("");
  const [uploadingId, setUploadingId] = useState<number | null>(null);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [experiments, setExperiments] = useState<AABExperimentData[]>([]);
  const [editExperimentId, setEditExperimentId] = useState<number | undefined>();
  const [editExperimentVariant, setEditExperimentVariant] = useState<string>("");
  const [manualXDraft, setManualXDraft] = useState<ContentDraftData | null>(null);
  const [manualXUrl, setManualXUrl] = useState("");
  const [confirmingManualX, setConfirmingManualX] = useState(false);
  const [deletingDraftId, setDeletingDraftId] = useState<number | null>(null);

  const loadDrafts = useCallback(async (
    platform: "all" | "x" | "linkedin",
    showLoading = false,
  ) => {
    const requestVersion = ++draftRequestVersion.current;
    if (showLoading) setLoading(true);
    try {
      const list = await getDrafts(
        DRAFT_PAGE_SIZE,
        undefined,
        platform === "all" ? undefined : platform,
      );
      if (requestVersion === draftRequestVersion.current) {
        setDrafts(list);
        setHasMoreDrafts(list.length === DRAFT_PAGE_SIZE);
      }
    } catch (err) {
      if (requestVersion === draftRequestVersion.current) {
        setNotice({
          type: "error",
          text: err instanceof Error ? err.message : "Failed to load drafts",
        });
      }
    } finally {
      if (showLoading && requestVersion === draftRequestVersion.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadDrafts(filterPlatform, true);
  }, [filterPlatform, loadDrafts]);

  useEffect(() => {
    void getExperiments()
      .then(setExperiments)
      .catch((err: Error) => {
        setNotice({
          type: "error",
          text: err.message || "Failed to load experiments",
        });
      });
  }, []);

  const loadMoreDrafts = async () => {
    const lastDraft = drafts.at(-1);
    if (!lastDraft) return;
    const requestVersion = draftRequestVersion.current;
    setLoadingMoreDrafts(true);
    try {
      const nextDrafts = await getDrafts(
        DRAFT_PAGE_SIZE,
        lastDraft.id,
        filterPlatform === "all" ? undefined : filterPlatform,
      );
      if (requestVersion === draftRequestVersion.current) {
        setDrafts((current) => [...current, ...nextDrafts]);
        setHasMoreDrafts(nextDrafts.length === DRAFT_PAGE_SIZE);
      }
    } catch (err) {
      if (requestVersion === draftRequestVersion.current) {
        setNotice({
          type: "error",
          text: err instanceof Error ? err.message : "Failed to load more drafts",
        });
      }
    } finally {
      setLoadingMoreDrafts(false);
    }
  };

  const handleStatusChange = async (draftId: number, status: string) => {
    try {
      await updateDraftStatus(draftId, status);
      setNotice({ type: "success", text: `Draft status updated to ${status}.` });
      await loadDrafts(filterPlatform);
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to update status",
      });
    }
  };

  const handleRecheckQuality = async (draftId: number) => {
    try {
      const res = await checkDraftQuality(draftId);
      setNotice({
        type: "success",
        text: `Quality score updated: ${(res.score * 100).toFixed(0)}%`,
      });
      await loadDrafts(filterPlatform);
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Failed quality check",
      });
    }
  };

  const handleCopyClipboard = (draft: ContentDraftData) => {
    navigator.clipboard.writeText(draft.body);
    setCopiedId(draft.id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleSaveEdit = async (draftId: number) => {
    try {
      await updateDraft(draftId, { 
        body: editBody,
        experiment_id: editExperimentId,
        experiment_variant: editExperimentVariant || undefined,
      });
      setNotice({ type: "success", text: "Draft updated successfully." });
      setEditingId(null);
      await loadDrafts(filterPlatform);
    } catch {
      setNotice({ type: "error", text: "Failed to update draft." });
    }
  };

  const handleSchedule = async (draft: ContentDraftData) => {
    if (!scheduleTime) {
      setNotice({ type: "error", text: "Please select a date and time." });
      return;
    }
    const d = new Date(scheduleTime);
    if (isNaN(d.getTime())) {
      setNotice({ type: "error", text: "Invalid date selected." });
      return;
    }
    try {
      await scheduleDraft(draft.id, draft.platform, d.toISOString());
      setNotice({ type: "success", text: "Draft scheduled successfully." });
      setScheduleTime("");
      await loadDrafts(filterPlatform);
    } catch {
      setNotice({ type: "error", text: "Failed to schedule draft." });
    }
  };

  const handleManualPublish = async (draftId: number) => {
    try {
      await publishManual(draftId);
      setNotice({ type: "success", text: "Post published to the connected social account." });
      await loadDrafts(filterPlatform);
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to publish the post.",
      });
    }
  };

  const handleConfirmManualX = async () => {
    if (!manualXDraft) return;
    setConfirmingManualX(true);
    try {
      const publication = await confirmManualXPublication(manualXDraft.id, manualXUrl);
      setNotice({
        type: "success",
        text: `X post recorded: ${publication.platform_post_url}. You can now add its metrics in Analytics.`,
      });
      setManualXDraft(null);
      setManualXUrl("");
      await loadDrafts(filterPlatform);
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Could not record the X post link.",
      });
    } finally {
      setConfirmingManualX(false);
    }
  };

  const handleImageUpload = async (draftId: number, file: File) => {
    try {
      setUploadingId(draftId);
      setUploadProgress(1);
      const result = await uploadDraftImage(draftId, file, setUploadProgress);
      setUploadProgress(100);
      setNotice({ type: "success", text: result.notice });
      await loadDrafts(filterPlatform);
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to upload image.",
      });
    } finally {
      setUploadingId(null);
      setUploadProgress(null);
    }
  };

  const handleDeleteDraft = async (draft: ContentDraftData) => {
    if (
      !window.confirm(
        `Permanently delete "${draft.title}"? This only removes the unpublished draft from Canta; any published social post is not affected.`,
      )
    ) {
      return;
    }

    setDeletingDraftId(draft.id);
    try {
      await deleteDraft(draft.id);
      setDrafts((current) => current.filter((item) => item.id !== draft.id));
      setNotice({ type: "success", text: "Draft deleted." });
    } catch (err) {
      setNotice({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to delete draft.",
      });
    } finally {
      setDeletingDraftId(null);
    }
  };

  const filteredDrafts = drafts.filter((d) => {
    if (filterPlatform === "all") return true;
    return d.platform.toLowerCase() === filterPlatform;
  });

  if (loading) {
    return <div className="workspace-card">Loading content drafts...</div>;
  }

  return (
    <div className="workspace-container">
      <header className="workspace-header">
        <div>
          <h2>Content Studio & Quality Control</h2>
          <p>Review side-by-side post variants for X and LinkedIn with real-time quality & safety compliance checks.</p>
        </div>
      </header>

      {notice && (
        <div className={`notice ${notice.type}`}>
          <span>{notice.text}</span>
        </div>
      )}

      {/* Platform Filter Tabs */}
      <div className="tab-bar">
        <button
          type="button"
          className={filterPlatform === "all" ? "tab-button active" : "tab-button"}
          onClick={() => setFilterPlatform("all")}
        >
          All Drafts
          {filterPlatform === "all" && ` (${drafts.length}${hasMoreDrafts ? "+" : ""})`}
        </button>
        <button
          type="button"
          className={filterPlatform === "x" ? "tab-button active" : "tab-button"}
          onClick={() => setFilterPlatform("x")}
        >
          X (Twitter) Variants
          {filterPlatform === "x" && ` (${drafts.length}${hasMoreDrafts ? "+" : ""})`}
        </button>
        <button
          type="button"
          className={filterPlatform === "linkedin" ? "tab-button active" : "tab-button"}
          onClick={() => setFilterPlatform("linkedin")}
        >
          LinkedIn Variants
          {filterPlatform === "linkedin" && ` (${drafts.length}${hasMoreDrafts ? "+" : ""})`}
        </button>
      </div>

      {filteredDrafts.length === 0 ? (
        <div className="workspace-card margin-top">
          <p className="empty-state">No drafts found. Generate drafts from the Ideas tab to get started.</p>
        </div>
      ) : (
        <div className="draft-grid margin-top">
          {filteredDrafts.map((draft) => (
            <div key={draft.id} className="draft-card">
              <div className="draft-header">
                <div className="platform-tag font-bold">
                  {draft.platform.toUpperCase()} • {draft.variant_type.toUpperCase()}
                </div>
                <div className="badge-group">
                  <span
                    className={`score-badge ${
                      draft.quality_score >= 0.8 ? "pass" : "warn"
                    }`}
                  >
                    Quality: {(draft.quality_score * 100).toFixed(0)}%
                  </span>
                  <span className={`status-tag ${draft.status}`}>{draft.status}</span>
                </div>
              </div>

              <h4 className="draft-title">{draft.title}</h4>
              <div className={editingId === draft.id ? "draft-body-box is-editing" : "draft-body-box"}>
                {editingId === draft.id ? (
                  <div className="flex flex-col gap-2">
                    <textarea
                      className="draft-edit-textarea"
                      rows={12}
                      value={editBody}
                      onChange={(e) => setEditBody(e.target.value)}
                    />
                    
                    {experiments.length > 0 && (
                      <div className="flex gap-2">
                        <select 
                          className="p-1 border rounded"
                          value={editExperimentId || ""}
                          onChange={(e) => setEditExperimentId(Number(e.target.value) || undefined)}
                        >
                          <option value="">No Experiment</option>
                          {experiments.map(exp => (
                            <option key={exp.id} value={exp.id}>{exp.name}</option>
                          ))}
                        </select>
                        <select
                          className="p-1 border rounded"
                          value={editExperimentVariant}
                          onChange={(e) => setEditExperimentVariant(e.target.value)}
                        >
                          <option value="">Variant...</option>
                          <option value="A">Variant A</option>
                          <option value="B">Variant B</option>
                        </select>
                      </div>
                    )}
                    
                    <div className="flex gap-2">
                      <button className="primary-button small" onClick={() => void handleSaveEdit(draft.id)}>Save</button>
                      <button className="secondary-button small" onClick={() => setEditingId(null)}>Cancel</button>
                    </div>
                  </div>
                ) : (
                  <>
                    <pre>{draft.body}</pre>
                    {draft.experiment_id && (
                      <div className="mt-2 text-xs bg-purple-100 text-purple-800 p-1 rounded inline-block">
                        🧪 Experiment: {experiments.find(e => e.id === draft.experiment_id)?.name} ({draft.experiment_variant})
                      </div>
                    )}
                    {draft.image_path && (
                      <button
                        type="button"
                        className="draft-has-image-button"
                        onClick={() => setImagePreviewDraftId(draft.id)}
                      >
                        <ImageIcon size={15} />
                        Image attached · View full screen
                      </button>
                    )}
                    <button 
                      className="text-blue-500 text-xs mt-2 underline"
                      onClick={() => {
                        setEditingId(draft.id);
                        setEditBody(draft.body);
                        setEditExperimentId(draft.experiment_id);
                        setEditExperimentVariant(draft.experiment_variant || "");
                      }}
                    >
                      Edit Draft
                    </button>
                  </>
                )}
              </div>

              {/* Quality Warnings */}
              {draft.warnings && draft.warnings.length > 0 && (
                <div className="warnings-box">
                  <AlertTriangle size={15} />
                  <div>
                    {draft.warnings.map((w, idx) => (
                      <p key={idx}>{w}</p>
                    ))}
                  </div>
                </div>
              )}

              {/* Card Footer Actions */}
              <div className="card-actions-bar">
                <button
                  type="button"
                  className="secondary-button small"
                  onClick={() => handleCopyClipboard(draft)}
                >
                  <Copy size={13} /> {copiedId === draft.id ? "Copied!" : "Copy to Clipboard"}
                </button>

                <button
                  type="button"
                  className="secondary-button small"
                  onClick={() => void handleRecheckQuality(draft.id)}
                >
                  <ShieldCheck size={13} /> Check Quality
                </button>
                
                <div className="draft-image-upload">
                  <label className="secondary-button small cursor-pointer">
                    <input
                      type="file"
                      accept="image/*"
                      className="hidden"
                      disabled={uploadingId !== null}
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) void handleImageUpload(draft.id, file);
                        e.currentTarget.value = "";
                      }}
                    />
                    <ImageIcon size={13} />
                    {uploadingId === draft.id ? "Uploading..." : "Add Image"}
                  </label>
                  {uploadingId === draft.id && uploadProgress !== null && (
                    <div className="draft-image-progress">
                      <span>Uploading image: {uploadProgress}%</span>
                      <progress
                        aria-label="Image upload progress"
                        max={100}
                        value={uploadProgress}
                      />
                    </div>
                  )}
                </div>

                {draft.status === "draft" && (
                  <button
                    type="button"
                    className="primary-button small"
                    onClick={() => void handleStatusChange(draft.id, "in_review")}
                  >
                    Submit for Review
                  </button>
                )}

                {draft.status === "in_review" && (
                  <>
                    <button
                      type="button"
                      className="primary-button small approve-btn"
                      onClick={() => void handleStatusChange(draft.id, "approved")}
                    >
                      <CheckCircle2 size={13} /> Approve
                    </button>
                    <button
                      type="button"
                      className="secondary-button small"
                      onClick={() => void handleStatusChange(draft.id, "rejected")}
                    >
                      Reject
                    </button>
                  </>
                )}

                {draft.status === "approved" && (
                  <>
                    <div className="flex gap-2 items-center ml-auto">
                      <input 
                        type="datetime-local" 
                        className="text-xs p-1 border rounded"
                        value={scheduleTime}
                        onChange={(e) => setScheduleTime(e.target.value)}
                      />
                      <button
                        type="button"
                        className="primary-button small"
                        onClick={() => void handleSchedule(draft)}
                      >
                        <CalendarDays size={13} /> Schedule
                      </button>
                      <button
                        type="button"
                        className="secondary-button small"
                        onClick={() => void handleManualPublish(draft.id)}
                      >
                        <Send size={13} /> {draft.platform === "x" ? "Publish via X API" : "Publish now"}
                      </button>
                    </div>
                    {draft.platform === "x" && (
                      <div className="manual-x-actions">
                        <a
                          className="secondary-button small"
                          href="https://x.com/compose/post"
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          <ExternalLink size={13} /> Open X to post
                        </a>
                        <button
                          type="button"
                          className="secondary-button small"
                          onClick={() => {
                            setManualXDraft(draft);
                            setManualXUrl("");
                          }}
                        >
                          <CheckCircle2 size={13} /> I posted this on X
                        </button>
                      </div>
                    )}
                  </>
                )}
                {draft.status !== "scheduled" && draft.status !== "published" && (
                  <button
                    type="button"
                    className="secondary-button small danger-button"
                    onClick={() => void handleDeleteDraft(draft)}
                    disabled={deletingDraftId === draft.id}
                  >
                    <Trash2 size={13} />
                    {deletingDraftId === draft.id ? "Deleting..." : "Delete draft"}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      {hasMoreDrafts && (
        <button
          type="button"
          className="secondary-button margin-top"
          onClick={() => void loadMoreDrafts()}
          disabled={loadingMoreDrafts}
        >
          {loadingMoreDrafts ? "Loading drafts..." : "Load more drafts"}
        </button>
      )}
      {imagePreviewDraftId !== null && (
        <DraftImageViewer
          draftId={imagePreviewDraftId}
          onClose={() => setImagePreviewDraftId(null)}
        />
      )}
      {manualXDraft && (
        <div className="manual-x-modal-backdrop">
          <section
            className="manual-x-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="manual-x-title"
          >
            <button
              type="button"
              className="manual-x-modal-close"
              onClick={() => setManualXDraft(null)}
              aria-label="Close confirmation"
              disabled={confirmingManualX}
            >
              <X size={18} />
            </button>
            <span className="manual-x-modal-kicker">MANUAL X POST</span>
            <h2 id="manual-x-title">Nice work. Add the post link.</h2>
            <p>
              Paste the URL of the post you just published. Canta will link it to “{manualXDraft.title}”
              and make it available for manual metrics in Analytics.
            </p>
            <label htmlFor="manual-x-post-url">X post URL</label>
            <input
              id="manual-x-post-url"
              type="url"
              value={manualXUrl}
              onChange={(event) => setManualXUrl(event.target.value)}
              placeholder="https://x.com/yourname/status/123456789"
              autoFocus
              disabled={confirmingManualX}
            />
            <div className="manual-x-modal-hint">
              Confirm only after the post is live. This records your confirmation; it does not verify the post with X.
            </div>
            <div className="manual-x-modal-actions">
              <button
                type="button"
                className="secondary-button small"
                onClick={() => setManualXDraft(null)}
                disabled={confirmingManualX}
              >
                Not yet
              </button>
              <button
                type="button"
                className="primary-button small"
                onClick={() => void handleConfirmManualX()}
                disabled={!manualXUrl.trim() || confirmingManualX}
              >
                {confirmingManualX ? "Recording..." : "Confirm post"}
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
