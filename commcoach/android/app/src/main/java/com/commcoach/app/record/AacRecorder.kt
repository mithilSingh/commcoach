package com.commcoach.app.record

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaCodec
import android.media.MediaCodecInfo
import android.media.MediaFormat
import android.media.MediaRecorder
import android.os.SystemClock
import com.commcoach.app.core.Adts
import java.io.IOException

/**
 * Reads the microphone and encodes it to AAC without gaps. The microphone is never restarted
 * between chunks. Single use: create a new one for each session.
 */
class AacRecorder {
    @Volatile
    private var stopRequested = false

    fun requestStop() {
        stopRequested = true
    }

    /**
     * Records on the calling thread until [requestStop]. [onFrame] receives ADTS frames.
     * The caller must already hold the RECORD_AUDIO permission.
     */
    @SuppressLint("MissingPermission")
    fun record(onStarted: () -> Unit, onFrame: (ByteArray) -> Unit) {
        val minBuffer = AudioRecord.getMinBufferSize(
            SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
        )
        if (minBuffer <= 0) throw IOException("This phone can't record in the needed format.")

        var audio: AudioRecord? = null
        var codec: MediaCodec? = null
        try {
            val microphone = AudioRecord(
                MediaRecorder.AudioSource.MIC,
                SAMPLE_RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                // About two seconds, so a slow disk write doesn't drop audio.
                maxOf(minBuffer * 4, SAMPLE_RATE * 4),
            )
            audio = microphone
            if (microphone.state != AudioRecord.STATE_INITIALIZED) {
                throw IOException("Couldn't open the microphone.")
            }

            val encoder = MediaCodec.createEncoderByType(MediaFormat.MIMETYPE_AUDIO_AAC)
            codec = encoder
            encoder.configure(encoderFormat(), null, null, MediaCodec.CONFIGURE_FLAG_ENCODE)
            encoder.start()

            microphone.startRecording()
            if (microphone.recordingState != AudioRecord.RECORDSTATE_RECORDING) {
                throw IOException("The microphone is busy.")
            }
            onStarted()
            encode(microphone, encoder, onFrame)
        } finally {
            audio?.let {
                runCatching { it.stop() }
                it.release()
            }
            codec?.let {
                runCatching { it.stop() }
                it.release()
            }
        }
    }

    private fun encoderFormat(): MediaFormat =
        MediaFormat.createAudioFormat(MediaFormat.MIMETYPE_AUDIO_AAC, SAMPLE_RATE, CHANNELS).apply {
            setInteger(MediaFormat.KEY_AAC_PROFILE, MediaCodecInfo.CodecProfileLevel.AACObjectLC)
            setInteger(MediaFormat.KEY_BIT_RATE, BIT_RATE)
            setInteger(MediaFormat.KEY_MAX_INPUT_SIZE, READ_BYTES)
        }

    private fun encode(audio: AudioRecord, codec: MediaCodec, onFrame: (ByteArray) -> Unit) {
        val info = MediaCodec.BufferInfo()
        var samplesRead = 0L
        var inputDone = false
        var giveUpAtMs = 0L
        var microphoneError: IOException? = null

        while (true) {
            if (!inputDone) {
                val index = codec.dequeueInputBuffer(TIMEOUT_US)
                if (index >= 0) {
                    val timeUs = samplesRead * 1_000_000 / SAMPLE_RATE
                    var bytes = 0
                    if (!stopRequested) {
                        val buffer = codec.getInputBuffer(index) ?: throw IOException("Audio encoder failed.")
                        buffer.clear()
                        bytes = audio.read(buffer, minOf(buffer.capacity(), READ_BYTES))
                        if (bytes < 0) {
                            // Finish encoding what we already have before reporting it.
                            microphoneError = IOException("The microphone stopped (error $bytes).")
                            bytes = 0
                            stopRequested = true
                        }
                    }
                    if (stopRequested && bytes == 0) {
                        codec.queueInputBuffer(index, 0, 0, timeUs, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                        inputDone = true
                        giveUpAtMs = SystemClock.elapsedRealtime() + DRAIN_LIMIT_MS
                    } else {
                        codec.queueInputBuffer(index, 0, bytes, timeUs, 0)
                        samplesRead += bytes / 2
                    }
                }
            }
            val finished = drain(codec, info, if (inputDone) TIMEOUT_US else 0L, onFrame)
            if (finished || (inputDone && SystemClock.elapsedRealtime() > giveUpAtMs)) break
        }
        microphoneError?.let { throw it }
    }

    /** Passes on every frame that is ready. Returns true after the encoder's final output. */
    private fun drain(
        codec: MediaCodec,
        info: MediaCodec.BufferInfo,
        timeoutUs: Long,
        onFrame: (ByteArray) -> Unit,
    ): Boolean {
        while (true) {
            val index = codec.dequeueOutputBuffer(info, timeoutUs)
            if (index == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) continue
            if (index < 0) return false

            val isSetupData = info.flags and MediaCodec.BUFFER_FLAG_CODEC_CONFIG != 0
            if (!isSetupData && info.size > 0) {
                val output = codec.getOutputBuffer(index) ?: throw IOException("Audio encoder failed.")
                output.limit(info.offset + info.size)
                output.position(info.offset)
                val payload = ByteArray(info.size)
                output.get(payload)
                onFrame(Adts.wrap(payload, SAMPLE_RATE, CHANNELS))
            }
            val isLast = info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0
            codec.releaseOutputBuffer(index, false)
            if (isLast) return true
        }
    }

    companion object {
        const val SAMPLE_RATE = 16_000
        const val MIME_TYPE = "audio/aac"
        private const val CHANNELS = 1
        private const val BIT_RATE = 32_000
        private const val READ_BYTES = 2048
        private const val TIMEOUT_US = 10_000L
        private const val DRAIN_LIMIT_MS = 3_000L
    }
}
