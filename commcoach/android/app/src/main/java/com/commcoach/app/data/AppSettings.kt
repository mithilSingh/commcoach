package com.commcoach.app.data

import android.content.Context
import androidx.core.content.edit
import com.commcoach.app.core.CoachProfile
import java.util.UUID

/** Small values kept on the phone. Use the one instance owned by CommCoachApp. */
class AppSettings(context: Context) {
    private val prefs = context.getSharedPreferences("commcoach", Context.MODE_PRIVATE)

    /** Identifies this install to the server. */
    val clientId: String
        @Synchronized get() = prefs.getString(CLIENT_ID, null)
            ?: UUID.randomUUID().toString().also { id ->
                prefs.edit(commit = true) { putString(CLIENT_ID, id) }
            }

    var serverUrl: String
        get() = prefs.getString(SERVER_URL, null) ?: DEFAULT_SERVER_URL
        set(value) = prefs.edit { putString(SERVER_URL, value) }

    /** Null until the user has consented and saved their goals. */
    var profile: CoachProfile?
        get() {
            val consentAt = prefs.getLong(CONSENT_AT, 0L)
            if (consentAt == 0L) return null
            return CoachProfile(
                intentions = prefs.getString(INTENTIONS, "").orEmpty().split(',').filter { it.isNotEmpty() },
                customIntention = prefs.getString(CUSTOM, null),
                consentAtMs = consentAt,
            )
        }
        set(value) = prefs.edit {
            if (value == null) {
                remove(CONSENT_AT)
                remove(INTENTIONS)
                remove(CUSTOM)
            } else {
                putLong(CONSENT_AT, value.consentAtMs)
                putString(INTENTIONS, value.intentions.joinToString(","))
                putString(CUSTOM, value.customIntention)
            }
        }

    /** The last goals-and-advice list received from the server. */
    var catalogJson: String?
        get() = prefs.getString(CATALOG, null)
        set(value) = prefs.edit { putString(CATALOG, value) }

    /** Why the last upload attempt failed, or null if it worked. */
    var uploadProblem: String?
        get() = prefs.getString(UPLOAD_PROBLEM, null)
        set(value) = prefs.edit { putString(UPLOAD_PROBLEM, value) }

    companion object {
        /** How the Android emulator reaches a server running on your computer. */
        const val DEFAULT_SERVER_URL = "http://10.0.2.2:8000"

        private const val CLIENT_ID = "clientId"
        private const val SERVER_URL = "serverUrl"
        private const val CONSENT_AT = "consentAtMs"
        private const val INTENTIONS = "intentions"
        private const val CUSTOM = "customIntention"
        private const val CATALOG = "catalog"
        private const val UPLOAD_PROBLEM = "uploadProblem"
    }
}
