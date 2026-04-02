import { useState, useEffect } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { seriesApi } from "../api/client";
import { format } from "date-fns";

export default function SeriesDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [series, setSeries] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    seriesApi
      .get(id)
      .then(setSeries)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [id]);

  const handleDelete = async () => {
    if (!window.confirm("Delete this series and all its posts?")) return;
    await seriesApi.delete(id);
    navigate("/series");
  };

  if (loading) return <div className="loading">Loading series…</div>;
  if (!series) return <div className="error">Series not found</div>;

  return (
    <div className="posts-list-page">
      <div className="page-header">
        <h1>{series.name}</h1>
        <button className="btn" onClick={handleDelete}>Delete series</button>
      </div>
      <p style={{ color: "#6b7280", marginTop: 0 }}>
        <span className="platform">{series.platform}</span> &middot;{" "}
        Starts {format(new Date(series.start_date), "MMM d, yyyy HH:mm")} &middot;{" "}
        {series.post_count} posts &middot;{" "}
        On failure: <strong>{series.on_failure}</strong>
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
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
