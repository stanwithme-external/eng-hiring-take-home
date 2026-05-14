import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { seriesApi } from "../../api/client";
import { validateSchedulePayload } from "./util/validateSchedulePayload";

export default function SeriesNew() {
	const navigate = useNavigate();
	const [saving, setSaving] = useState(false);
	const [error, setError] = useState("");
	const [form, setForm] = useState({
		title: "",
		starts_at: "",
		pattern: "manual",
		relativeStyle: "interval",
		relativeIntervalMinutes: "60",
		relativeOffsets: "0, 86400",
		dailyTime: "09:00",
		weeklyWeekday: 0,
		weeklyTime: "09:00",
	});

	const handleSubmit = async (e) => {
		e.preventDefault();
		setError("");
		setSaving(true);

		try {
			const schedulePayload = validateSchedulePayload(form.pattern, form);
			const created = await seriesApi.create({
				title: form.title.trim(),
				starts_at: new Date(form.starts_at).toISOString(),
				schedule_payload: schedulePayload,
			});

			navigate(`/series/${created.id}`, { replace: true });
		} catch (err) {
			setError(err.message || "Save failed");
		} finally {
			setSaving(false);
		}
	}

	return (
		<div className="series-page">
			<div className="page-header">
				<h1>New Series</h1>
				<Link to="/series" className="btn">Cancel</Link>
			</div>
			<form onSubmit={handleSubmit} className="series-form">
				{error && <div className="error">{error}</div>}
				<label>
					Title
					<input
						type="text"
						value={form.title}
						onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
						required
						placeholder="Series title"
					/>
				</label>
				<label>
					Series Starts At
					<input
						type="datetime-local"
						value={form.starts_at}
						onChange={(e) => setForm((f) => ({ ...f, starts_at: e.target.value }))}
						required
						placeholder="Series starts at"
					/>
				</label>
				<label>
					Schedule Pattern
					<select
						value={form.pattern}
						onChange={(e) => setForm((f) => ({ ...f, pattern: e.target.value }))}
						required
					>
						<option value="manual">Manual</option>
						<option value="relative">Relative</option>
						<option value="daily">Daily</option>
						<option value="weekly">Weekly</option>
					</select>
				</label>
				{
					form.pattern === "relative" && (
						<>
							<label>
								Relative spacing
								<select
									value={form.relativeStyle}
									onChange={(e) => setForm((f) => ({ ...f, relativeStyle: e.target.value }))}
								>
									<option value="interval">Even interval (minutes)</option>
									<option value="offsets">Custom offsets (seconds, comma-separated)</option>
								</select>
							</label>
							{form.relativeStyle === "interval" ? (
								<label>
									Minutes between posts
									<input
										type="number"
										min={15}
										step={1}
										value={form.relativeIntervalMinutes}
										onChange={(e) => setForm((f) => ({ ...f, relativeIntervalMinutes: e.target.value }))}
										required
									/>
									<span className="field-hint muted">
										Post at position N is N × this many minutes after series start (minimum 15 minutes, matching same-platform spacing).
									</span>
								</label>
							) : (
								<label>
									Offsets (seconds from series start, comma-separated)
									<input
										type="text"
										value={form.relativeOffsets}
										onChange={(e) => setForm((f) => ({ ...f, relativeOffsets: e.target.value }))}
										required
									/>
								</label>
							)}
						</>
					)
				}
				{
					form.pattern === "daily" && (
						<label>
							Time (24h HH:MM)
							<input
								type="text"
								value={form.dailyTime}
								onChange={(e) => setForm((f) => ({ ...f, dailyTime: e.target.value }))}
							/>
						</label>
					)
				}
				{
					form.pattern === "weekly" && (
						<>
							<label>
								Weekday
								<select
									value={form.weeklyWeekday}
									onChange={(e) => setForm((f) => ({ ...f, weeklyWeekday: e.target.value }))}
									required
								>
									<option value="0">Monday</option>
									<option value="1">Tuesday</option>
									<option value="2">Wednesday</option>
									<option value="3">Thursday</option>
								
									<option value="5">Friday</option>
									<option value="6">Saturday</option>
									<option value="7">Sunday</option>
								</select>
							</label>
							<label>
								Time (24h HH:MM)
								<input
									type="text"
									value={form.weeklyTime}
									onChange={(e) => setForm((f) => ({ ...f, weeklyTime: e.target.value }))}
									required
								/>
							</label>
						</>
					)
				}
				<div className="form-actions">
					<button
						type="submit"
						disabled={saving}
						className="btn primary"
					>
						{saving ? "Saving…" : "Create Series"}
					</button>
				</div>
			</form>
		</div>
	);
}
