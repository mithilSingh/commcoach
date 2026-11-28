package com.commcoach.app.core

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

class HttpStatusException(val status: Int, detail: String) : IOException(detail)

data class RequestBody(val contentType: String, val bytes: ByteArray)

/** A very small HTTP client built on what Android already ships with. */
class HttpTransport(private val baseUrl: String, private val clientId: String) {

    fun request(method: String, path: String, body: RequestBody? = null): String {
        val connection = URL(baseUrl + path).openConnection() as? HttpURLConnection
            ?: throw IOException("The server address must start with http:// or https://")
        try {
            connection.requestMethod = method
            connection.connectTimeout = CONNECT_TIMEOUT_MS
            connection.readTimeout = READ_TIMEOUT_MS
            connection.instanceFollowRedirects = false
            connection.setRequestProperty("X-Client-Id", clientId)
            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", body.contentType)
                connection.setFixedLengthStreamingMode(body.bytes.size)
                connection.outputStream.use { it.write(body.bytes) }
            }
            val status = connection.responseCode
            if (status in 200..299) {
                return connection.inputStream.use { it.readBytes().toString(Charsets.UTF_8) }
            }
            val error = connection.errorStream?.use { it.readBytes().toString(Charsets.UTF_8) }.orEmpty()
            throw HttpStatusException(status, error)
        } finally {
            connection.disconnect()
        }
    }

    companion object {
        private const val CONNECT_TIMEOUT_MS = 10_000
        private const val READ_TIMEOUT_MS = 30_000

        fun json(text: String) = RequestBody("application/json; charset=utf-8", text.toByteArray())

        /** A multipart/form-data body holding one file. [field] and [fileName] must be plain ASCII. */
        fun file(field: String, fileName: String, mimeType: String, data: ByteArray): RequestBody {
            val boundary = "commcoach-${UUID.randomUUID()}"
            val head = "--$boundary\r\n" +
                "Content-Disposition: form-data; name=\"$field\"; filename=\"$fileName\"\r\n" +
                "Content-Type: $mimeType\r\n\r\n"
            val out = ByteArrayOutputStream(data.size + 512)
            out.write(head.toByteArray(Charsets.US_ASCII))
            out.write(data)
            out.write("\r\n--$boundary--\r\n".toByteArray(Charsets.US_ASCII))
            return RequestBody("multipart/form-data; boundary=$boundary", out.toByteArray())
        }
    }
}
