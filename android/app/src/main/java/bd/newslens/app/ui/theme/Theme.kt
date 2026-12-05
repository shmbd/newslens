package bd.newslens.app.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import bd.newslens.app.data.local.ThemeMode

private val LightColorScheme = lightColorScheme(
    primary = Color(0xFF0E5A43),
    onPrimary = Color(0xFFFFFFFF),
    primaryContainer = Color(0xFFCDEEE0),
    onPrimaryContainer = Color(0xFF062C20),
    secondary = Color(0xFFB83B32),
    onSecondary = Color(0xFFFFFFFF),
    secondaryContainer = Color(0xFFFFDAD6),
    onSecondaryContainer = Color(0xFF410002),
    tertiary = Color(0xFF2D5F7E),
    onTertiary = Color(0xFFFFFFFF),
    tertiaryContainer = Color(0xFFCDE5FF),
    onTertiaryContainer = Color(0xFF001D31),
    background = Color(0xFFF7F6F2),
    onBackground = Color(0xFF171D1B),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF171D1B),
    surfaceVariant = Color(0xFFEBEAE4),
    onSurfaceVariant = Color(0xFF444D49),
    outline = Color(0xFF747D79),
    outlineVariant = Color(0xFFD6D5CE),
)

private val DarkColorScheme = darkColorScheme(
    primary = Color(0xFF7AD9B6),
    onPrimary = Color(0xFF003828),
    primaryContainer = Color(0xFF0A4D38),
    onPrimaryContainer = Color(0xFFCDEEE0),
    secondary = Color(0xFFFFB4AB),
    onSecondary = Color(0xFF690005),
    secondaryContainer = Color(0xFF8C211B),
    onSecondaryContainer = Color(0xFFFFDAD6),
    tertiary = Color(0xFF9ACCF1),
    onTertiary = Color(0xFF003351),
    tertiaryContainer = Color(0xFF114A6B),
    onTertiaryContainer = Color(0xFFCDE5FF),
    background = Color(0xFF101413),
    onBackground = Color(0xFFE4E7E4),
    surface = Color(0xFF171C1A),
    onSurface = Color(0xFFE4E7E4),
    surfaceVariant = Color(0xFF252C29),
    onSurfaceVariant = Color(0xFFB8C2BD),
    outline = Color(0xFF828C87),
    outlineVariant = Color(0xFF343D39),
)

@Composable
fun NewsLensTheme(
    themeMode: ThemeMode = ThemeMode.SYSTEM,
    content: @Composable () -> Unit,
) {
    val darkTheme = when (themeMode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
    }

    MaterialTheme(
        colorScheme = if (darkTheme) DarkColorScheme else LightColorScheme,
        typography = NewsLensTypography,
        content = content,
    )
}
