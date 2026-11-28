package com.commcoach.app.core

import java.io.IOException

data class CoachProfile(
    val intentions: List<String>,
    val customIntention: String?,
    val consentAtMs: Long,
)

/** The server calls the uploader needs. Each one is safe to repeat. */
interface UploadApi {
    @Throws(IOException::class)
    fun saveProfile(profile: CoachProfile)

    /** Returns the server's id for this session, creating it if needed. */
    @Throws(IOException::class)
    fun openSession(session: SessionInfo): Long

    @Throws(IOException::class)
    fun uploadChunk(serverSessionId: Long, seq: Int, data: ByteArray)

    @Throws(IOException::class)
    fun endSession(serverSessionId: Long, endedAtMs: Long)
}

/** Sends everything in the outbox, oldest first. A chunk leaves the phone's disk only after the server accepts it. */
class Uploader(private val outbox: Outbox, private val api: UploadApi) {

    sealed interface Outcome {
        data object Done : Outcome
        data class Retry(val reason: String) : Outcome
    }

    fun run(profile: CoachProfile, shouldStop: () -> Boolean = { false }): Outcome =
        try {
            api.saveProfile(profile)
            val unsent = outbox.sessions().asReversed().filter { !it.synced && it.chunkCount > 0 }
            if (unsent.all { upload(it, shouldStop) }) {
                outbox.prune(HISTORY_LIMIT)
                Outcome.Done
            } else {
                Outcome.Retry("Upload paused")
            }
        } catch (e: HttpStatusException) {
            Outcome.Retry("Server error ${e.status}: ${e.message}")
        } catch (e: IOException) {
            Outcome.Retry("Can't reach the server (${e.message ?: e.javaClass.simpleName})")
        }

    /** Returns false if asked to stop part way. */
    private fun upload(session: SessionInfo, shouldStop: () -> Boolean): Boolean {
        if (shouldStop()) return false
        val serverId = api.openSession(session)
        for (chunk in outbox.pendingChunks(session.id)) {
            if (shouldStop()) return false
            try {
                api.uploadChunk(serverId, chunk.seq, chunk.file.readBytes())
                outbox.markUploaded(chunk)
            } catch (e: HttpStatusException) {
                if (e.status !in UNACCEPTABLE_CHUNK) throw e
                outbox.markRejected(chunk)
            }
        }
        // Order matters: the recorder saves its last chunk BEFORE setting the end time, so read
        // the end time first and only then check that no chunk is still waiting.
        val endedAt = outbox.session(session.id)?.endedAtMs ?: return true
        if (outbox.pendingChunks(session.id).isEmpty()) {
            api.endSession(serverId, endedAt)
            outbox.markSynced(session.id)
        }
        return true
    }

    private companion object {
        const val HISTORY_LIMIT = 20

        /** Statuses meaning this particular chunk is bad. Everything else is worth retrying. */
        val UNACCEPTABLE_CHUNK = setOf(400, 413, 422)
    }
}
