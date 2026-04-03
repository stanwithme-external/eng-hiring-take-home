import { useState, useEffect } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { seriesApi, postsApi } from "../api/client";
import { format } from "date-fns";

export default function SeriesDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [series, setSeries] = useState(null);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState("");
  const [allSeriesNames, setAllSeriesNames] = useState([]);
  const [nameError, setNameError] = useState("");

  useEffect(() => {
    seriesApi
      .get(id)
      .then(setSeries)
      .catch(() => {})
      .finally(() => setLoading(false));
    seriesApi.list().then((list) => setAllSeriesNames(list)).catch(() => {});
  }, [id]);

  const handleDelete = async () => {
    if (!window.confirm("Delete this series? Posts will be kept as standalone.")) return;
    await seriesApi.delete(id);
    navigate("/series");
  };

  const handleDeletePost = async (post) => {
    if (!window.confirm(`Delete "${post.title}"?`)) return;
    await postsApi.delete(post.id);
    // If that was the last post, the series is auto-deleted
    if (series.posts.length <= 1) {
      navigate("/series");
    } else {
      const updated = await seriesApi.get(id);
      setSeries(updated);
    }
  };

  if (loading) return <div className="loading">Loading series…</div>;
  if (!series) return <div className="error">Series not found</div>;

  return (
    <div className="posts-list-page">
      <div className="page-header">
        {editing ? (
          <div>
            <input
              type="text"
              value={editName}
              onChange={(e) => {
                setEditName(e.target.value);
                const trimmed = e.target.value.trim();
                if (trimmed && trimmed !== series.name && allSeriesNames.some((s) => s.name === trimmed && s.platform === series.platform && s.id !== series.id)) {
                  setNameError("A series with this name already exists on this platform");
                } else {
                  setNameError("");
                }
              }}
              onBlur={async () => {
                if (editName.trim() && editName.trim() !== series.name && !nameError) {
                  const updated = await seriesApi.update(id, { name: editName.trim() });
                  setSeries(updated);
                  setAllSeriesNames((prev) => prev.map((s) => s.id === series.id ? { ...s, name: editName.trim() } : s));
                }
                setEditing(false);
                setNameError("");
              }}
              onKeyDown={async (e) => {
                if (e.key === "Enter" && !nameError) e.target.blur();
                if (e.key === "Escape") { setEditing(false); setNameError(""); }
              }}
              autoFocus
              className="series-name-input"
            />
            {nameError && <span className="date-warning">{nameError}</span>}
          </div>
        ) : (
          <h1 onClick={() => { setEditName(series.name); setEditing(true); }} style={{ cursor: "pointer" }} title="Click to rename">
            {series.name}
          </h1>
        )}
        <button className="btn" onClick={handleDelete}>Delete series</button>
      </div>
      <p style={{ color: "#6b7280", marginTop: 0 }}>
        <span className="platform">{series.platform}</span> &middot;{" "}
        Starts {format(new Date(series.start_date), "MMM d, yyyy HH:mm")} &middot;{" "}
        {series.post_count} posts
      </p>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Scheduled</th>
              <th>Status</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {series.posts.map((p) => (
              <tr key={p.id}>
                <td>{p.title}</td>
                <td>
                  {p.scheduled_at
                    ? format(new Date(p.scheduled_at), "MMM d, yyyy HH:mm")
                    : "—"}
                </td>
                <td><span className={`status status-${p.status}`}>{p.status}</span></td>
                <td>
                  <Link to={`/posts/${p.id}/edit`} className="btn small">Edit</Link>
                  <button className="btn small" onClick={() => handleDeletePost(p)} style={{ marginLeft: "0.5rem" }}>Delete</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
