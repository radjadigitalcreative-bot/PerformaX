package id.biz.yuka.performax.utils

import id.biz.yuka.libperformx.entity.ScheduleEntity
import java.time.LocalTime

object AttendancePolicy {
    fun canAttend(now: LocalTime, start: LocalTime, end: LocalTime, anytime: Boolean): Boolean =
        anytime || if (start <= end) now >= start && now <= end else now >= start || now <= end

    fun isFreshLocation(nowElapsedMs: Long, fixElapsedMs: Long): Boolean =
        nowElapsedMs - fixElapsedMs in 0L..30_000L

    fun radiusInMeters(shiftRadius: Int?): Double? =
        shiftRadius?.takeIf { it > 0 }?.toDouble()

    fun selectSchedule(
        schedules: List<ScheduleEntity>,
        recordedScheduleIds: Set<String> = emptySet(),
        defaultStoreId: String? = null,
        defaultShiftId: String? = null,
        primaryStoreId: String? = null
    ): ScheduleEntity? {
        if (schedules.size <= 1) return schedules.singleOrNull()

        // Keep a recorded check-in/check-out tied to its original shift and office.
        val recorded = schedules.filter { it.id in recordedScheduleIds }
        if (recorded.isNotEmpty()) return recorded.singleOrNull()

        val atDefaultOffice = schedules.filter { it.storeId == defaultStoreId }
        if (atDefaultOffice.isNotEmpty()) {
            return atDefaultOffice.singleOrNull()
                ?: atDefaultOffice.singleOrNull { it.shiftId == defaultShiftId }
        }
        return schedules.singleOrNull { it.storeId == primaryStoreId }
    }
}
