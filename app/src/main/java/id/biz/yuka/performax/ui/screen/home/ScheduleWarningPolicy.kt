package id.biz.yuka.performax.ui.screen.home

import java.time.LocalTime
import java.time.YearMonth
import java.time.ZoneId
import java.time.ZonedDateTime

internal object ScheduleWarningPolicy {
    private val jakarta = ZoneId.of("Asia/Jakarta")
    // The production auto-scheduler runs at 00:00 UTC on the 25th.
    fun nextMonthToCheck(now: ZonedDateTime): YearMonth? {
        val local = now.withZoneSameInstant(jakarta)
        if (local.dayOfMonth < 25 || (local.dayOfMonth == 25 && local.toLocalTime() < LocalTime.of(7, 0))) return null
        return YearMonth.from(local).plusMonths(1)
    }
}
