import { useEffect, useState } from "react";
import { format } from "date-fns";
import { Link, useParams } from "react-router-dom";
import { postsApi, seriesApi } from "../../api/client";

export default function SeriesDetail() {
	const { id } = useParams();
	const [error, setError] = useState("");
	const [series, setSeries] = useState(null);
	const [posts, setPosts] = useState([]);
	const [loading, setLoading] = useState(true);

	useEffect(() => {
		let cancelled = false;
		// I had to add the disable-next-line because I need to reset the error state before the effect runs.
		// eslint-disable-next-line react-hooks/set-state-in-effect
		setError("");

		Promise.all([
			seriesApi.get(id),
			postsApi.list({ series_id: id }),
		])
		.then(([series, posts]) => {
			if (!cancelled) {
				setSeries(series);
				setPosts(posts);
			}
		})
		.catch(() => {
			if (!cancelled) setError("Series not found or could not load posts.");
		})
		.finally(() => {
			if (!cancelled) setLoading(false);
		});

		return () => {
			cancelled = true;
		};
	}, [id]);

	if (loading) return <div className="loading">Loading series…</div>;
	if (error || !series) {
		return (
			<div className="series-page">
				<p className="error">{ error || "Series not found" }</p>
				<Link to="/series" className="btn">Back to Series</Link>
			</div>
		)
	}

	const pattern = series.schedule_payload?.pattern || '-';

	return (
		<div className="series-list-page">
			<nav className="breadcrumbs">
				<Link to="/series">Series</Link>
				<span aria-hidden="true"> / </span>
				<span>{ series.title }</span>
			</nav>

			<div className="page-header">
				<div>
					<h1>{series.title}</h1>
					<p className="series-meta muted">
						Starts <strong>{format(new Date(series.starts_at), "MMM d, yyyy HH:mm")}</strong> * Schedule: <strong>{pattern}</strong>
					</p>
				</div>

				<div className="page-header-actions">
					<Link
						to={`/posts/new?series_id=${id}`}
						className="btn primary"
					>
						Add post to series
					</Link>
					<Link
						to="/series"
						className="btn"
					>
						All Series
					</Link>
				</div>
			</div>

			<details className="series-payload">
				<summary>Schedule payload (JSON)</summary>
				<pre className="series-payload-pre">
					{ JSON.stringify(series.schedule_payload, null, 2) }
				</pre>
			</details>

			<h2 className="subsection-title">Posts in this series</h2>
			<div className="table-wrap">
				<table className="series-posts-table">
					<thead>
						<tr>
							<th>Position</th>
							<th>Title</th>
							<th>Platform</th>
							<th>Scheduled</th>
							<th>Status</th>
							<th></th>
						</tr>
					</thead>
					<tbody>
						{ posts.length === 0
							? (
								<tr>
									<td colSpan={6}>
										No posts in this series yet.<br />
										<Link
											to={`/posts/new?series_id=${id}`}
											className="btn small"
										>
											<span aria-hidden="true">+</span>
											Add the first post
										</Link>
									</td>
								</tr>
							)
							: (
								[...posts]
									.sort((a, b) => {
										const ap = a.series_position ?? 9999;
										const bp = b.series_position ?? 9999;
										if (ap !== bp) return ap - bp;
										return a.id - b.id;
									})
									.map((post) => (
										<tr key={post.id}>
											<td>{ post.series_position ?? '-' }</td>
											<td>{ post.title }</td>
											<td>
												<span className="platform">
													{post.platform}
												</span>
											</td>
											<td>
												{ post.scheduled_at ? format(new Date(post.scheduled_at), "MMM d, yyyy HH:mm") : '—' }
											</td>
											<td>
												<span className={`status status-${post.status}`}>{post.status}</span>
											</td>
											<td>
												<Link to={`/posts/${post.id}/edit`} className="btn small">Edit</Link>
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
