const PLATFORMS = ["youtube", "instagram", "twitter", "tiktok", "linkedin"];
const STATUSES = ["draft", "scheduled", "published", "failed"];

/**
 * Controlled form fields for a single post.
 *
 * Props:
 *   form         — { title, platform, scheduled_at, status }
 *   onChange     — (field, value) => void
 *   conflict     — null | { source: string, scheduled_at: string, suggestedTime: string }
 *   label        — optional header above the card (e.g. "Step 1 · Day 0")
 *   disabled     — greys out all fields while saving
 *   hidePlatform — hide the platform dropdown (used in series context where platform is set globally)
 */
export default function PostFormFields({ form, onChange, conflict, label, disabled, hidePlatform }) {
  return (
    <div className={`post-form-fields${conflict ? " has-conflict" : ""}`}>
      {label && <p className="slot-label">{label}</p>}

      <label>
        Title
        <input
          type="text"
          value={form.title}
          onChange={(e) => onChange("title", e.target.value)}
          required
          placeholder="Post title"
          disabled={disabled}
        />
      </label>

      {!hidePlatform && (
        <label>
          Platform
          <select
            value={form.platform}
            onChange={(e) => onChange("platform", e.target.value)}
            disabled={disabled}
          >
            {PLATFORMS.map((pl) => (
              <option key={pl} value={pl}>
                {pl}
              </option>
            ))}
          </select>
        </label>
      )}

      <label>
        Scheduled at
        <input
          type="datetime-local"
          value={form.scheduled_at}
          onChange={(e) => onChange("scheduled_at", e.target.value)}
          disabled={disabled}
        />
      </label>

      {conflict && (
        <div className="conflict-banner">
          <span className="conflict-icon">⚠</span>
          <span className="conflict-msg">
            Conflicts with &ldquo;{conflict.source}&rdquo; at{" "}
            {new Date(conflict.scheduled_at).toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </span>
          <button
            type="button"
            className="btn conflict-fix"
            onClick={() => onChange("scheduled_at", conflict.suggestedTime)}
            disabled={disabled}
          >
            Use {new Date(conflict.suggestedTime).toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            })} →
          </button>
        </div>
      )}

      <label>
        Status
        <select
          value={form.status}
          onChange={(e) => onChange("status", e.target.value)}
          disabled={disabled}
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
