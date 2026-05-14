import { useState, useEffect } from "react";
import { useNavigate, useParams, Link, useSearchParams } from "react-router-dom";
import { postsApi, seriesApi } from "../api/client";

const PLATFORMS = ["youtube", "instagram", "twitter", "tiktok", "linkedin"];
const STATUSES = ["draft", "scheduled", "published", "failed"];

export default function PostEdit() {
  const { id } = useParams();
  const [searchParams] = useSearchParams();
  const seriesIdFromQuery = searchParams.get("series_id");

  // When creating a new post the route is `/posts/new`, which does not
  // provide an `id` param. Treat both an absent `id` and the literal
  // string "new" as the "new post" case so we don't call the detail
  // endpoint with an invalid path parameter.
  const isNew = !id || id === "new";
  const navigate = useNavigate();
  const [loading, setLoading] = useState(!isNew);
  const [seriesBoot, setSeriesBoot] = useState(!!(isNew && seriesIdFromQuery));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [seriesContext, setSeriesContext] = useState(null);
  const [suggestedPosition, setSuggestedPosition] = useState(0);
  const [form, setForm] = useState({
    title: "",
    platform: "youtube",
    scheduled_at: "",
    status: "draft",
    series_position: "",
  });

  useEffect(() => {
    if (!isNew || !seriesIdFromQuery) return;
    let cancelled = false;
    (async () => {
      try {
        const [series, memberPosts] = await Promise.all([
          seriesApi.get(seriesIdFromQuery),
          postsApi.list({ series_id: seriesIdFromQuery }),
        ]);
        if (cancelled) return;

        const positions = memberPosts
          .map(p => p.series_position)
          .filter(n => typeof n === "number" && !Number.isNaN(n));
        const next = positions.length === 0 ? 0: Math.max(...positions) + 1;
        setSeriesContext(series);
        setSuggestedPosition(next);
        setForm((f) => ({
          ...f,
          series_position: String(next),
        }))
        setSeriesBoot(false);
      }  catch {
        if (!cancelled) {
          setError("Series not found or could not load posts.");
          setSeriesBoot(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [isNew, seriesIdFromQuery]);

  useEffect(() => {
    if (isNew) return;
    postsApi
      .get(id)
      .then((p) => {
        setForm({
          title: p.title,
          platform: p.platform,
          scheduled_at: p.scheduled_at
            ? new Date(p.scheduled_at).toISOString().slice(0, 16)
            : "",
          status: p.status,
          series_position: p.series_position !== null && p.series_position !== undefined
            ? String(p.series_position)
            : "",
        });
        if (p.series_id) {
          seriesApi.get(p.series_id)
            .then(s => setSeriesContext(s))
            .catch(() => {});
        }
      })
      .catch(() => setError("Post not found"))
      .finally(() => setLoading(false));
  }, [id, isNew]);

  const schedulePattern = seriesContext?.schedule_payload?.pattern || "manual";
  const seriesLocksSchedule =
    !!seriesContext &&
    schedulePattern !== "manual" &&
    ((isNew && !!seriesIdFromQuery) || (!isNew));

  const needsSeriesPosition =
    isNew &&
    seriesIdFromQuery &&
    seriesContext &&
    schedulePattern &&
    schedulePattern !== "manual";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    const payload = {
      title: form.title,
      platform: form.platform,
      status: form.status,
    };
    if (!seriesLocksSchedule) {
      payload.scheduled_at = form.scheduled_at
        ? new Date(form.scheduled_at).toISOString()
        : null;
    }

    if (isNew && seriesIdFromQuery) {
      // creating post for a series
      payload.series_id = seriesIdFromQuery;

      const pos = parseInt(form.series_position, 10);
      if (needsSeriesPosition) {
        if (Number.isNaN(pos)) {
          setError("Series position must be a number.");
          setSaving(false);
          return;
        }
        payload.series_position = pos;
      } else if (schedulePattern === "manual" && form.series_position.trim() !== "") {
        if (!Number.isNaN(pos)) {
          payload.series_position = pos;
        }
      }
    }

    try {
      if (isNew) {
        const created = await postsApi.create(payload);
        if (seriesIdFromQuery) {
          navigate(`/series/${seriesIdFromQuery}`, { replace: true });
        } else {
          navigate(`/posts/${created.id}/edit`, {replace: true });
        }
      } else {
        await postsApi.update(id, payload);
        if (seriesIdFromQuery) {
          navigate(`/series/${seriesIdFromQuery}`, { replace: true });
        } else {
          navigate("/", { replace: true });
        }
      }
    } catch (err) {
      setError(err.message || "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const backTo = seriesIdFromQuery ? `/series/${seriesIdFromQuery}` : "/";
  if (loading || seriesBoot) return <div className="loading">Loading…</div>;

  return (
    <div className="post-edit-page">
      <div className="page-header">
        <h1>{isNew ? "New post" : "Edit post"}</h1>
        <Link to={backTo} className="btn">Back to list</Link>
      </div>
      <form onSubmit={handleSubmit} className="post-form">
        {error && <div className="error">{error}</div>}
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
          >
            {PLATFORMS.map((pl) => (
              <option key={pl} value={pl}>{pl}</option>
            ))}
          </select>
        </label>
        {!seriesLocksSchedule ? (
          <label>
            Scheduled at (optional)
            <input
              type="datetime-local"
              value={form.scheduled_at}
              onChange={(e) => setForm((f) => ({ ...f, scheduled_at: e.target.value }))}
            />
          </label>
        ) : (
          <p className="field-hint muted">
            Schedule time for this post comes from the series ({schedulePattern}); it is not edited here.
          </p>
        )}
        { isNew && seriesIdFromQuery && (
          <label>
            Series position
            <input
              type="number"
              min={0}
              step={1}
              value={form.series_position}
              onChange={(e) => setForm((f) => ({ ...f, series_position: e.target.value }))}
              required={!!needsSeriesPosition}
              placeholder={String(suggestedPosition)}
              />
              {needsSeriesPosition && (
                <span className="field-hint muted">
                  Required for {schedulePattern} series; suggested next slot: {suggestedPosition}
                </span>
              )}
          </label>
        )}
        <label>
          Status
          <select
            value={form.status}
            onChange={(e) => setForm((f) => ({ ...f, status: e.target.value }))}
          >
            {STATUSES.map((s) => (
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
