package id.biz.yuka.performax.ui.screen.attendance

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import dagger.hilt.android.lifecycle.HiltViewModel
import id.biz.yuka.libperformx.SupabaseConfig
import id.biz.yuka.libperformx.entity.AttendanceDetailEntity
import id.biz.yuka.libperformx.repository.AttendanceRepository
import id.biz.yuka.libperformx.repository.StoreRepository
import id.biz.yuka.libperformx.utils.ResultState
import id.biz.yuka.performax.ui.components.MapMarker
import id.biz.yuka.performax.utils.AttendancePolicy
import io.github.jan.supabase.gotrue.auth
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import java.time.LocalDate
import javax.inject.Inject

@HiltViewModel
class AttendanceViewModel @Inject constructor(
    private val attendanceRepository: AttendanceRepository,
    private val storeRepository: StoreRepository
) : ViewModel() {

    var isLoading by mutableStateOf(false)
    var dateList by mutableStateOf<List<LocalDate>>(emptyList())
    var selectedDate by mutableStateOf(LocalDate.now())

    var storeLocation by mutableStateOf<MapMarker?>(null)
        private set
    var storeRadiusMeters by mutableStateOf<Double?>(null)
        private set
    private var mapLoadJob: Job? = null

    private var allAttendances by mutableStateOf<List<AttendanceDetailEntity>>(emptyList())

    init {
        generateDateList()
        loadAttendances()
    }

    private fun generateDateList() {
        val dates = mutableListOf<LocalDate>()
        val today = LocalDate.now()
        for (i in 6 downTo 0) {
            dates.add(today.minusDays(i.toLong()))
        }
        dateList = dates.reversed()
    }

    fun loadAttendances() {
        viewModelScope.launch {
            isLoading = true
            val startDate = LocalDate.now().minusDays(6).toString()
            val endDate = LocalDate.now().toString()

            // ✅ AMBIL USER ID YANG SEDANG LOGIN SAAT INI
            val userId = SupabaseConfig.client.auth.currentUserOrNull()?.id

            if (userId != null) {
                // ✅ UBAH: Minta repository untuk mencari absen berdasarkan userId
                val result = attendanceRepository.getUserAttendances(userId, startDate, endDate)
                if (result is ResultState.Success) {
                    allAttendances = result.data
                    fetchStoreDetailForSelectedDate()
                }
            }
            isLoading = false
        }
    }

    fun updateSelectedDate(date: LocalDate) {
        selectedDate = date
        fetchStoreDetailForSelectedDate()
    }

    fun getSelectedAttendance(): AttendanceDetailEntity? {
        val dateStr = selectedDate.toString()
        return allAttendances.find { (it.date) == dateStr }
    }

    private fun fetchStoreDetailForSelectedDate() {
        mapLoadJob?.cancel()
        storeLocation = null
        storeRadiusMeters = null
        val attendance = getSelectedAttendance() ?: return

        mapLoadJob = viewModelScope.launch {
            val radiusRead = async {
                attendanceRepository.getAttendanceShiftRadius(attendance.userId, attendance.id)
            }
            val store = storeRepository.getStoreDetail(attendance.storeId)
            val radius = radiusRead.await()
            ensureActive()

            if (store is ResultState.Success) {
                val office = store.data
                if (office.latitude in -90.0..90.0 && office.longitude in -180.0..180.0 &&
                    (office.latitude != 0.0 || office.longitude != 0.0)
                ) {
                    storeLocation = MapMarker(office.latitude, office.longitude, office.name)
                    if (radius is ResultState.Success) {
                        storeRadiusMeters = AttendancePolicy.radiusInMeters(radius.data)
                    }
                }
            }
        }
    }
}
