package com.commcoach.app.core

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException

class AudioFormatTest {
    @Test
    fun adtsHeaderDescribesTheFrame() {
        val frame = Adts.wrap(ByteArray(100) { it.toByte() }, sampleRate = 16_000, channels = 1)
        assertEquals(107, frame.size)
        assertArrayEquals(
            intArrayOf(0xFF, 0xF1, 0x60, 0x40, 0x0D, 0x7F, 0xFC),
            IntArray(7) { frame[it].toInt() and 0xFF },
        )
        assertEquals(99.toByte(), frame.last())
    }

    @Test(expected = IllegalArgumentException::class)
    fun adtsRejectsUnknownSampleRate() {
        Adts.wrap(ByteArray(1), sampleRate = 12_345, channels = 1)
    }

    @Test
    fun chunksHoldTenSecondsAndLoseNothing() {
        val perChunk = ChunkAssembler.framesFor(10, 16_000)
        assertEquals(157, perChunk)
        val assembler = ChunkAssembler(perChunk)
        val frames = List(400) { byteArrayOf(it.toByte(), (it shr 8).toByte()) }
        val chunks = frames.mapNotNull(assembler::add).toMutableList()
        assembler.flush()?.let(chunks::add)

        assertEquals(listOf(314, 314, 172), chunks.map { it.size })
        assertArrayEquals(join(frames), join(chunks))
        assertNull(assembler.flush())
    }

    private fun join(parts: List<ByteArray>) = parts.fold(ByteArray(0)) { all, part -> all + part }
}

class OutboxTest {
    @get:Rule
    val folder = TemporaryFolder()

    private fun outbox() = Outbox(File(folder.root, "outbox"))

    @Test
    fun chunksAreNumberedAndSurviveARestart() {
        outbox().apply {
            createSession("a", 1_000, "audio/aac")
            assertEquals(0, addChunk("a", byteArrayOf(1, 2)))
            assertEquals(1, addChunk("a", byteArrayOf(3)))
        }
        val reopened = outbox()
        val session = reopened.session("a")!!
        assertEquals(2, session.chunkCount)
        assertEquals(3L, session.byteCount)
        assertEquals(listOf(0, 1), reopened.pendingChunks("a").map { it.seq })
    }

    @Test
    fun numberingContinuesAfterEarlierChunksAreUploaded() {
        val box = outbox()
        box.createSession("a", 1_000, "audio/aac")
        box.addChunk("a", byteArrayOf(1))
        box.markUploaded(box.pendingChunks("a").single())
        assertEquals(1, box.addChunk("a", byteArrayOf(2)))
    }

    @Test
    fun sessionWithoutAudioIsRemoved() {
        val box = outbox()
        box.createSession("a", 1_000, "audio/aac")
        box.endSession("a", 2_000)
        assertNull(box.session("a"))
    }

    @Test
    fun cutOffSessionIsClosedAndUncountedChunkRecovered() {
        val box = outbox()
        box.createSession("a", 1_000, "audio/aac")
        box.addChunk("a", byteArrayOf(1, 2))
        // The app died after writing chunk 1 but before updating the counters.
        File(folder.root, "outbox/a/000001.aac").writeBytes(byteArrayOf(3, 4, 5))
        File(folder.root, "outbox/a/000002.aac.tmp").writeBytes(byteArrayOf(9))
        box.createSession("empty", 1_000, "audio/aac")

        box.closeAbandoned()

        val session = box.session("a")!!
        assertNotNull(session.endedAtMs)
        assertEquals(2, session.chunkCount)
        assertEquals(5L, session.byteCount)
        assertTrue(!File(folder.root, "outbox/a/000002.aac.tmp").exists())
        assertNull(box.session("empty"))
    }

    @Test
    fun pruneNeverDropsAudioTheServerDoesNotHave() {
        val box = outbox()
        for ((index, id) in listOf("waiting", "rejected", "old", "new").withIndex()) {
            box.createSession(id, index.toLong(), "audio/aac")
            box.addChunk(id, byteArrayOf(1))
            box.endSession(id, 10)
        }
        box.markRejected(box.pendingChunks("rejected").single())
        box.markSynced("rejected")
        for (id in listOf("old", "new")) {
            box.markUploaded(box.pendingChunks(id).single())
            box.markSynced(id)
        }

        box.prune(keep = 1)

        assertEquals(listOf("new", "rejected", "waiting"), box.sessions().map { it.id })
    }
}

private class FakeApi : UploadApi {
    val calls = mutableListOf<String>()
    var offline = false
    val chunkErrors = mutableMapOf<Int, Int>()
    var afterChunk: (Int) -> Unit = {}

    private fun call(name: String) {
        if (offline) throw IOException("no route to host")
        calls += name
    }

    override fun saveProfile(profile: CoachProfile) = call("profile")

    override fun openSession(session: SessionInfo): Long {
        call("open ${session.id}")
        return 7
    }

    override fun uploadChunk(serverSessionId: Long, seq: Int, data: ByteArray) {
        chunkErrors[seq]?.let { throw HttpStatusException(it, "nope") }
        call("chunk $seq")
        afterChunk(seq)
    }

    override fun endSession(serverSessionId: Long, endedAtMs: Long) = call("end $endedAtMs")
}

class UploaderTest {
    @get:Rule
    val folder = TemporaryFolder()

    private val profile = CoachProfile(listOf("clarity"), null, 1)
    private val api = FakeApi()
    private val box by lazy { Outbox(File(folder.root, "outbox")) }
    private fun run() = Uploader(box, api).run(profile)

    private fun record(id: String, startedAt: Long, chunks: Int, endedAt: Long?) {
        box.createSession(id, startedAt, "audio/aac")
        repeat(chunks) { box.addChunk(id, byteArrayOf(it.toByte())) }
        if (endedAt != null) box.endSession(id, endedAt)
    }

    @Test
    fun sendsOldestFirstThenEndsEachSession() {
        record("second", 200, 1, 250)
        record("first", 100, 2, 150)

        assertEquals(Uploader.Outcome.Done, run())

        assertEquals(
            listOf("profile", "open first", "chunk 0", "chunk 1", "end 150", "open second", "chunk 0", "end 250"),
            api.calls,
        )
        assertTrue(box.sessions().all { it.synced && it.waitingChunks == 0 })
    }

    @Test
    fun keepsEverythingWhileOfflineAndSendsItLater() {
        record("a", 100, 3, 150)
        api.offline = true
        assertTrue(run() is Uploader.Outcome.Retry)
        assertEquals(3, box.session("a")!!.waitingChunks)

        api.offline = false
        assertEquals(Uploader.Outcome.Done, run())
        assertTrue(box.session("a")!!.synced)
    }

    @Test
    fun resumesAfterLosingTheConnectionPartWay() {
        record("a", 100, 3, 150)
        api.afterChunk = { if (it == 0) api.offline = true }
        assertTrue(run() is Uploader.Outcome.Retry)
        assertEquals(listOf(1, 2), box.pendingChunks("a").map { it.seq })

        api.offline = false
        api.afterChunk = {}
        api.calls.clear()
        assertEquals(Uploader.Outcome.Done, run())
        assertEquals(listOf("profile", "open a", "chunk 1", "chunk 2", "end 150"), api.calls)
    }

    @Test
    fun badChunkIsKeptAsideWithoutBlockingTheRest() {
        record("a", 100, 3, 150)
        api.chunkErrors[1] = 413
        assertEquals(Uploader.Outcome.Done, run())
        val session = box.session("a")!!
        assertEquals(1, session.rejectedChunks)
        assertTrue(session.synced)
        assertTrue("chunk 2" in api.calls)
    }

    @Test
    fun missingServerSessionIsRetriedAndNothingIsThrownAway() {
        record("a", 100, 2, 150)
        api.chunkErrors[0] = 404
        assertTrue(run() is Uploader.Outcome.Retry)
        assertEquals(2, box.session("a")!!.waitingChunks)
        assertEquals(0, box.session("a")!!.rejectedChunks)
    }

    @Test
    fun liveSessionIsNotEnded() {
        record("a", 100, 1, null)
        assertEquals(Uploader.Outcome.Done, run())
        assertTrue(api.calls.none { it.startsWith("end") })
        assertTrue(!box.session("a")!!.synced)
    }

    @Test
    fun lastChunkArrivingDuringAnUploadIsNotSkipped() {
        record("a", 100, 1, null)
        api.afterChunk = {
            if (it == 0) {
                box.addChunk("a", byteArrayOf(2))
                box.endSession("a", 180)
            }
        }
        run()
        assertTrue(!box.session("a")!!.synced)

        run()
        assertTrue(box.session("a")!!.synced)
        assertEquals(listOf("chunk 1", "end 180"), api.calls.takeLast(2))
    }

    @Test
    fun stopsWhenAsked() {
        record("a", 100, 2, 150)
        assertTrue(Uploader(box, api).run(profile) { true } is Uploader.Outcome.Retry)
        assertEquals(2, box.session("a")!!.waitingChunks)
    }
}

class TextTest {
    @Test
    fun formatsTimeAndSize() {
        assertEquals("00:00", formatDuration(-3))
        assertEquals("02:05", formatDuration(125))
        assertEquals("1:00:01", formatDuration(3601))
        assertEquals("512 B", formatBytes(512))
        assertEquals("39 KB", formatBytes(40_000))
    }

    @Test
    fun checksServerAddresses() {
        assertEquals("http://10.0.2.2:8000", normalizeServerUrl(" http://10.0.2.2:8000/ "))
        assertEquals("https://coach.example.com", normalizeServerUrl("https://coach.example.com"))
        for (bad in listOf("", "10.0.2.2:8000", "ftp://host", "http://", "http://bad host", "http://h:99999", "http://h?x=1")) {
            assertNull(bad, normalizeServerUrl(bad))
        }
    }
}
