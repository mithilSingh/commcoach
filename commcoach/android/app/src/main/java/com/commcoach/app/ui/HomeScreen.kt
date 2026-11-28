package com.commcoach.app.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.SystemClock
import android.provider.Settings
import android.text.format.DateUtils
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.commcoach.app.core.SessionInfo
import com.commcoach.app.core.formatBytes
import com.commcoach.app.core.formatDuration
import com.commcoach.app.record.RecorderState
import com.commcoach.app.record.RecordingService
import com.commcoach.app.record.RecordingStatus
import kotlinx.coroutines.delay

@Composable
fun HomeScreen(viewModel: MainViewModel) {
    val context = LocalContext.current
    val status by RecorderState.status.collectAsStateWithLifecycle()
    var micBlocked by rememberSaveable { mutableStateOf(false) }
    var startFailed by remember { mutableStateOf(false) }
    var elapsedSeconds by remember { mutableLongStateOf(0L) }
    val recording = status as? RecordingStatus.Recording

    // Keep history and upload progress current while the screen is visible.
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) {
                viewModel.refreshHome()
                delay(1_000)
            }
        }
    }

    LaunchedEffect(recording?.startedAtMs) {
        val startedAt = recording?.startedAtMs ?: return@LaunchedEffect
        while (true) {
            elapsedSeconds = (SystemClock.elapsedRealtime() - startedAt) / 1000
            delay(250)
        }
    }

    fun beginRecording() {
        startFailed = runCatching { RecordingService.start(context) }.isFailure
    }

    val permissionRequest = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions(),
    ) {
        // Recording works without the notification permission, but never without the microphone.
        if (isGranted(context, Manifest.permission.RECORD_AUDIO)) beginRecording() else micBlocked = true
    }

    fun onOrbTap() {
        micBlocked = false
        startFailed = false
        if (recording != null) {
            RecordingService.stop(context)
            return
        }
        val missing = buildList {
            if (!isGranted(context, Manifest.permission.RECORD_AUDIO)) add(Manifest.permission.RECORD_AUDIO)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                !isGranted(context, Manifest.permission.POST_NOTIFICATIONS)
            ) {
                add(Manifest.permission.POST_NOTIFICATIONS)
            }
        }
        if (missing.isEmpty()) beginRecording() else permissionRequest.launch(missing.toTypedArray())
    }

    val idle = status as? RecordingStatus.Idle
    val problem = when {
        micBlocked -> "Microphone access is blocked. Allow it in the app's settings."
        startFailed -> "Couldn't start recording. Try again."
        else -> idle?.problem
    }
    val message = problem ?: when (status) {
        is RecordingStatus.Idle -> "Tap to start"
        RecordingStatus.Starting -> "Starting…"
        is RecordingStatus.Recording -> "Listening. You can lock your phone or switch apps."
        RecordingStatus.Saving -> "Saving…"
    }
    val muted = MaterialTheme.colorScheme.onSurfaceVariant
    val home = viewModel.home

    Column(modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(top = 12.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("CommCoach", fontWeight = FontWeight.SemiBold)
            TextButton(onClick = viewModel::openSetup, enabled = idle != null) { Text("Goals") }
        }

        Column(
            modifier = Modifier.fillMaxWidth().weight(1f).verticalScroll(rememberScrollState()),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Spacer(Modifier.height(48.dp))
            Orb(
                live = recording != null,
                enabled = idle != null || recording != null,
                onClick = ::onOrbTap,
            )
            if (recording != null) {
                Text(formatDuration(elapsedSeconds), style = MaterialTheme.typography.titleLarge)
                Spacer(Modifier.height(8.dp))
            }
            Text(
                message,
                color = if (problem != null) LiveRed else muted,
                textAlign = TextAlign.Center,
            )
            if (micBlocked) {
                TextButton(onClick = { openAppSettings(context) }) { Text("Open settings") }
            }
            if (home.uploadProblem != null) {
                Spacer(Modifier.height(16.dp))
                val saved = if (home.waitingParts > 0) {
                    "Saved on this phone, waiting to upload: ${home.waitingParts}. "
                } else {
                    ""
                }
                Text(
                    saved + home.uploadProblem,
                    color = muted,
                    style = MaterialTheme.typography.bodySmall,
                    textAlign = TextAlign.Center,
                )
                TextButton(onClick = viewModel::retryUpload) { Text("Retry now") }
            }
            Spacer(Modifier.height(32.dp))
            home.recent.forEach { HistoryRow(context, it) }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun Orb(live: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val color = if (live) LiveRed else MaterialTheme.colorScheme.onBackground
    Box(modifier = Modifier.size(232.dp), contentAlignment = Alignment.Center) {
        if (live) PulseRing()
        Box(
            modifier = Modifier
                .size(176.dp)
                .alpha(if (enabled) 1f else 0.5f)
                .clip(CircleShape)
                .border(2.dp, color, CircleShape)
                .clickable(enabled = enabled, role = Role.Button, onClick = onClick),
            contentAlignment = Alignment.Center,
        ) {
            Text(if (live) "Stop" else "Start listening", color = color, fontWeight = FontWeight.Medium)
        }
    }
}

@Composable
private fun PulseRing() {
    val transition = rememberInfiniteTransition(label = "pulse")
    val progress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(tween(durationMillis = 1_800)),
        label = "pulseProgress",
    )
    Box(
        modifier = Modifier
            .size(176.dp)
            .graphicsLayer {
                scaleX = 1f + progress * 0.3f
                scaleY = 1f + progress * 0.3f
                alpha = 0.6f * (1f - progress)
            }
            .border(2.dp, LiveRed, CircleShape),
    )
}

@Composable
private fun HistoryRow(context: Context, session: SessionInfo) {
    val started = DateUtils.formatDateTime(
        context,
        session.startedAtMs,
        DateUtils.FORMAT_SHOW_DATE or DateUtils.FORMAT_SHOW_TIME or DateUtils.FORMAT_ABBREV_MONTH,
    )
    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
    Row(
        modifier = Modifier.fillMaxWidth().padding(vertical = 10.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
    ) {
        Text(started, style = MaterialTheme.typography.bodySmall)
        Text(
            describe(session),
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            textAlign = TextAlign.End,
            modifier = Modifier.weight(1f).padding(start = 12.dp),
        )
    }
}

private fun describe(session: SessionInfo): String {
    val length = session.endedAtMs?.let { formatDuration((it - session.startedAtMs) / 1000) } ?: "unfinished"
    val state = when {
        session.rejectedChunks > 0 -> "rejected by server: ${session.rejectedChunks}"
        session.synced -> "uploaded"
        session.waitingChunks > 0 -> "waiting: ${session.waitingChunks}"
        else -> "finishing"
    }
    return "$length · ${formatBytes(session.byteCount)} · $state"
}

private fun isGranted(context: Context, permission: String): Boolean =
    ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED

private fun openAppSettings(context: Context) {
    val page = Uri.fromParts("package", context.packageName, null)
    context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, page))
}
