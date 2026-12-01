package id.biz.yuka.performax.service

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.content.ContextCompat
import id.biz.yuka.libperformx.SupabaseConfig
import io.github.jan.supabase.gotrue.auth
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

enum class LocationRecoveryAction { RETRY, OPEN_SETTINGS }

data class LiveLocationStatus(val message: String, val action: LocationRecoveryAction? = null)

/** Automatic visible tracking while signed in; Android location permissions still apply. */
object LiveLocationTracking {
    private val mutableStatus = MutableStateFlow(LiveLocationStatus("Lokasi realtime belum aktif"))
    val status = mutableStatus.asStateFlow()
    fun report(message: String, action: LocationRecoveryAction? = null) {
        mutableStatus.value = LiveLocationStatus(message, action)
    }
    private fun prefs(context: Context) = context.getSharedPreferences("live_location_tracking", Context.MODE_PRIVATE)
    fun enabledUser(context: Context): String? = prefs(context).getString("active_user", null)

    fun startFromHome(context: Context, userId: String, role: String) {
        if (role.equals("owner", ignoreCase = true) ||
            SupabaseConfig.client.auth.currentUserOrNull()?.id != userId
        ) return
        prefs(context).edit().putString("active_user", userId).apply()
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            report("Izin lokasi presisi belum aktif.", LocationRecoveryAction.OPEN_SETTINGS)
            return
        }
        if (LocationForegroundService.isRunning) return
        report("Mengaktifkan lokasi realtime…")
        try {
            ContextCompat.startForegroundService(context, Intent(context, LocationForegroundService::class.java))
        } catch (_: SecurityException) {
            report("Izin lokasi belum tersedia saat layanan dimulai.", LocationRecoveryAction.RETRY)
        } catch (_: IllegalStateException) {
            report("Layanan lokasi belum dapat dimulai.", LocationRecoveryAction.RETRY)
        }
    }

    fun resumeIfEnabled(context: Context) {
        val userId = SupabaseConfig.client.auth.currentUserOrNull()?.id ?: return
        if (enabledUser(context) == userId) startFromHome(context, userId, "employee")
    }

    fun stopForLogout(context: Context) {
        prefs(context).edit().remove("active_user").apply()
        report("Lokasi realtime belum aktif")
        context.stopService(Intent(context, LocationForegroundService::class.java))
    }
}
