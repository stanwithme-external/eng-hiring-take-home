export function validateSchedulePayload(pattern, f) {
  switch (pattern) {
    case "manual":
      return { pattern: "manual" };
    case "relative": {
      if (f.relativeStyle === "offsets") {
        const parts = f.relativeOffsets
          .split(",")
          .map((s) => parseInt(s.trim(), 10))
          .filter((n) => !Number.isNaN(n));
        if (parts.length === 0) {
          throw new Error("Enter at least one offset in seconds (comma-separated).");
        }
        const MIN_GAP_SEC = 15 * 60;
        for (let i = 0; i < parts.length - 1; i += 1) {
          if (parts[i + 1] - parts[i] < MIN_GAP_SEC) {
            throw new Error(
              "Each offset must be at least 15 minutes after the previous (900 seconds apart).",
            );
          }
        }
        return { pattern: "relative", offsets_seconds: parts };
      }
      const raw = String(f.relativeIntervalMinutes ?? "").trim();
      const mins = parseInt(raw, 10);
      if (Number.isNaN(mins) || mins < 15) {
        throw new Error("Minutes between posts must be at least 15 (same-platform spacing rule).");
      }
      return { pattern: "relative", interval_minutes: mins };
    }
    case "daily":
      return { pattern: "daily", time: f.dailyTime.trim() || "09:00" };
    case "weekly":
      return {
        pattern: "weekly",
        weekday: Number(f.weeklyWeekday),
        time: f.weeklyTime.trim() || "10:00",
      };
    default:
      return { pattern: "manual" };
  }
}