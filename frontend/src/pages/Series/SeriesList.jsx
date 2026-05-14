import { useState, useEffect } from "react";
import { format } from "date-fns";
import { Link } from "react-router-dom";

import { seriesApi } from "../../api/client";

export default function SeriesList() {
	const [series, setSeries] = useState([]);
	const [loading, setLoading] = useState(true);

	useEffect(() => {
		let cancelled = false;
		seriesApi.list().then((data) => {
			if (!cancelled) setSeries(data);
		}).catch(() => {}).finally(() => {
			if (!cancelled) setLoading(false);
		});
		return () => { cancelled = true; };
	}, []);

	if (loading) return <div className="loading">Loading series…</div>;

	return (
		<div className="series-list-page">
			<div className="page-header">
				<h1>Series</h1>
				<Link to="/series/new" className="btn primary">New Series</Link>
			</div>
			<p className="muted">
				Group posts under a schedule. Open a series to see it's posts and add new ones.
			</p>
			<div classname="table-wrap">
				<table className="series-table">
					<thead>
						<tr>
							<th>Title</th>
							<th>Starts At</th>
							<th>Schedule</th>
							<th></th>
						</tr>
					</thead>
					<tbody>
						{ series.length === 0 ? (
							<tr>
								<td colSpan={4}>No series yet. <Link to="/series/new">Create one</Link>.</td>
							</tr>
						): (
							series.map((s) => (
								<tr key={s.id}>
									<td>{s.title}</td>
									<td>{format(new Date(s.starts_at), "MMM d, yyyy HH:mm")}</td>
									<td>{s.schedule_payload?.pattern || '-'}</td>
									<td>
										<Link to={`/series/${s.id}`} className="btn small">View</Link>
									</td>
								</tr>
							))
						)}
					</tbody>
				</table>
			</div>
		</div>
	)
}