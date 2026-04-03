import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { seriesApi } from "../api/client";
import { format } from "date-fns";

export default function SeriesList() {
  const [seriesList, setSeriesList] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState({ platform: "" });

  useEffect(() => {
    let cancelled = false;
    const params = {};
    if (filter.platform) params.platform = filter.platform;
    seriesApi
      .list(params)
      .then((data) => {
        if (!cancelled) setSeriesList(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [filter.platform]);

  const handleDelete = async (id) => {
    if (!window.confirm("Delete this series? Posts will be kept as standalone.")) return;
    try {
      await seriesApi.delete(id);
      setSeriesList((prev) => prev.filter((s) => s.id !== id));
    } catch {
      // handled by api client
    }
  };

  if (loading) return <div className="loading">Loading series…</div>;

  return (
    <div className="posts-list-page">
      <div className="page-header">
        <h1>Content Series</h1>
        <Link to="/series/new" className="btn primary">New series</Link>
      </div>
      <div className="filters">
        <select
          value={filter.platform}
          onChange={(e) => setFilter((f) => ({ ...f, platform: e.target.value }))}
        >
          <option value="">All platforms</option>
          <option value="youtube">YouTube</option>
          <option value="instagram">Instagram</option>
          <option value="twitter">Twitter</option>
          <option value="tiktok">TikTok</option>
          <option value="linkedin">LinkedIn</option>
        </select>
      </div>
      <div className="table-wrap">
        <table className="posts-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Platform</th>
              <th>Start Date</th>
              <th>Posts</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {seriesList.length === 0 ? (
              <tr>
                <td colSpan={5}>No series yet. <Link to="/series/new">Create one</Link>.</td>
              </tr>
            ) : (
              seriesList.map((s) => (
                <tr key={s.id}>
                  <td><Link to={`/series/${s.id}`}>{s.name}</Link></td>
                  <td><span className="platform">{s.platform}</span></td>
                  <td>{format(new Date(s.start_date), "MMM d, yyyy HH:mm")}</td>
                  <td>{s.post_count}</td>
                  <td>
                    <button className="btn small" onClick={() => handleDelete(s.id)}>Delete</button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
