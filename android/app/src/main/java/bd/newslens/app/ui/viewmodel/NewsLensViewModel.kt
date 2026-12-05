package bd.newslens.app.ui.viewmodel

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import bd.newslens.app.data.SamplePreviewData
import bd.newslens.app.data.local.AppPreferences
import bd.newslens.app.data.local.SettingsRepository
import bd.newslens.app.data.local.ThemeMode
import bd.newslens.app.data.model.CreateSourcePayload
import bd.newslens.app.data.model.EditorialLogItem
import bd.newslens.app.data.model.HealthResponse
import bd.newslens.app.data.model.NewsEvent
import bd.newslens.app.data.model.NewsSource
import bd.newslens.app.data.model.NewsroomRunResponse
import bd.newslens.app.data.model.PublishedStory
import bd.newslens.app.data.model.RefreshResponse
import bd.newslens.app.data.model.UpdateSourcePayload
import bd.newslens.app.data.network.ApiException
import bd.newslens.app.data.network.NewsLensApiClient
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class NewsLensUiState(
    val preferences: AppPreferences = AppPreferences(),
    // AI Newsroom Published Bangla Edition (/api/edition)
    val stories: List<PublishedStory> = emptyList(),
    val isLoadingEdition: Boolean = false,
    val editionError: String? = null,
    val selectedScope: String = "all", // "all" | "national" | "global"
    val selectedCategory: String = "সব",
    val editionSearchQuery: String = "",
    val showSavedStoriesOnly: Boolean = false,
    val isRunningNewsroom: Boolean = false,
    val lastNewsroomRun: NewsroomRunResponse? = null,
    val newsroomMessage: String? = null,
    val editorialLogs: List<EditorialLogItem> = emptyList(),
    // Raw Wire Events (/api/events)
    val events: List<NewsEvent> = emptyList(),
    val totalArticles: Int = 0,
    val lastGeneratedAt: String = "",
    val isLoadingEvents: Boolean = false,
    val eventsError: String? = null,
    val isPlaceholderBackend: Boolean = false,
    val isDemoMode: Boolean = false,
    val selectedSourceId: String? = null,
    val selectedSourceName: String? = null,
    val searchQuery: String = "",
    val showBookmarksOnly: Boolean = false,
    // Dynamic Sources (/api/sources)
    val sources: List<NewsSource> = emptyList(),
    val isLoadingSources: Boolean = false,
    val sourcesError: String? = null,
    val isMutatingSource: Boolean = false,
    val sourceStatusMessage: String? = null,
    // Backend Health & Sync
    val health: HealthResponse? = null,
    val isCheckingHealth: Boolean = false,
    val healthError: String? = null,
    val isRefreshingBackend: Boolean = false,
    val lastManualRefresh: RefreshResponse? = null,
    val refreshMessage: String? = null,
) {
    val displayedStories: List<PublishedStory>
        get() {
            val base = if (showSavedStoriesOnly) {
                preferences.bookmarkedStories.values.sortedByDescending { it.publishedAt }
            } else {
                stories
            }
            val q = editionSearchQuery.trim()
            return base.filter { story ->
                val matchesScope = selectedScope == "all" || story.scope == selectedScope
                val matchesCat = selectedCategory == "সব" || story.category == selectedCategory
                val matchesQuery = q.isEmpty() ||
                    story.headlineBn.contains(q, ignoreCase = true) ||
                    story.leadBn.contains(q, ignoreCase = true) ||
                    story.bodyBn.contains(q, ignoreCase = true) ||
                    story.category.contains(q, ignoreCase = true)
                matchesScope && matchesCat && matchesQuery
            }
        }

    val displayedEvents: List<NewsEvent>
        get() {
            val base = if (showBookmarksOnly) {
                preferences.bookmarkedEvents.values.sortedByDescending { it.publishedAt }
            } else {
                events
            }
            return base.filter { event ->
                val matchesLang = preferences.languageFilter == "all" ||
                    event.languages.contains(preferences.languageFilter) ||
                    event.articles.any { it.language == preferences.languageFilter }
                val matchesSource = selectedSourceId == null ||
                    event.articles.any { it.sourceId == selectedSourceId }
                val q = searchQuery.trim()
                val matchesQuery = q.isEmpty() ||
                    event.title.contains(q, ignoreCase = true) ||
                    event.summary.contains(q, ignoreCase = true) ||
                    event.articles.any {
                        it.title.contains(q, ignoreCase = true) ||
                            it.sourceName.contains(q, ignoreCase = true)
                    }
                matchesLang && matchesSource && matchesQuery
            }
        }
}

class NewsLensViewModel(application: Application) : AndroidViewModel(application) {
    private val settingsRepository = SettingsRepository(application.applicationContext)
    private val apiClient = NewsLensApiClient()

    private val _uiState = MutableStateFlow(NewsLensUiState())
    val uiState: StateFlow<NewsLensUiState> = _uiState.asStateFlow()

    init {
        viewModelScope.launch {
            settingsRepository.preferencesFlow.collect { prefs ->
                val placeholder = apiClient.isPlaceholderBaseUrl(prefs.effectiveBaseUrl)
                _uiState.update {
                    it.copy(
                        preferences = prefs,
                        isPlaceholderBackend = placeholder,
                    )
                }
            }
        }

        viewModelScope.launch {
            val initialPrefs = settingsRepository.preferencesFlow.first()
            if (apiClient.isPlaceholderBaseUrl(initialPrefs.effectiveBaseUrl)) {
                _uiState.update {
                    it.copy(
                        isPlaceholderBackend = true,
                        sources = SamplePreviewData.sources,
                    )
                }
            } else {
                refreshEdition()
                refreshEvents()
                loadSources()
            }
        }
    }

    fun refreshEdition() {
        val state = _uiState.value
        val baseUrl = state.preferences.effectiveBaseUrl
        viewModelScope.launch {
            _uiState.update { it.copy(isLoadingEdition = true, editionError = null) }
            try {
                val response = apiClient.fetchEdition(
                    baseUrl = baseUrl,
                    limit = 40,
                    scope = state.selectedScope,
                    category = state.selectedCategory.takeIf { it != "সব" },
                    query = state.editionSearchQuery.takeIf { it.isNotBlank() },
                )
                _uiState.update {
                    it.copy(
                        stories = response.stories,
                        isLoadingEdition = false,
                        editionError = null,
                        isPlaceholderBackend = false,
                    )
                }
            } catch (e: ApiException) {
                _uiState.update {
                    it.copy(
                        isLoadingEdition = false,
                        editionError = e.message,
                        isPlaceholderBackend = e.isPlaceholderUrl,
                    )
                }
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isLoadingEdition = false,
                        editionError = e.message ?: "সংবাদ লোড করা যায়নি",
                    )
                }
            }
        }
    }

    fun triggerNewsroomRun(maxStories: Int = 4) {
        val prefs = _uiState.value.preferences
        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    isRunningNewsroom = true,
                    newsroomMessage = "AI Journalist ও AI Editor শীর্ষ সংবাদ বিশ্লেষণ করছেন…",
                )
            }
            try {
                val res = apiClient.runNewsroom(
                    baseUrl = prefs.effectiveBaseUrl,
                    refreshToken = prefs.refreshToken,
                    maxStories = maxStories,
                )
                val msg = buildString {
                    append("প্রকাশিত: ${res.published}")
                    if (res.updated > 0) append(" · আপডেট: ${res.updated}")
                    if (res.held > 0) append(" · স্থগিত: ${res.held}")
                    append(" · কম গুরুত্ব বাদ: ${res.droppedLowPriority}")
                }
                _uiState.update {
                    it.copy(
                        isRunningNewsroom = false,
                        lastNewsroomRun = res,
                        newsroomMessage = msg,
                    )
                }
                refreshEdition()
                loadEditorialLogs()
                checkBackendHealth()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isRunningNewsroom = false,
                        newsroomMessage = "AI নিউজরুম ত্রুটি: ${e.message ?: "অজানা ত্রুটি"}",
                    )
                }
            }
        }
    }

    fun loadEditorialLogs() {
        val baseUrl = _uiState.value.preferences.effectiveBaseUrl
        viewModelScope.launch {
            runCatching {
                apiClient.fetchEditorialLogs(baseUrl = baseUrl, limit = 25)
            }.onSuccess { resp ->
                _uiState.update { it.copy(editorialLogs = resp.logs) }
            }
        }
    }

    fun setEditionScope(scope: String) {
        _uiState.update { it.copy(selectedScope = scope, showSavedStoriesOnly = false) }
        if (!_uiState.value.isPlaceholderBackend) {
            refreshEdition()
        }
    }

    fun setEditionCategory(category: String) {
        _uiState.update { it.copy(selectedCategory = category, showSavedStoriesOnly = false) }
        if (!_uiState.value.isPlaceholderBackend) {
            refreshEdition()
        }
    }

    fun setEditionSearchQuery(query: String) {
        _uiState.update { it.copy(editionSearchQuery = query) }
    }

    fun toggleSavedStoriesOnly() {
        _uiState.update { it.copy(showSavedStoriesOnly = !it.showSavedStoriesOnly) }
    }

    fun toggleStoryBookmark(story: PublishedStory) {
        viewModelScope.launch {
            settingsRepository.toggleStoryBookmark(story)
        }
    }

    fun findStoryById(storyId: String): PublishedStory? {
        return _uiState.value.stories.firstOrNull { it.id == storyId }
            ?: _uiState.value.preferences.bookmarkedStories[storyId]
    }

    fun enableDemoPreview() {
        _uiState.update {
            it.copy(
                isDemoMode = true,
                events = SamplePreviewData.events,
                sources = SamplePreviewData.sources,
                totalArticles = SamplePreviewData.events.sumOf { e -> e.articles.size },
                lastGeneratedAt = "Sample Preview",
                eventsError = null,
                sourcesError = null,
                isLoadingEvents = false,
            )
        }
    }

    fun disableDemoAndLoadLive() {
        _uiState.update { it.copy(isDemoMode = false) }
        refreshEdition()
        refreshEvents()
        loadSources()
    }

    fun refreshEvents() {
        val state = _uiState.value
        if (state.isDemoMode) {
            enableDemoPreview()
            return
        }
        val baseUrl = state.preferences.effectiveBaseUrl
        viewModelScope.launch {
            _uiState.update { it.copy(isLoadingEvents = true, eventsError = null) }
            try {
                val response = apiClient.fetchEvents(
                    baseUrl = baseUrl,
                    limit = 30,
                    language = state.preferences.languageFilter,
                    sourceId = state.selectedSourceId,
                    query = state.searchQuery.takeIf { it.isNotBlank() },
                )
                _uiState.update {
                    it.copy(
                        events = response.events,
                        totalArticles = response.totalArticles,
                        lastGeneratedAt = response.generatedAt,
                        isLoadingEvents = false,
                        eventsError = null,
                        isPlaceholderBackend = false,
                    )
                }
            } catch (e: ApiException) {
                _uiState.update {
                    it.copy(
                        isLoadingEvents = false,
                        eventsError = e.message,
                        isPlaceholderBackend = e.isPlaceholderUrl,
                    )
                }
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isLoadingEvents = false,
                        eventsError = e.message ?: "Failed to load events",
                    )
                }
            }
        }
    }

    fun loadSources() {
        val state = _uiState.value
        if (state.isDemoMode) {
            _uiState.update { it.copy(sources = SamplePreviewData.sources, sourcesError = null) }
            return
        }
        val baseUrl = state.preferences.effectiveBaseUrl
        viewModelScope.launch {
            _uiState.update { it.copy(isLoadingSources = true, sourcesError = null) }
            try {
                val response = apiClient.fetchSources(baseUrl, includeDisabled = true)
                _uiState.update {
                    it.copy(
                        sources = response.sources,
                        isLoadingSources = false,
                        sourcesError = null,
                    )
                }
            } catch (e: ApiException) {
                _uiState.update {
                    it.copy(
                        isLoadingSources = false,
                        sourcesError = e.message,
                        sources = it.sources.ifEmpty { SamplePreviewData.sources },
                    )
                }
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isLoadingSources = false,
                        sourcesError = e.message ?: "Failed to load sources",
                    )
                }
            }
        }
    }

    fun addSource(
        name: String,
        nativeName: String,
        language: String,
        category: String,
        homepageUrl: String,
        feedUrl: String,
        onSuccess: () -> Unit,
    ) {
        val prefs = _uiState.value.preferences
        viewModelScope.launch {
            _uiState.update { it.copy(isMutatingSource = true, sourceStatusMessage = null) }
            try {
                val created = apiClient.createSource(
                    baseUrl = prefs.effectiveBaseUrl,
                    refreshToken = prefs.refreshToken,
                    payload = CreateSourcePayload(
                        name = name.trim(),
                        nativeName = nativeName.trim(),
                        language = language,
                        category = category.trim().ifBlank { "National" },
                        homepageUrl = homepageUrl.trim(),
                        feedUrl = feedUrl.trim().ifBlank { null },
                        enabled = true,
                    ),
                )
                onSuccess()
                val refreshNote = runCatching {
                    val res = apiClient.triggerRefresh(
                        baseUrl = prefs.effectiveBaseUrl,
                        refreshToken = prefs.refreshToken,
                        sourceId = created.source.id,
                    )
                    " · fetched ${res.articlesUpserted} articles"
                }.getOrDefault("")

                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = "Added ${created.source.name}$refreshNote",
                    )
                }
                loadSources()
                refreshEvents()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = "Could not add source: ${e.message ?: "unknown error"}",
                    )
                }
            }
        }
    }

    fun toggleSourceEnabled(source: NewsSource, enabled: Boolean) {
        val prefs = _uiState.value.preferences
        viewModelScope.launch {
            _uiState.update { it.copy(isMutatingSource = true, sourceStatusMessage = null) }
            try {
                apiClient.updateSource(
                    baseUrl = prefs.effectiveBaseUrl,
                    refreshToken = prefs.refreshToken,
                    sourceId = source.id,
                    payload = UpdateSourcePayload(enabled = enabled),
                )
                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = "${source.name} ${if (enabled) "enabled" else "paused"}",
                    )
                }
                loadSources()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = "Update failed: ${e.message ?: "unknown error"}",
                    )
                }
            }
        }
    }

    fun deleteSource(source: NewsSource) {
        val prefs = _uiState.value.preferences
        viewModelScope.launch {
            _uiState.update { it.copy(isMutatingSource = true, sourceStatusMessage = null) }
            try {
                apiClient.deleteSource(
                    baseUrl = prefs.effectiveBaseUrl,
                    refreshToken = prefs.refreshToken,
                    sourceId = source.id,
                )
                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = "Removed ${source.name}",
                    )
                }
                loadSources()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = "Delete failed: ${e.message ?: "unknown error"}",
                    )
                }
            }
        }
    }

    fun refreshSingleSource(source: NewsSource) {
        val prefs = _uiState.value.preferences
        viewModelScope.launch {
            _uiState.update { it.copy(isMutatingSource = true, sourceStatusMessage = "Refreshing ${source.name}…") }
            try {
                val res = apiClient.triggerRefresh(
                    baseUrl = prefs.effectiveBaseUrl,
                    refreshToken = prefs.refreshToken,
                    sourceId = source.id,
                )
                val msg = if (res.errors.isNotEmpty()) {
                    "${source.name}: ${res.errors.first()}"
                } else {
                    "${source.name}: fetched ${res.articlesUpserted} articles"
                }
                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = msg,
                    )
                }
                loadSources()
                refreshEvents()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isMutatingSource = false,
                        sourceStatusMessage = "Refresh failed: ${e.message ?: "unknown error"}",
                    )
                }
            }
        }
    }

    fun clearSourceStatusMessage() {
        _uiState.update { it.copy(sourceStatusMessage = null) }
    }

    fun checkBackendHealth() {
        val baseUrl = _uiState.value.preferences.effectiveBaseUrl
        viewModelScope.launch {
            _uiState.update { it.copy(isCheckingHealth = true, healthError = null) }
            try {
                val health = apiClient.fetchHealth(baseUrl)
                _uiState.update {
                    it.copy(
                        health = health,
                        isCheckingHealth = false,
                        healthError = null,
                    )
                }
                loadEditorialLogs()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        health = null,
                        isCheckingHealth = false,
                        healthError = e.message ?: "Health check failed",
                    )
                }
            }
        }
    }

    fun triggerManualRefresh() {
        val prefs = _uiState.value.preferences
        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    isRefreshingBackend = true,
                    refreshMessage = null,
                    lastManualRefresh = null,
                )
            }
            try {
                val result = apiClient.triggerRefresh(
                    baseUrl = prefs.effectiveBaseUrl,
                    refreshToken = prefs.refreshToken,
                    runNewsroom = false,
                )
                _uiState.update {
                    it.copy(
                        isRefreshingBackend = false,
                        lastManualRefresh = result,
                        refreshMessage = "Checked ${result.sourcesChecked} sources · ${result.articlesUpserted} articles updated",
                        isDemoMode = false,
                    )
                }
                checkBackendHealth()
                loadSources()
                refreshEvents()
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isRefreshingBackend = false,
                        refreshMessage = "Refresh failed: ${e.message ?: "unknown error"}",
                    )
                }
            }
        }
    }

    fun setLanguageFilter(language: String) {
        viewModelScope.launch {
            settingsRepository.saveLanguageFilter(language)
            if (!_uiState.value.isDemoMode && !_uiState.value.isPlaceholderBackend) {
                refreshEvents()
            }
        }
    }

    fun setSearchQuery(query: String) {
        _uiState.update { it.copy(searchQuery = query) }
    }

    fun selectSourceFilter(source: NewsSource?) {
        _uiState.update {
            it.copy(
                selectedSourceId = source?.id,
                selectedSourceName = source?.name,
                showBookmarksOnly = false,
            )
        }
        if (!_uiState.value.isDemoMode && !_uiState.value.isPlaceholderBackend) {
            refreshEvents()
        }
    }

    fun toggleBookmarksOnly() {
        _uiState.update { it.copy(showBookmarksOnly = !it.showBookmarksOnly) }
    }

    fun toggleBookmark(event: NewsEvent) {
        viewModelScope.launch {
            settingsRepository.toggleBookmark(event)
        }
    }

    fun saveBackendConfig(url: String, token: String) {
        viewModelScope.launch {
            settingsRepository.saveCustomBaseUrl(url)
            settingsRepository.saveRefreshToken(token)
            val cleaned = url.trim().trimEnd('/')
            val isNowPlaceholder = apiClient.isPlaceholderBaseUrl(
                cleaned.ifBlank { bd.newslens.app.BuildConfig.API_BASE_URL }
            )
            _uiState.update {
                it.copy(
                    isDemoMode = false,
                    isPlaceholderBackend = isNowPlaceholder,
                    health = null,
                    healthError = null,
                    refreshMessage = if (isNowPlaceholder) "Reset to default BuildConfig URL" else "Saved backend settings",
                )
            }
            if (!isNowPlaceholder) {
                checkBackendHealth()
                refreshEdition()
                refreshEvents()
                loadSources()
            }
        }
    }

    fun setThemeMode(mode: ThemeMode) {
        viewModelScope.launch {
            settingsRepository.saveThemeMode(mode)
        }
    }

    fun findEventById(eventId: String): NewsEvent? {
        return _uiState.value.events.firstOrNull { it.id == eventId }
            ?: _uiState.value.preferences.bookmarkedEvents[eventId]
            ?: SamplePreviewData.events.firstOrNull { it.id == eventId }
    }
}
