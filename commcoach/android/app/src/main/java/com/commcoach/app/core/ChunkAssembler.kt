package com.commcoach.app.core

import java.io.ByteArrayOutputStream

/** Groups encoded frames into chunks that each hold a fixed length of audio. */
class ChunkAssembler(private val framesPerChunk: Int) {
    private val buffer = ByteArrayOutputStream()
    private var frames = 0

    init {
        require(framesPerChunk > 0)
    }

    /** Adds one frame. Returns a finished chunk once enough audio has built up. */
    fun add(frame: ByteArray): ByteArray? {
        buffer.write(frame, 0, frame.size)
        frames++
        return if (frames >= framesPerChunk) flush() else null
    }

    /** Returns whatever is left, or null if there is nothing. */
    fun flush(): ByteArray? {
        if (frames == 0) return null
        val chunk = buffer.toByteArray()
        buffer.reset()
        frames = 0
        return chunk
    }

    companion object {
        fun framesFor(seconds: Int, sampleRate: Int): Int =
            (seconds * sampleRate + Adts.SAMPLES_PER_FRAME - 1) / Adts.SAMPLES_PER_FRAME
    }
}
