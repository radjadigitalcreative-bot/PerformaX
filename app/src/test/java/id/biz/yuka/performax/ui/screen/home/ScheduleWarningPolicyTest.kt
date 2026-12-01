package id.biz.yuka.performax.ui.screen.home

import java.time.YearMonth
import java.time.ZonedDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ScheduleWarningPolicyTest {
    @Test fun noWarningAtTheStartOfDecember() {
        assertNull(ScheduleWarningPolicy.nextMonthToCheck(ZonedDateTime.parse("2026-12-01T11:31:00+07:00")))
    }

    @Test fun noWarningBeforeTheScheduledRunInJakarta() {
        assertNull(ScheduleWarningPolicy.nextMonthToCheck(ZonedDateTime.parse("2026-12-24T23:59:00Z")))
    }

    @Test fun checkForJanuaryAfterTheDecemberRun() {
        assertEquals(
            YearMonth.of(2027, 1),
            ScheduleWarningPolicy.nextMonthToCheck(ZonedDateTime.parse("2026-12-25T00:10:00Z"))
        )
    }
}
