package id.biz.yuka.performax.service

internal enum class TrackingSessionAction { SEND, WAIT, STOP }

internal fun trackingSessionAction(
    expectedUserId: String,
    enabledUserId: String?,
    authenticatedUserId: String?
): TrackingSessionAction = when {
    enabledUserId != expectedUserId -> TrackingSessionAction.STOP
    authenticatedUserId == null -> TrackingSessionAction.WAIT
    authenticatedUserId == expectedUserId -> TrackingSessionAction.SEND
    else -> TrackingSessionAction.STOP
}
