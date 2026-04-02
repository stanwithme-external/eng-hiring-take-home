import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { seriesApi, postsApi } from "../api/client";
import { format } from "date-fns";

export default function SeriesCreate() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    name: "",
    platform: "twitter",
    on_failure: "continue",
  });
  const [existingPosts, setExistingPosts] = useState([]);
  const [selectedPostIds, setSelectedPostIds] = useState(new Set());
  const [search, setSearch] = useState("");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  // Fetch existing posts when platform changes
  useEffect(() => {
    let cancelled = false;
    postsApi
      .list({ platform: form.platform })
      .then((posts) => {
        if (!cancelled) {
          const available = posts
            .filter((p) => !p.series_id && p.status === "scheduled")
            .sort((a, b) => new Date(a.scheduled_at) - new Date(b.scheduled_at));
          setExistingPosts(available);
          setSelectedPostIds(new Set());
          setSearch("");
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [form.platform]);

  const togglePostSelection = (postId) => {
    setSelectedPostIds((prev) => {
      const next = new Set(prev);
      if (next.has(postId)) next.delete(postId);
      else next.add(postId);
      return next;
    });
  };

  const filteredPosts = existingPosts.filter((p) =>
    p.title.toLowerCase().includes(search.toLowerCase())
  );

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);

    if (selectedPostIds.size === 0) {
      setError("Select at least one post");
      return;
    }

    setSubmitting(true);
    try {
      await seriesApi.create({
        name: form.name,
        platform: form.platform,
        on_failure: form.on_failure,
        existing_post_ids: [...selectedPostIds],
      });
      navigate("/series");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="post-edit-page">
      <div className="page-header">
        <h1>Create Series</h1>
      </div>
      <form className="post-form series-form" onSubmit={handleSubmit}>
        {error && <div className="error">{error}</div>}

        <label>
          Name
          <input
            type="text"
            required
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
          />
        </label>

        <label>
          Platform
          <select
            value={form.platform}
            onChange={(e) => setForm((f) => ({ ...f, platform: e.target.value }))}
          >
            <option value="youtube">YouTube</option>
            <option value="instagram">Instagram</option>
            <option value="twitter">Twitter</option>
            <option value="tiktok">TikTok</option>
            <option value="linkedin">LinkedIn</option>
          </select>
        </label>

        <label className="toggle-label">
          <input
            type="checkbox"
            checked={form.on_failure === "pause"}
            onChange={(e) =>
              setForm((f) => ({ ...f, on_failure: e.target.checked ? "pause" : "continue" }))
            }
          />
          Pause on failure
        </label>

        <div className="series-posts-section">
          <div className="series-posts-header">
            <strong>Select Posts</strong>
            <span className="selected-count">{selectedPostIds.size} selected</span>
          </div>
          <input
            type="text"
            className="post-search-input"
            placeholder="Search posts by title…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {existingPosts.length === 0 ? (
            <p className="empty-hint">No scheduled posts on this platform</p>
          ) : filteredPosts.length === 0 ? (
            <p className="empty-hint">No posts match your search</p>
          ) : (
            <div className="existing-posts-list">
              {filteredPosts.map((p) => (
                <label key={p.id} className="existing-post-item">
                  <input
                    type="checkbox"
                    checked={selectedPostIds.has(p.id)}
                    onChange={() => togglePostSelection(p.id)}
                  />
                  <span className="existing-post-title">{p.title}</span>
                  <span className="existing-post-date">
                    {format(new Date(p.scheduled_at), "MMM d, yyyy HH:mm")}
                  </span>
                </label>
              ))}
            </div>
          )}
        </div>

        <div className="form-actions">
          <button type="submit" className="btn primary" disabled={submitting}>
            {submitting ? "Creating…" : "Create Series"}
          </button>
          <button type="button" className="btn" onClick={() => navigate("/series")}>Cancel</button>
        </div>
      </form>
    </div>
  );
}
