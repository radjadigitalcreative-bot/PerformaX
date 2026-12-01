package id.biz.yuka.performax.utils

import id.biz.yuka.libperformx.entity.ScheduleEntity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class AttendanceSchedulePolicyTest {
    private val defaultSchedule = schedule("main", "office-a", "shift-a")
    private val branchSchedule = schedule("branch", "office-b", "shift-b")

    @Test fun duplicateSchedulesUseEmployeesDefaultOffice() {
        assertEquals(
            "main",
            AttendancePolicy.selectSchedule(
                listOf(branchSchedule, defaultSchedule),
                defaultStoreId = "office-a",
                defaultShiftId = "shift-a",
                primaryStoreId = "office-b"
            )?.id
        )
    }

    @Test fun existingCheckInKeepsItsBranchForCheckOut() {
        assertEquals(
            "branch",
            AttendancePolicy.selectSchedule(
                listOf(defaultSchedule, branchSchedule),
                recordedScheduleIds = setOf("branch"),
                defaultStoreId = "office-a",
                defaultShiftId = "shift-a"
            )?.id
        )
    }

    @Test fun primaryOfficeResolvesDuplicatesWithoutConfiguredDefault() {
        assertEquals(
            "branch",
            AttendancePolicy.selectSchedule(
                listOf(defaultSchedule, branchSchedule), primaryStoreId = "office-b"
            )?.id
        )
    }

    @Test fun scheduledShiftResolvesMultipleShiftsAtDefaultOffice() {
        val otherShift = schedule("other", "office-a", "shift-other")
        assertEquals(
            "main",
            AttendancePolicy.selectSchedule(
                listOf(otherShift, defaultSchedule),
                defaultStoreId = "office-a",
                defaultShiftId = "shift-a"
            )?.id
        )
    }

    @Test fun soleManualBranchScheduleDoesNotNeedToMatchTheDefaultOffice() {
        assertEquals(
            "branch",
            AttendancePolicy.selectSchedule(listOf(branchSchedule), defaultStoreId = "office-a")?.id
        )
    }

    @Test fun unresolvedDuplicatesDoNotSilentlySelectAnOffice() {
        assertNull(AttendancePolicy.selectSchedule(listOf(defaultSchedule, branchSchedule)))
    }

    @Test fun multipleRecordedSchedulesDoNotSilentlySelectOneForCheckOut() {
        assertNull(
            AttendancePolicy.selectSchedule(
                listOf(defaultSchedule, branchSchedule),
                recordedScheduleIds = setOf("main", "branch"),
                defaultStoreId = "office-a"
            )
        )
    }

    @Test fun noScheduleStaysUnscheduled() {
        assertNull(AttendancePolicy.selectSchedule(emptyList(), defaultStoreId = "office-a"))
    }

    private fun schedule(id: String, storeId: String, shiftId: String) =
        ScheduleEntity(id, storeId, shiftId, "2026-12-01", "", null)
}
