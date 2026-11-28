package com.commcoach.app.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val LiveRed = Color(0xFFE5483D)

private val LightColors = lightColorScheme(
    primary = Color(0xFF151515),
    onPrimary = Color(0xFFFAFAFA),
    background = Color(0xFFFAFAFA),
    onBackground = Color(0xFF151515),
    surface = Color(0xFFFAFAFA),
    onSurface = Color(0xFF151515),
    surfaceVariant = Color(0xFFFFFFFF),
    onSurfaceVariant = Color(0xFF6B6B70),
    outline = Color(0xFFC9C9CE),
    outlineVariant = Color(0xFFE3E3E6),
    error = LiveRed,
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFFF2F2F2),
    onPrimary = Color(0xFF0F0F10),
    background = Color(0xFF0F0F10),
    onBackground = Color(0xFFF2F2F2),
    surface = Color(0xFF0F0F10),
    onSurface = Color(0xFFF2F2F2),
    surfaceVariant = Color(0xFF17171A),
    onSurfaceVariant = Color(0xFF9A9AA1),
    outline = Color(0xFF45454B),
    outlineVariant = Color(0xFF26262A),
    error = LiveRed,
)

@Composable
fun CommCoachTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (isSystemInDarkTheme()) DarkColors else LightColors,
        content = content,
    )
}
