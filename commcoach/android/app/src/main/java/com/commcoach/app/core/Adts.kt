package com.commcoach.app.core

/**
 * Puts a 7-byte ADTS header on a raw AAC-LC frame. Every frame then describes itself,
 * so chunks can be joined byte for byte into one playable .aac file.
 */
object Adts {
    const val HEADER_SIZE = 7
    const val SAMPLES_PER_FRAME = 1024

    private val SAMPLE_RATES = intArrayOf(
        96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350,
    )

    fun wrap(payload: ByteArray, sampleRate: Int, channels: Int): ByteArray {
        val rateIndex = SAMPLE_RATES.indexOf(sampleRate)
        require(rateIndex >= 0) { "Unsupported sample rate: $sampleRate" }
        require(channels in 1..2) { "Unsupported channel count: $channels" }
        val length = payload.size + HEADER_SIZE
        require(length <= 0x1FFF) { "AAC frame too large: $length bytes" }

        val frame = ByteArray(length)
        frame[0] = 0xFF.toByte()
        frame[1] = 0xF1.toByte() // MPEG-4, no CRC
        // Profile bits hold (audio object type - 1); AAC-LC is object type 2.
        frame[2] = ((1 shl 6) or (rateIndex shl 2) or (channels shr 2)).toByte()
        frame[3] = (((channels and 3) shl 6) or (length shr 11)).toByte()
        frame[4] = ((length shr 3) and 0xFF).toByte()
        frame[5] = (((length and 7) shl 5) or 0x1F).toByte()
        frame[6] = 0xFC.toByte()
        payload.copyInto(frame, HEADER_SIZE)
        return frame
    }
}
