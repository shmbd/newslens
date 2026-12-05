package bd.newslens.app.util

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.browser.customtabs.CustomTabColorSchemeParams
import androidx.browser.customtabs.CustomTabsIntent

object BrowserLauncher {
    fun openUrl(context: Context, url: String) {
        val trimmed = url.trim()
        if (!trimmed.startsWith("https://") && !trimmed.startsWith("http://")) return
        val uri = Uri.parse(trimmed)
        try {
            val colorParams = CustomTabColorSchemeParams.Builder()
                .setToolbarColor(0xFF0E5A43.toInt())
                .build()
            val intent = CustomTabsIntent.Builder()
                .setDefaultColorSchemeParams(colorParams)
                .setShowTitle(true)
                .build()
            intent.launchUrl(context, uri)
        } catch (_: Exception) {
            runCatching {
                context.startActivity(Intent(Intent.ACTION_VIEW, uri))
            }
        }
    }

    fun shareEvent(context: Context, title: String, summary: String, firstArticleUrl: String?) {
        val body = buildString {
            append(title)
            if (summary.isNotBlank()) {
                append("\n\n")
                append(summary)
            }
            if (!firstArticleUrl.isNullOrBlank()) {
                append("\n\n")
                append(firstArticleUrl)
            }
            append("\n\nShared via NewsLens BD")
        }
        val intent = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, title)
            putExtra(Intent.EXTRA_TEXT, body)
        }
        runCatching {
            context.startActivity(Intent.createChooser(intent, "Share story"))
        }
    }
}
