package bd.newslens.app.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.core.stringSetPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import bd.newslens.app.BuildConfig
import bd.newslens.app.data.model.NewsEvent
import bd.newslens.app.data.model.PublishedStory
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "newslens_prefs")

enum class ThemeMode(val key: String, val label: String) {
    SYSTEM("system", "System"),
    LIGHT("light", "Light"),
    DARK("dark", "Dark");

    companion object {
        fun fromKey(key: String?): ThemeMode = entries.firstOrNull { it.key == key } ?: SYSTEM
    }
}

data class AppPreferences(
    val customBaseUrl: String = "",
    val refreshToken: String = "",
    val languageFilter: String = "all",
    val themeMode: ThemeMode = ThemeMode.SYSTEM,
    val bookmarkedEvents: Map<String, NewsEvent> = emptyMap(),
    val bookmarkedStories: Map<String, PublishedStory> = emptyMap(),
) {
    val effectiveBaseUrl: String
        get() = customBaseUrl.trim().ifBlank { BuildConfig.API_BASE_URL }

    val isUsingCustomUrl: Boolean
        get() = customBaseUrl.trim().isNotBlank()
}

class SettingsRepository(private val context: Context) {
    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
    }

    private object Keys {
        val CUSTOM_BASE_URL = stringPreferencesKey("custom_base_url")
        val REFRESH_TOKEN = stringPreferencesKey("refresh_token")
        val LANGUAGE_FILTER = stringPreferencesKey("language_filter")
        val THEME_MODE = stringPreferencesKey("theme_mode")
        val BOOKMARKED_EVENTS_JSON = stringSetPreferencesKey("bookmarked_events_json")
        val BOOKMARKED_STORIES_JSON = stringSetPreferencesKey("bookmarked_stories_json")
    }

    val preferencesFlow: Flow<AppPreferences> = context.dataStore.data.map { prefs ->
        val savedEvents = prefs[Keys.BOOKMARKED_EVENTS_JSON].orEmpty()
            .mapNotNull { encoded ->
                runCatching { json.decodeFromString(NewsEvent.serializer(), encoded) }.getOrNull()
            }
            .associateBy { it.id }

        val savedStories = prefs[Keys.BOOKMARKED_STORIES_JSON].orEmpty()
            .mapNotNull { encoded ->
                runCatching { json.decodeFromString(PublishedStory.serializer(), encoded) }.getOrNull()
            }
            .associateBy { it.id }

        AppPreferences(
            customBaseUrl = prefs[Keys.CUSTOM_BASE_URL].orEmpty(),
            refreshToken = prefs[Keys.REFRESH_TOKEN].orEmpty(),
            languageFilter = prefs[Keys.LANGUAGE_FILTER] ?: "all",
            themeMode = ThemeMode.fromKey(prefs[Keys.THEME_MODE]),
            bookmarkedEvents = savedEvents,
            bookmarkedStories = savedStories,
        )
    }

    suspend fun saveCustomBaseUrl(url: String) {
        context.dataStore.edit { prefs ->
            val cleaned = url.trim().trimEnd('/')
            if (cleaned.isBlank() || cleaned == BuildConfig.API_BASE_URL.trimEnd('/')) {
                prefs.remove(Keys.CUSTOM_BASE_URL)
            } else {
                prefs[Keys.CUSTOM_BASE_URL] = cleaned
            }
        }
    }

    suspend fun saveRefreshToken(token: String) {
        context.dataStore.edit { prefs ->
            val cleaned = token.trim()
            if (cleaned.isBlank()) {
                prefs.remove(Keys.REFRESH_TOKEN)
            } else {
                prefs[Keys.REFRESH_TOKEN] = cleaned
            }
        }
    }

    suspend fun saveLanguageFilter(language: String) {
        context.dataStore.edit { prefs ->
            prefs[Keys.LANGUAGE_FILTER] = language
        }
    }

    suspend fun saveThemeMode(mode: ThemeMode) {
        context.dataStore.edit { prefs ->
            prefs[Keys.THEME_MODE] = mode.key
        }
    }

    suspend fun toggleBookmark(event: NewsEvent) {
        context.dataStore.edit { prefs ->
            val existing = prefs[Keys.BOOKMARKED_EVENTS_JSON].orEmpty()
                .mapNotNull { encoded ->
                    runCatching { json.decodeFromString(NewsEvent.serializer(), encoded) }.getOrNull()
                }
                .associateBy { it.id }
                .toMutableMap()

            if (existing.containsKey(event.id)) {
                existing.remove(event.id)
            } else {
                existing[event.id] = event
            }

            prefs[Keys.BOOKMARKED_EVENTS_JSON] = existing.values
                .map { json.encodeToString(it) }
                .toSet()
        }
    }

    suspend fun toggleStoryBookmark(story: PublishedStory) {
        context.dataStore.edit { prefs ->
            val existing = prefs[Keys.BOOKMARKED_STORIES_JSON].orEmpty()
                .mapNotNull { encoded ->
                    runCatching { json.decodeFromString(PublishedStory.serializer(), encoded) }.getOrNull()
                }
                .associateBy { it.id }
                .toMutableMap()

            if (existing.containsKey(story.id)) {
                existing.remove(story.id)
            } else {
                existing[story.id] = story
            }

            prefs[Keys.BOOKMARKED_STORIES_JSON] = existing.values
                .map { json.encodeToString(it) }
                .toSet()
        }
    }
}
