package com.commcoach.app.record

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.commcoach.app.CommCoachApp
import com.commcoach.app.R
import com.commcoach.app.core.ChunkAssembler
import com.commcoach.app.ui.MainActivity
import com.commcoach.app.upload.UploadScheduler
import java.util.UUID

/**
 * A foreground service, so listening carries on with the screen off or another app open.
 * Android shows a notification for as long as it runs.
 */
class RecordingService : Service() {
    private val main = Handler(Looper.getMainLooper())

    // These three are only touched on the main thread.
    private var recorder: AacRecorder? = null
    private var worker: Thread? = null
    private var wakeLock: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_START) startRecording() else stopRecording()
        // Android won't let a restarted background service use the microphone, so don't ask for a restart.
        return START_NOT_STICKY
    }

    private fun startRecording() {
        if (recorder != null) return
        try {
            enterForeground()
        } catch (e: Exception) {
            Log.e(TAG, "Couldn't start in the foreground", e)
            RecorderState.set(RecordingStatus.Idle("Android didn't allow recording to start. Try again."))
            stopSelf()
            return
        }
        RecorderState.set(RecordingStatus.Starting)

        // Keeps the processor awake while the screen is off.
        wakeLock = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "CommCoach:recording")
            .apply {
                setReferenceCounted(false)
                acquire(MAX_WAKE_MS)
            }

        val newRecorder = AacRecorder()
        recorder = newRecorder
        worker = Thread({ runSession(newRecorder) }, "commcoach-recorder").also { it.start() }
    }

    private fun stopRecording() {
        val current = recorder
        if (current == null) {
            stopSelf()
            return
        }
        RecorderState.set(RecordingStatus.Saving)
        current.requestStop()
    }

    /** Runs on the recording thread from the first sample to the last saved chunk. */
    private fun runSession(current: AacRecorder) {
        val outbox = (application as CommCoachApp).outbox
        val sessionId = UUID.randomUUID().toString()
        val assembler = ChunkAssembler(ChunkAssembler.framesFor(CHUNK_SECONDS, AacRecorder.SAMPLE_RATE))
        var created = false
        var problem: String? = null

        fun save(chunk: ByteArray) {
            outbox.addChunk(sessionId, chunk)
            UploadScheduler.schedule(this)
        }

        try {
            current.record(
                onStarted = {
                    outbox.createSession(sessionId, System.currentTimeMillis(), AacRecorder.MIME_TYPE)
                    created = true
                    val startedAt = SystemClock.elapsedRealtime()
                    main.post {
                        if (recorder === current && RecorderState.status.value == RecordingStatus.Starting) {
                            RecorderState.set(RecordingStatus.Recording(startedAt))
                        }
                    }
                },
                onFrame = { frame -> assembler.add(frame)?.let(::save) },
            )
        } catch (e: Exception) {
            Log.e(TAG, "Recording failed", e)
            problem = "Recording stopped: ${e.message ?: "unknown error"}"
        }

        if (created) {
            try {
                assembler.flush()?.let(::save)
            } catch (e: Exception) {
                Log.e(TAG, "Couldn't save the last chunk", e)
                problem = problem ?: "Couldn't save the last few seconds. Is the phone's storage full?"
            }
            try {
                outbox.endSession(sessionId, System.currentTimeMillis())
            } catch (e: Exception) {
                // The session is closed the next time the app starts.
                Log.e(TAG, "Couldn't close the session", e)
            }
            UploadScheduler.uploadNow(this)
        }
        main.post { finish(current, problem) }
    }

    private fun finish(finished: AacRecorder, problem: String?) {
        if (recorder !== finished) return
        recorder = null
        worker = null
        releaseWakeLock()
        RecorderState.set(RecordingStatus.Idle(problem))
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onDestroy() {
        // Normally finish() has already run. If Android is stopping us, save what we can.
        recorder?.let {
            it.requestStop()
            worker?.join(SHUTDOWN_WAIT_MS)
            recorder = null
            worker = null
            RecorderState.set(RecordingStatus.Idle("Android stopped the recording."))
        }
        releaseWakeLock()
        super.onDestroy()
    }

    private fun releaseWakeLock() {
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
    }

    private fun enterForeground() {
        val channel = NotificationChannel(
            CHANNEL_ID, getString(R.string.channel_listening), NotificationManager.IMPORTANCE_LOW,
        )
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            startForeground(NOTIFICATION_ID, buildNotification(), ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        } else {
            startForeground(NOTIFICATION_ID, buildNotification())
        }
    }

    private fun buildNotification(): Notification {
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val stop = PendingIntent.getService(
            this, 1, intent(this, ACTION_STOP), PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_stat_listening)
            .setContentTitle(getString(R.string.notification_title))
            .setContentText(getString(R.string.notification_text))
            .setContentIntent(open)
            .addAction(0, getString(R.string.notification_stop), stop)
            .setCategory(NotificationCompat.CATEGORY_SERVICE)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setUsesChronometer(true)
            .setOngoing(true)
            .build()
    }

    companion object {
        private const val TAG = "RecordingService"
        private const val ACTION_START = "com.commcoach.app.action.START"
        private const val ACTION_STOP = "com.commcoach.app.action.STOP"
        private const val CHANNEL_ID = "listening"
        private const val NOTIFICATION_ID = 1
        private const val CHUNK_SECONDS = 10
        private const val SHUTDOWN_WAIT_MS = 4_000L
        private const val MAX_WAKE_MS = 12 * 60 * 60 * 1000L

        /** Call only while the app is on screen: Android blocks starting the microphone from the background. */
        fun start(context: Context) {
            ContextCompat.startForegroundService(context, intent(context, ACTION_START))
        }

        fun stop(context: Context) {
            context.startService(intent(context, ACTION_STOP))
        }

        private fun intent(context: Context, action: String) =
            Intent(context, RecordingService::class.java).setAction(action)
    }
}
