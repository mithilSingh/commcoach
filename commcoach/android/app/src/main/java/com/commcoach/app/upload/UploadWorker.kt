package com.commcoach.app.upload

import android.content.Context
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.commcoach.app.CommCoachApp
import com.commcoach.app.core.Uploader
import com.commcoach.app.net.HttpUploadApi
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

class UploadWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result = withContext(Dispatchers.IO) {
        val app = applicationContext as CommCoachApp
        val settings = app.settings

        // A replaced run can still be finishing a request, so only one uploads at a time.
        val outcome = synchronized(RUN_LOCK) {
            val profile = settings.profile ?: return@withContext Result.success()
            val api = HttpUploadApi(settings.serverUrl, settings.clientId)
            Uploader(app.outbox, api).run(profile) { isStopped }
        }

        when (outcome) {
            Uploader.Outcome.Done -> {
                if (!isStopped) settings.uploadProblem = null
                Result.success()
            }
            is Uploader.Outcome.Retry -> {
                if (!isStopped) settings.uploadProblem = outcome.reason
                Result.retry()
            }
        }
    }

    private companion object {
        val RUN_LOCK = Any()
    }
}
