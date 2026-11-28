package com.commcoach.app.upload

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

/** Hands uploads to WorkManager, which keeps retrying after the app is closed or the phone restarts. */
object UploadScheduler {
    private const val WORK_NAME = "commcoach-upload"
    private const val BACKOFF_SECONDS = 10L

    /** Queues an upload unless one is already queued or waiting to retry. */
    fun schedule(context: Context) = enqueue(context, ExistingWorkPolicy.KEEP)

    /** Skips any retry delay and starts a fresh upload. */
    fun uploadNow(context: Context) = enqueue(context, ExistingWorkPolicy.REPLACE)

    private fun enqueue(context: Context, policy: ExistingWorkPolicy) {
        val request = OneTimeWorkRequestBuilder<UploadWorker>()
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.LINEAR, BACKOFF_SECONDS, TimeUnit.SECONDS)
            .build()
        WorkManager.getInstance(context).enqueueUniqueWork(WORK_NAME, policy, request)
    }
}
