export function validateSchedulePayload(pattern, f) {
  switch (pattern) {
    case "manual":
      return { pattern: "manual" };
    case "relative": {
      const parts = f.relativeOffsets
        .split(",")
        .map((s) => parseInt(s.trim(), 10))
        .filter((n) => !Number.isNaN(n));
      if (parts.length === 0) {
        throw new Error("Enter at least one offset in seconds (comma-separated).");
      }
      return { pattern: "relative", offsets_seconds: parts };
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