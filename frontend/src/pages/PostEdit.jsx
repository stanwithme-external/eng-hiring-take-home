import { useState, useEffect } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { postsApi } from "../api/client";
import PostFormFields from "../components/PostFormFields";

export default function PostEdit() {
  const { id } = useParams();
  const isNew = !id || id === "new";
  const navigate = useNavigate();
  const [loading, setLoading] = useState(!isNew);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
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
      .then((p) => {
        setForm({
          title: p.title,
          platform: p.platform,
          // Slice the raw ISO string instead of going through new Date(), which
          // would treat a timezone-naive backend value as local time and shift it.
          scheduled_at: p.scheduled_at
            ? p.scheduled_at.replace(" ", "T").slice(0, 16)
            : "",
          status: p.status,
        });
      })
      .catch(() => setError("Post not found"))
      .finally(() => setLoading(false));
  }, [id, isNew]);

  const handleChange = (field, value) => setForm((f) => ({ ...f, [field]: value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSaving(true);
    const payload = {
      title: form.title,
      platform: form.platform,
      status: form.status,
      scheduled_at: form.scheduled_at ? new Date(form.scheduled_at + "Z").toISOString() : null,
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

  return (
    <div className="post-edit-page">
      <div className="page-header">
        <h1>{isNew ? "New post" : "Edit post"}</h1>
        <Link to="/" className="btn">
          Back to list
        </Link>
      </div>
      <form onSubmit={handleSubmit} className="post-form">
        {error && <div className="error">{error}</div>}
        <PostFormFields form={form} onChange={handleChange} disabled={saving} />
        <div className="form-actions">
          <button type="submit" disabled={saving} className="btn primary">
            {saving ? "Saving…" : isNew ? "Create" : "Save"}
          </button>
          {!isNew && (
            <Link to="/" className="btn">
              Cancel
            </Link>
          )}
        </div>
      </form>
    </div>
  );
}
