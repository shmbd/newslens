package bd.newslens.app.util

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import kotlin.math.abs

object TimeFormatter {
    private val isoFormats = listOf(
        "yyyy-MM-dd'T'HH:mm:ss'Z'",
        "yyyy-MM-dd'T'HH:mm:ss.SSS'Z'",
        "yyyy-MM-dd'T'HH:mm:ssXXX",
    )

    fun parseUtcMillis(iso: String?): Long? {
        if (iso.isNullOrBlank()) return null
        val cleaned = iso.trim()
        for (pattern in isoFormats) {
            try {
                val sdf = SimpleDateFormat(pattern, Locale.US).apply {
                    timeZone = TimeZone.getTimeZone("UTC")
                }
                val date = sdf.parse(cleaned)
                if (date != null) return date.time
            } catch (_: Exception) {
            }
        }
        return null
    }

    fun formatRelative(iso: String?, nowMillis: Long = System.currentTimeMillis()): String {
        val millis = parseUtcMillis(iso) ?: return iso.orEmpty().take(16)
        val diffSeconds = (nowMillis - millis) / 1000L
        if (diffSeconds < 0 && abs(diffSeconds) > 3600) {
            return formatDhakaDateTime(millis)
        }
        return when {
            diffSeconds < 60 -> "Just now"
            diffSeconds < 3600 -> "${diffSeconds / 60}m ago"
            diffSeconds < 86_400 -> "${diffSeconds / 3600}h ago"
            diffSeconds < 604_800 -> "${diffSeconds / 86_400}d ago"
            else -> formatDhakaDateTime(millis)
        }
    }

    fun formatDhakaDateTime(millis: Long): String {
        val sdf = SimpleDateFormat("dd MMM, h:mm a", Locale.US).apply {
            timeZone = TimeZone.getTimeZone("Asia/Dhaka")
        }
        return "${sdf.format(Date(millis))} BST"
    }

    fun formatIsoForDetail(iso: String?): String {
        val millis = parseUtcMillis(iso) ?: return iso.orEmpty()
        return formatDhakaDateTime(millis)
    }
}
