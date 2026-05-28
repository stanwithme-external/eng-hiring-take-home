import { formatLocalDateTimeFromDate } from "../utils/datetime";

function scheduledDate(startDate, offsetDays, time) {
  if (!startDate || !time) return null;
  const [year, month, day] = startDate.split("-").map(Number);
  const [hours, minutes] = time.split(":").map(Number);
  const date = new Date(year, month - 1, day + Number(offsetDays || 0), hours, minutes);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function scheduledAt(startDate, offsetDays, time) {
  return scheduledDate(startDate, offsetDays, time)?.toISOString() || null;
}

export function schedulePreview(startDate, offsetDays, time) {
  const date = scheduledDate(startDate, offsetDays, time);
  if (!date) return "";
  return `Scheduled ${formatLocalDateTimeFromDate(date)}`;
}
