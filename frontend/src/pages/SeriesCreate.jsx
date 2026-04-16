import { useState, useEffect, useMemo } from "react";
import { useNavigate, Link } from "react-router-dom";
import { postsApi, seriesApi } from "../api/client";
import PostFormFields from "../components/PostFormFields";

const PLATFORMS = ["youtube", "instagram", "twitter", "tiktok", "linkedin"];
const FIFTEEN_MIN_MS = 15 * 60 * 1000;

// ─── Helpers ──────────────────────────────────────────────────────────────────

/** Convert a Date to a datetime-local string in UTC (YYYY-MM-DDTHH:MM). */
function toLocalInput(date) {
  return date.toISOString().slice(0, 16);
}

/**
 * Parse any datetime string as a UTC millisecond timestamp.
 *
 * Handles three formats we encounter:
 *   - "2026-04-22T17:05"            datetime-local (no tz) — our slot values, treat as UTC
 *   - "2026-04-22T17:00:00"         SQLite naive — treat as UTC
 *   - "2026-04-22T17:00:00Z"        explicit UTC — parse normally
 *   - "2026-04-22T17:00:00+00:00"   explicit offset — parse normally
 */
function utcMs(str) {
  if (!str) return null;
  if (str.endsWith("Z") || /[+-]\d{2}:?\d{2}$/.test(str)) {
    return new Date(str).getTime();
  }
  return new Date(str.replace(" ", "T") + "Z").getTime();
}

/** Compute a slot's default time from series start + day offset (in local time). */
function slotTime(startAt, offsetDays) {
  const d = new Date(startAt); // datetime-local string → parsed as local time
  d.setDate(d.getDate() + offsetDays);
  return toLocalInput(d); // format back in local time
}

// ─── Conflict detection ────────────────────────────────────────────────────────

/**
 * Find a scheduling conflict for a single slot.
 * Checks against already-saved posts AND other slots in this series.
 *
 * Returns { source, scheduled_at, suggestedTime } or null.
 *
 * Note: both slot.scheduled_at (datetime-local string, local time) and
 * p.scheduled_at (UTC ISO from backend) are correctly converted to UTC ms
 * via new Date() before comparison.
 */
function findConflict(existingPosts, allSlots, slotIndex, platform, scheduledAt) {
  if (!scheduledAt || !platform) return null;
  const proposed = utcMs(scheduledAt);

  const ext = existingPosts.find(
    (p) =>
      p.platform === platform &&
      p.scheduled_at &&
      Math.abs(utcMs(p.scheduled_at) - proposed) < FIFTEEN_MIN_MS
  );
  if (ext) {
    return {
      source: ext.title,
      scheduled_at: ext.scheduled_at,
      suggestedTime: toLocalInput(new Date(utcMs(ext.scheduled_at) + 16 * 60 * 1000)),
    };
  }

  const intra = allSlots.find(
    (s, i) =>
      i !== slotIndex &&
      s.platform === platform &&
      s.scheduled_at &&
      Math.abs(utcMs(s.scheduled_at) - proposed) < FIFTEEN_MIN_MS
  );
  if (intra) {
    return {
      source: `Step ${allSlots.indexOf(intra) + 1} of this series (${intra.title})`,
      scheduled_at: intra.scheduled_at,
      suggestedTime: toLocalInput(new Date(utcMs(intra.scheduled_at) + 16 * 60 * 1000)),
    };
  }

  return null;
}

// ─── Existing posts fetch ──────────────────────────────────────────────────────

async function loadExistingPosts(slots) {
  const times = slots
    .map((s) => utcMs(s.scheduled_at))
    .filter(Boolean);
  if (!times.length) return [];

  // Widen by 15 minutes on each side to capture anything that could conflict
  const fromTime = new Date(Math.min(...times) - FIFTEEN_MIN_MS).toISOString();
  const toTime = new Date(Math.max(...times) + FIFTEEN_MIN_MS).toISOString();
  const platforms = [...new Set(slots.map((s) => s.platform))];

  const results = await Promise.all(
    platforms.map((p) => postsApi.list({ platform: p, from_time: fromTime, to_time: toTime }))
  );
  return results.flat();
}

// ─── Component ────────────────────────────────────────────────────────────────

export default function SeriesCreate() {
  const navigate = useNavigate();

  const [phase, setPhase] = useState(1);
  const [presets, setPresets] = useState([]);
  const [preset, setPreset] = useState(null);
  const [seriesTitle, setSeriesTitle] = useState("");
  const [platform, setPlatform] = useState("instagram"); // global for entire series
  const [startAt, setStartAt] = useState("");
  const [slots, setSlots] = useState([]);
  const [existingPosts, setExistingPosts] = useState([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    seriesApi.getPresets().then(setPresets).catch(() => {});
  }, []);

  // ── Phase 1 ───────────────────────────────────────────────────────────────

  function selectPreset(p) {
    setPreset(p);
    setSeriesTitle(p.label);
    setPhase(2);
  }

  // ── Phase 2 ───────────────────────────────────────────────────────────────

  function buildSlots(p, start, plt) {
    return p.steps.map((step) => ({
      title: step.title,
      platform: plt,
      scheduled_at: slotTime(start, step.offset_days),
      status: "scheduled",
      step_number: step.step,
      offset_days: step.offset_days,
    }));
  }

  async function handleContinue(e) {
    e.preventDefault();
    if (!startAt) return;
    const built = buildSlots(preset, startAt, platform);
    setSlots(built);
    setPhase(3);
    try {
      setExistingPosts(await loadExistingPosts(built));
    } catch {
      setExistingPosts([]);
    }
  }

  // ── Phase 3 ───────────────────────────────────────────────────────────────

  function updateSlot(index, field, value) {
    setSlots((prev) => {
      const next = [...prev];
      next[index] = { ...next[index], [field]: value };
      return next;
    });
  }

  // Scheduling conflicts against existing posts + intra-series
  const conflicts = useMemo(
    () =>
      slots.map((slot, i) =>
        findConflict(existingPosts, slots, i, slot.platform, slot.scheduled_at)
      ),
    [slots, existingPosts]
  );

  // Chronological ordering: each slot must come strictly after the previous one
  const orderErrors = useMemo(
    () =>
      slots.map((slot, i) => {
        if (i === 0 || !slot.scheduled_at || !slots[i - 1].scheduled_at) return null;
        const curr = utcMs(slot.scheduled_at);
        const prev = utcMs(slots[i - 1].scheduled_at);
        return curr <= prev
          ? `Step ${i + 1} must be scheduled after Step ${i}`
          : null;
      }),
    [slots]
  );

  const conflictCount = conflicts.filter(Boolean).length;
  const orderErrorCount = orderErrors.filter(Boolean).length;
  const totalBlockers = conflictCount + orderErrorCount;

  // ── Submit ────────────────────────────────────────────────────────────────

  async function handleSubmit(e) {
    e.preventDefault();
    if (totalBlockers > 0) return;
    setSubmitError("");
    setSaving(true);

    const payload = {
      preset_type: preset.key,
      title: seriesTitle,
      posts: slots.map((s) => ({
        step_number: s.step_number,
        title: s.title,
        platform: s.platform,
        scheduled_at: new Date(s.scheduled_at + "Z").toISOString(),
        status: s.status,
      })),
    };

    try {
      await seriesApi.create(payload);
      navigate("/", { state: { flash: `Series "${seriesTitle}" created!` } });
    } catch (err) {
      try {
        setExistingPosts(await loadExistingPosts(slots));
      } catch {
        // best effort
      }
      setSaving(false);
    }
  }

  // ── Render ────────────────────────────────────────────────────────────────

  return (
    <div className="series-create-page">
      <div className="page-header">
        <h1>New Content Series</h1>
        <Link to="/" className="btn">Cancel</Link>
      </div>

      <div className="series-phases">
        {["Choose Template", "Configure", "Review & Adjust"].map((label, i) => (
          <div
            key={label}
            className={`series-phase-step${phase === i + 1 ? " active" : phase > i + 1 ? " done" : ""}`}
          >
            <span className="phase-num">{i + 1}</span>
            <span className="phase-label">{label}</span>
          </div>
        ))}
      </div>

      {/* ── Phase 1: Preset picker ── */}
      {phase === 1 && (
        <div className="preset-grid">
          {presets.length === 0 && <p className="loading">Loading templates…</p>}
          {presets.map((p) => (
            <button
              key={p.key}
              type="button"
              className="preset-card"
              onClick={() => selectPreset(p)}
            >
              <strong className="preset-name">{p.label}</strong>
              <ul className="preset-steps">
                {p.steps.map((step) => (
                  <li key={step.step}>
                    <span className="step-dot" />
                    {step.title}
                    <span className="step-day"> · Day {step.offset_days}</span>
                  </li>
                ))}
              </ul>
            </button>
          ))}
        </div>
      )}

      {/* ── Phase 2: Series title, platform, start date ── */}
      {phase === 2 && (
        <form className="series-setup-form" onSubmit={handleContinue}>
          <label>
            Series title
            <input
              type="text"
              value={seriesTitle}
              onChange={(e) => setSeriesTitle(e.target.value)}
              required
              placeholder="My Product Launch"
            />
          </label>
          <label>
            Platform
            <select value={platform} onChange={(e) => setPlatform(e.target.value)}>
              {PLATFORMS.map((pl) => (
                <option key={pl} value={pl}>{pl}</option>
              ))}
            </select>
          </label>
          <label>
            Start date & time
            <input
              type="datetime-local"
              value={startAt}
              onChange={(e) => setStartAt(e.target.value)}
              required
            />
          </label>
          <div className="form-actions">
            <button type="button" className="btn" onClick={() => setPhase(1)}>← Back</button>
            <button type="submit" className="btn primary" disabled={!startAt}>
              Preview posts →
            </button>
          </div>
        </form>
      )}

      {/* ── Phase 3: Review & adjust 4 slots ── */}
      {phase === 3 && (
        <form className="series-slots-form" onSubmit={handleSubmit}>
          <div className="series-platform-badge">
            Posting on <strong>{platform}</strong>
          </div>

          <div className="slots-list">
            {slots.map((slot, i) => (
              <div
                key={i}
                className={`slot-card${conflicts[i] || orderErrors[i] ? " slot-card--error" : ""}`}
              >
                <PostFormFields
                  label={`Step ${i + 1} · Day ${slot.offset_days}`}
                  form={slot}
                  onChange={(field, value) => updateSlot(i, field, value)}
                  conflict={conflicts[i]}
                  disabled={saving}
                  hidePlatform
                />
                {orderErrors[i] && (
                  <div className="order-error-banner">
                    ⚠ {orderErrors[i]}
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="form-actions series-submit-row">
            <button type="button" className="btn" onClick={() => setPhase(2)} disabled={saving}>
              ← Back
            </button>
            <button
              type="submit"
              className={`btn primary${totalBlockers > 0 ? " btn-blocked" : ""}`}
              disabled={saving || totalBlockers > 0}
            >
              {saving
                ? "Creating…"
                : totalBlockers > 0
                ? `Fix ${totalBlockers} issue${totalBlockers > 1 ? "s" : ""} to continue`
                : `Create series (${slots.length} posts)`}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
