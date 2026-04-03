import { useState, useEffect } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { postsApi, seriesApi } from "../api/client";

const PLATFORMS = ["youtube", "instagram", "twitter", "tiktok", "linkedin"];
const STATUSES = ["draft", "scheduled", "published", "failed"];

export default function PostEdit() {
  const { id } = useParams();
  // When creating a new post the route is `/posts/new`, which does not
  // provide an `id` param. Treat both an absent `id` and the literal
  // string "new" as the "new post" case so we don't call the detail
  // endpoint with an invalid path parameter.
  const isNew = !id || id === "new";
  const navigate = useNavigate();
  const [loading, setLoading] = useState(!isNew);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [seriesInfo, setSeriesInfo] = useState(null); // { start_date, platform }
  const [dateWarning, setDateWarning] = useState("");
  const [platformPosts, setPlatformPosts] = useState([]); // other posts on same platform
  const [form, setForm] = useState({
    title: "",
    platform: "youtube",
    scheduled_at: "",
    status: "draft",
  });

  useEffect(() => {
    if (isNew) return;
    postsApi
      .get(id)
      .then(async (p) => {
        setForm({
          title: p.title,
          platform: p.platform,
          scheduled_at: p.scheduled_at ? p.scheduled_at.slice(0, 16) : "",
          status: p.status,
        });
        if (p.series_id) {
          const series = await seriesApi.get(p.series_id);
          setSeriesInfo({
            start_date: series.start_date.slice(0, 16),
            platform: series.platform,
          });
        }
      })
      .catch(() => setError("Post not found"))
      .finally(() => setLoading(false));
  }, [id, isNew]);

  // Fetch other posts on the same platform for 15-min gap validation
  useEffect(() => {
    let cancelled = false;
    postsApi.list({ platform: form.platform }).then((posts) => {
      if (!cancelled) {
        // Exclude the current post being edited
        setPlatformPosts(posts.filter((p) => p.id !== Number(id) && p.scheduled_at));
      }
    }).catch(() => {});
    return () => { cancelled = true; };
  }, [form.platform, id]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    // Validate 15-minute platform gap client-side
    if (form.scheduled_at) {
      const selected = new Date(form.scheduled_at);
      for (const p of platformPosts) {
        const diff = Math.abs(selected - new Date(p.scheduled_at)) / 60000;
        if (diff < 15) {
          setError(`Scheduled time is within 15 minutes of "${p.title}" — posts on the same platform must be at least 15 minutes apart.`);
          return;
        }
      }
    }

    // Validate series start_date constraint client-side
    if (seriesInfo && form.scheduled_at) {
      const selected = new Date(form.scheduled_at);
      const startDate = new Date(seriesInfo.start_date);
      if (selected < startDate) {
        setError("Scheduled time cannot be before the series start date");
        return;
      }
    }

    setSaving(true);
    const payload = {
      title: form.title,
      platform: form.platform,
      status: form.status,
      scheduled_at: form.scheduled_at || null,
    };
    try {
      if (isNew) {
        const created = await postsApi.create(payload);
        navigate(`/posts/${created.id}/edit`, { replace: true });
      } else {
        await postsApi.update(id, payload);
        navigate("/");
      }
    } catch (err) {
      setError(err.message || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="loading">Loading…</div>;

  const inSeries = !!seriesInfo;
  const allowedStatuses = inSeries ? ["scheduled", "published", "failed"] : STATUSES;

  return (
    <div className="post-edit-page">
      <div className="page-header">
        <h1>{isNew ? "New post" : "Edit post"}</h1>
        <Link to="/" className="btn">Back to list</Link>
      </div>
      <form onSubmit={handleSubmit} className="post-form">
        {error && <div className="error">{error}</div>}
        {inSeries && (
          <p className="series-notice">
            This post belongs to a series. Platform is locked and scheduling is limited to after the series start date.
          </p>
        )}
        <label>
          Title
          <input
            type="text"
            value={form.title}
            onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
            required
            placeholder="Post title"
          />
        </label>
        <label>
          Platform
          <select
            value={form.platform}
            onChange={(e) => setForm((f) => ({ ...f, platform: e.target.value }))}
            disabled={inSeries}
          >
            {PLATFORMS.map((pl) => (
              <option key={pl} value={pl}>{pl}</option>
            ))}
          </select>
        </label>
        <label>
          Scheduled at {inSeries ? "(after series start date)" : "(optional)"}
          <input
            type="datetime-local"
            value={form.scheduled_at}
            onChange={(e) => {
              let value = e.target.value;
              if (inSeries && value && value < seriesInfo.start_date) {
                value = seriesInfo.start_date;
                setDateWarning("⚠ Time adjusted to series start date — the earliest allowed time.");
              } else {
                setDateWarning("");
              }
              setForm((f) => ({ ...f, scheduled_at: value }));
            }}
            min={inSeries ? seriesInfo.start_date : undefined}
          />
          {dateWarning && <span className="date-warning">{dateWarning}</span>}
        </label>
        <label>
          Status
          <select
            value={form.status}
            onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}
          >
            {allowedStatuses.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </label>
        <div className="form-actions">
          <button type="submit" disabled={saving} className="btn primary">
            {saving ? "Saving…" : isNew ? "Create" : "Save"}
          </button>
          {!isNew && (
            <Link to="/" className="btn">Cancel</Link>
          )}
        </div>
      </form>
    </div>
  );
}
