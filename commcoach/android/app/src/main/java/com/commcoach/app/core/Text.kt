package com.commcoach.app.core

import java.net.URI
import java.net.URISyntaxException

fun formatDuration(totalSeconds: Long): String {
    val s = totalSeconds.coerceAtLeast(0)
    val hours = s / 3600
    val minutes = ((s % 3600) / 60).toString().padStart(2, '0')
    val seconds = (s % 60).toString().padStart(2, '0')
    return if (hours > 0) "$hours:$minutes:$seconds" else "$minutes:$seconds"
}

fun formatBytes(bytes: Long): String = when {
    bytes < 1024 -> "$bytes B"
    bytes < 1024 * 1024 -> "${(bytes + 512) / 1024} KB"
    else -> String.format("%.1f MB", bytes / (1024.0 * 1024.0))
}

/** Returns a tidy server address, or null if the text isn't a usable http(s) address. */
fun normalizeServerUrl(input: String): String? {
    val text = input.trim().trimEnd('/')
    val uri = try {
        URI(text)
    } catch (e: URISyntaxException) {
        return null
    }
    val schemeOk = uri.scheme == "http" || uri.scheme == "https"
    val portOk = uri.port == -1 || uri.port in 1..65535
    val extras = uri.rawQuery != null || uri.rawFragment != null || uri.rawUserInfo != null
    return if (schemeOk && portOk && !extras && !uri.host.isNullOrEmpty()) text else null
}
