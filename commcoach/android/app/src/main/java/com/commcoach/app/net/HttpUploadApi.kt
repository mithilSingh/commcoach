package com.commcoach.app.net

import com.commcoach.app.core.CoachProfile
import com.commcoach.app.core.HttpStatusException
import com.commcoach.app.core.HttpTransport
import com.commcoach.app.core.RequestBody
import com.commcoach.app.core.SessionInfo
import com.commcoach.app.core.UploadApi
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.time.Instant

/** The CommCoach server API. Every call blocks, so call from a background thread. */
class HttpUploadApi(serverUrl: String, clientId: String) : UploadApi {
    private val transport = HttpTransport(serverUrl, clientId)

    fun fetchCatalog(): String = send("GET", "/api/intentions")

    override fun saveProfile(profile: CoachProfile) {
        val body = JSONObject()
            .put("intentions", JSONArray(profile.intentions))
            .put("custom_intention", profile.customIntention ?: JSONObject.NULL)
            .put("consent", true)
            .put("consent_at", iso(profile.consentAtMs))
        send("PUT", "/api/profile", HttpTransport.json(body.toString()))
    }

    override fun openSession(session: SessionInfo): Long {
        val body = JSONObject()
            .put("client_session_id", session.id)
            .put("mime_type", session.mimeType)
            .put("started_at", iso(session.startedAtMs))
        val reply = send("POST", "/api/sessions", HttpTransport.json(body.toString()))
        return try {
            JSONObject(reply).getLong("id")
        } catch (e: JSONException) {
            throw IOException("Unexpected reply. Check the server address.", e)
        }
    }

    override fun uploadChunk(serverSessionId: Long, seq: Int, data: ByteArray) {
        val body = HttpTransport.file("chunk", "chunk-$seq.aac", "audio/aac", data)
        send("PUT", "/api/sessions/$serverSessionId/chunks/$seq", body)
    }

    override fun endSession(serverSessionId: Long, endedAtMs: Long) {
        val body = JSONObject().put("ended_at", iso(endedAtMs))
        send("POST", "/api/sessions/$serverSessionId/end", HttpTransport.json(body.toString()))
    }

    /** Like the transport, but turns the server's {"detail": "..."} errors into plain text. */
    private fun send(method: String, path: String, body: RequestBody? = null): String =
        try {
            transport.request(method, path, body)
        } catch (e: HttpStatusException) {
            val detail = try {
                JSONObject(e.message.orEmpty()).optString("detail")
            } catch (ignored: JSONException) {
                ""
            }
            throw HttpStatusException(e.status, detail.ifEmpty { "Request failed" }.take(200))
        }

    private fun iso(epochMs: Long): String = Instant.ofEpochMilli(epochMs).toString()
}
