package com.commcoach.app.core

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.Properties

data class SessionInfo(
    val id: String,
    val startedAtMs: Long,
    /** Null while the session is still recording. */
    val endedAtMs: Long?,
    val mimeType: String,
    val chunkCount: Int,
    val byteCount: Long,
    val waitingChunks: Int,
    val rejectedChunks: Int,
    /** True once the server has everything and knows the session ended. */
    val synced: Boolean,
)

data class PendingChunk(val seq: Int, val file: File)

/**
 * Recordings on their way to the server, one folder per session. Audio is written to disk
 * first, so closing the app, restarting the phone or going offline doesn't lose saved chunks.
 *
 * Use one instance per folder. All methods are safe to call from any thread.
 */
class Outbox(private val root: File) {

    @Synchronized
    fun createSession(id: String, startedAtMs: Long, mimeType: String) {
        val dir = File(root, id)
        if (!dir.isDirectory && !dir.mkdirs()) throw IOException("Can't create $dir")
        val meta = Properties()
        meta.setProperty(STARTED, startedAtMs.toString())
        meta.setProperty(MIME, mimeType)
        meta.setProperty(CHUNKS, "0")
        meta.setProperty(BYTES, "0")
        writeMeta(dir, meta)
    }

    /** Saves the next chunk of a session and returns its sequence number. */
    @Synchronized
    fun addChunk(id: String, data: ByteArray): Int {
        val dir = File(root, id)
        val meta = readMeta(dir) ?: throw IOException("Unknown session $id")
        val seq = meta.getProperty(CHUNKS).toInt()
        writeAtomically(File(dir, chunkName(seq)), data)
        meta.setProperty(CHUNKS, (seq + 1).toString())
        meta.setProperty(BYTES, (meta.getProperty(BYTES).toLong() + data.size).toString())
        writeMeta(dir, meta)
        return seq
    }

    /** Marks a session finished. A session that never captured audio is removed. */
    @Synchronized
    fun endSession(id: String, endedAtMs: Long) {
        val dir = File(root, id)
        val meta = readMeta(dir) ?: return
        if (meta.getProperty(CHUNKS).toInt() == 0) {
            dir.deleteRecursively()
            return
        }
        meta.setProperty(ENDED, endedAtMs.toString())
        writeMeta(dir, meta)
    }

    @Synchronized
    fun session(id: String): SessionInfo? = describe(File(root, id))

    /** Newest first. */
    @Synchronized
    fun sessions(): List<SessionInfo> =
        sessionDirs().mapNotNull(::describe).sortedByDescending { it.startedAtMs }

    @Synchronized
    fun pendingChunks(id: String): List<PendingChunk> =
        files(File(root, id))
            .mapNotNull { file ->
                CHUNK_FILE.matchEntire(file.name)?.let { PendingChunk(it.groupValues[1].toInt(), file) }
            }
            .sortedBy { it.seq }

    @Synchronized
    fun markUploaded(chunk: PendingChunk) {
        if (!chunk.file.delete() && chunk.file.exists()) {
            throw IOException("Can't remove ${chunk.file.name}")
        }
    }

    /** The server will never accept this chunk. Keep the audio, but stop retrying it. */
    @Synchronized
    fun markRejected(chunk: PendingChunk) {
        move(chunk.file, File(chunk.file.path + REJECTED_SUFFIX))
    }

    @Synchronized
    fun markSynced(id: String) {
        File(File(root, id), SYNCED).createNewFile()
    }

    /**
     * Closes sessions that were cut off (app killed, phone switched off).
     * Call only when nothing is recording, such as when the app process starts.
     */
    @Synchronized
    fun closeAbandoned() {
        for (dir in sessionDirs()) {
            files(dir).filter { it.name.endsWith(TMP_SUFFIX) }.forEach { it.delete() }
            val meta = readMeta(dir)
            if (meta == null) {
                if (files(dir).none { CHUNK_FILE.matches(it.name) }) dir.deleteRecursively()
                continue
            }
            if (meta.getProperty(ENDED) != null) continue

            // A chunk can reach disk just before the app dies, ahead of the counters.
            val chunks = pendingChunks(dir.name)
            val saved = meta.getProperty(CHUNKS).toInt()
            val uncounted = chunks.filter { it.seq >= saved }
            if (uncounted.isNotEmpty()) {
                meta.setProperty(CHUNKS, (uncounted.last().seq + 1).toString())
                val extra = uncounted.sumOf { it.file.length() }
                meta.setProperty(BYTES, (meta.getProperty(BYTES).toLong() + extra).toString())
            }
            if (meta.getProperty(CHUNKS).toInt() == 0) {
                dir.deleteRecursively()
                continue
            }
            val lastWrite = maxOf(
                File(dir, META).lastModified(),
                chunks.maxOfOrNull { it.file.lastModified() } ?: 0L,
            )
            val started = meta.getProperty(STARTED).toLong()
            meta.setProperty(ENDED, maxOf(lastWrite, started).toString())
            writeMeta(dir, meta)
        }
    }

    /** Forgets old uploaded sessions. Anything not safely on the server is always kept. */
    @Synchronized
    fun prune(keep: Int) {
        sessions()
            .drop(keep)
            .filter { it.synced && it.waitingChunks == 0 && it.rejectedChunks == 0 }
            .forEach { File(root, it.id).deleteRecursively() }
    }

    private fun describe(dir: File): SessionInfo? {
        val meta = readMeta(dir) ?: return null
        val names = files(dir).map { it.name }
        return SessionInfo(
            id = dir.name,
            startedAtMs = meta.getProperty(STARTED).toLong(),
            endedAtMs = meta.getProperty(ENDED)?.toLong(),
            mimeType = meta.getProperty(MIME),
            chunkCount = meta.getProperty(CHUNKS).toInt(),
            byteCount = meta.getProperty(BYTES).toLong(),
            waitingChunks = names.count { CHUNK_FILE.matches(it) },
            rejectedChunks = names.count { it.endsWith(REJECTED_SUFFIX) },
            synced = SYNCED in names,
        )
    }

    private fun sessionDirs(): List<File> = files(root).filter { it.isDirectory }

    private fun files(dir: File): List<File> = dir.listFiles()?.toList() ?: emptyList()

    private fun readMeta(dir: File): Properties? {
        val file = File(dir, META)
        if (!file.isFile) return null
        val meta = Properties()
        file.inputStream().use { meta.load(it) }
        val complete = listOf(STARTED, CHUNKS, BYTES).all { meta.getProperty(it)?.toLongOrNull() != null }
        return if (complete && meta.getProperty(MIME) != null) meta else null
    }

    private fun writeMeta(dir: File, meta: Properties) {
        val bytes = java.io.ByteArrayOutputStream().also { meta.store(it, null) }.toByteArray()
        writeAtomically(File(dir, META), bytes)
    }

    /** Readers see either the old file or the complete new one, never half a file. */
    private fun writeAtomically(target: File, data: ByteArray) {
        val tmp = File(target.path + TMP_SUFFIX)
        try {
            FileOutputStream(tmp).use {
                it.write(data)
                it.fd.sync()
            }
            move(tmp, target)
        } finally {
            if (tmp.exists()) tmp.delete()
        }
    }

    private fun move(from: File, to: File) {
        Files.move(from.toPath(), to.toPath(), StandardCopyOption.ATOMIC_MOVE)
    }

    private fun chunkName(seq: Int) = seq.toString().padStart(6, '0') + ".aac"

    private companion object {
        const val META = "session.properties"
        const val SYNCED = "synced"
        const val TMP_SUFFIX = ".tmp"
        const val REJECTED_SUFFIX = ".rejected"
        const val STARTED = "startedAtMs"
        const val ENDED = "endedAtMs"
        const val MIME = "mimeType"
        const val CHUNKS = "chunkCount"
        const val BYTES = "byteCount"
        val CHUNK_FILE = Regex("""(\d+)\.aac""")
    }
}
