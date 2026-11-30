package com.commcoach.app.record

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

sealed interface RecordingStatus {
    data class Idle(val problem: String? = null) : RecordingStatus
    data object Starting : RecordingStatus

    /** [startedAtMs] is on the SystemClock.elapsedRealtime() clock. */
    data class Recording(val startedAtMs: Long) : RecordingStatus
    data object Saving : RecordingStatus
}

/** What the recording service is doing, shared with the screen. */
object RecorderState {
    private val mutable = MutableStateFlow<RecordingStatus>(RecordingStatus.Idle())
    val status: StateFlow<RecordingStatus> = mutable.asStateFlow()

    fun set(value: RecordingStatus) {
        mutable.value = value
    }
}
