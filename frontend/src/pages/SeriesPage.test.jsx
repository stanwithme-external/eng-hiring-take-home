import { describe, expect, it } from 'vitest'
import { schedulePreview, scheduledAt } from './seriesSchedule'

describe('SeriesPage schedule helpers', () => {
  it('creates an ISO timestamp from the selected local date and time', () => {
    expect(scheduledAt('2026-05-27', 0, '21:45')).toBe(
      new Date(2026, 4, 27, 21, 45).toISOString()
    )
  })

  it('shows the selected time in the user timezone in the stage preview', () => {
    const preview = schedulePreview('2026-05-27', 0, '21:45')

    expect(preview).toContain(Intl.DateTimeFormat().resolvedOptions().timeZone)
    expect(preview).not.toContain('stored as')
  })
})
