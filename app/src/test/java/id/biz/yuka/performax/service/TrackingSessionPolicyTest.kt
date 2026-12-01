package id.biz.yuka.performax.service

import org.junit.Assert.assertEquals
import org.junit.Test

class TrackingSessionPolicyTest {
    @Test fun resumedIdentityMaySend() {
        assertEquals(TrackingSessionAction.SEND, trackingSessionAction("employee-a", "employee-a", "employee-a"))
    }

    @Test fun absentSessionDuringRestorationWaitsWithoutSending() {
        assertEquals(TrackingSessionAction.WAIT, trackingSessionAction("employee-a", "employee-a", null))
    }

    @Test fun replacedSessionStops() {
        assertEquals(TrackingSessionAction.STOP, trackingSessionAction("employee-a", "employee-a", "employee-b"))
    }

    @Test fun logoutDisablesTrackingEvenBeforeTheAuthClientClearsItsSession() {
        assertEquals(TrackingSessionAction.STOP, trackingSessionAction("employee-a", null, "employee-a"))
    }
}
