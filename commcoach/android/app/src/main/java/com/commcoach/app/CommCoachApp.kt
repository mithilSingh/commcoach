package com.commcoach.app

import android.app.Application
import com.commcoach.app.core.Outbox
import com.commcoach.app.data.AppSettings
import com.commcoach.app.upload.UploadScheduler
import java.io.File
import java.io.IOException

class CommCoachApp : Application() {
    val settings: AppSettings by lazy { AppSettings(this) }
    val outbox: Outbox by lazy { Outbox(File(filesDir, "outbox")) }

    override fun onCreate() {
        super.onCreate()
        // A brand-new process can't be recording, so any open session was cut off earlier.
        try {
            outbox.closeAbandoned()
            if (outbox.sessions().any { !it.synced }) UploadScheduler.schedule(this)
        } catch (e: IOException) {
            android.util.Log.e("CommCoach", "Couldn't tidy unfinished sessions", e)
        }
    }
}
