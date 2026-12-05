package bd.newslens.app.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class EditionResponse(
    @SerialName("generated_at") val generatedAt: String = "",
    val language: String = "bn",
    val count: Int = 0,
    val stories: List<PublishedStory> = emptyList(),
)

@Serializable
data class PublishedStory(
    val id: String,
    @SerialName("event_key") val eventKey: String = "",
    val scope: String = "national", // "national" | "global"
    val category: String = "জাতীয়",
    @SerialName("priority_tier") val priorityTier: String = "brief", // "breaking" | "lead" | "brief"
    @SerialName("importance_score") val importanceScore: Int = 60,
    @SerialName("headline_bn") val headlineBn: String,
    @SerialName("lead_bn") val leadBn: String = "",
    @SerialName("body_bn") val bodyBn: String = "",
    @SerialName("key_points_bn") val keyPointsBn: List<String> = emptyList(),
    @SerialName("source_analysis_bn") val sourceAnalysisBn: String = "",
    @SerialName("editor_verdict") val editorVerdict: String = "published",
    @SerialName("editor_notes_bn") val editorNotesBn: String = "",
    @SerialName("generation_mode") val generationMode: String = "workers_ai",
    @SerialName("journalist_model") val journalistModel: String = "",
    @SerialName("editor_model") val editorModel: String = "",
    @SerialName("source_count") val sourceCount: Int = 1,
    @SerialName("image_url") val imageUrl: String? = null,
    @SerialName("published_at") val publishedAt: String = "",
    @SerialName("updated_at") val updatedAt: String = "",
    val articles: List<ArticleItem> = emptyList(),
)

@Serializable
data class NewsroomRunResponse(
    val status: String = "ok",
    @SerialName("candidates_evaluated") val candidatesEvaluated: Int = 0,
    @SerialName("eligible_candidates") val eligibleCandidates: Int = 0,
    @SerialName("dropped_low_priority") val droppedLowPriority: Int = 0,
    val published: Int = 0,
    val updated: Int = 0,
    val held: Int = 0,
    val skipped: Int = 0,
    @SerialName("story_ids") val storyIds: List<String> = emptyList(),
)

@Serializable
data class EditorialLogsResponse(
    val count: Int = 0,
    val logs: List<EditorialLogItem> = emptyList(),
)

@Serializable
data class EditorialLogItem(
    val id: Int = 0,
    @SerialName("event_key") val eventKey: String = "",
    @SerialName("candidate_title") val candidateTitle: String = "",
    val scope: String = "",
    @SerialName("importance_score") val importanceScore: Int = 0,
    @SerialName("source_count") val sourceCount: Int = 1,
    val decision: String = "",
    @SerialName("reason_bn") val reasonBn: String = "",
    @SerialName("story_id") val storyId: String? = null,
    @SerialName("created_at") val createdAt: String = "",
)

@Serializable
data class EventsResponse(
    @SerialName("generated_at") val generatedAt: String = "",
    @SerialName("total_articles") val totalArticles: Int = 0,
    val count: Int = 0,
    val events: List<NewsEvent> = emptyList(),
)

@Serializable
data class NewsEvent(
    val id: String,
    val title: String,
    val summary: String = "",
    @SerialName("summary_mode") val summaryMode: String = "extractive",
    val category: String = "National",
    val languages: List<String> = emptyList(),
    @SerialName("source_count") val sourceCount: Int = 1,
    @SerialName("published_at") val publishedAt: String = "",
    @SerialName("updated_at") val updatedAt: String = "",
    @SerialName("image_url") val imageUrl: String? = null,
    val articles: List<ArticleItem> = emptyList(),
)

@Serializable
data class ArticleItem(
    val id: String,
    @SerialName("source_id") val sourceId: String,
    @SerialName("source_name") val sourceName: String,
    val language: String = "en",
    val title: String,
    val url: String,
    val excerpt: String = "",
    @SerialName("published_at") val publishedAt: String = "",
    @SerialName("image_url") val imageUrl: String? = null,
)

@Serializable
data class SourcesResponse(
    val count: Int = 0,
    val sources: List<NewsSource> = emptyList(),
)

@Serializable
data class NewsSource(
    val id: String,
    val name: String,
    @SerialName("native_name") val nativeName: String = "",
    val language: String = "en",
    val category: String = "National",
    @SerialName("homepage_url") val homepageUrl: String = "",
    @SerialName("feed_url") val feedUrl: String = "",
    val enabled: Boolean = true,
    @SerialName("is_custom") val isCustom: Boolean = false,
    @SerialName("last_checked_at") val lastCheckedAt: String? = null,
    @SerialName("last_status") val lastStatus: String? = null,
)

@Serializable
data class CreateSourcePayload(
    val name: String,
    @SerialName("native_name") val nativeName: String = "",
    val language: String = "bn",
    val category: String = "National",
    @SerialName("homepage_url") val homepageUrl: String,
    @SerialName("feed_url") val feedUrl: String? = null,
    val enabled: Boolean = true,
)

@Serializable
data class UpdateSourcePayload(
    val enabled: Boolean? = null,
    val name: String? = null,
    @SerialName("native_name") val nativeName: String? = null,
    val category: String? = null,
    val language: String? = null,
)

@Serializable
data class SourceMutationResponse(
    val status: String = "ok",
    val source: NewsSource,
)

@Serializable
data class DeleteSourceResponse(
    val status: String = "deleted",
    val id: String = "",
)

@Serializable
data class HealthResponse(
    val status: String = "unknown",
    val version: String = "",
    val database: String = "unknown",
    @SerialName("ai_newsroom_enabled") val aiNewsroomEnabled: Boolean = true,
    @SerialName("article_count") val articleCount: Int = 0,
    @SerialName("active_sources") val activeSources: Int = 0,
    @SerialName("configured_sources") val configuredSources: Int = 0,
    @SerialName("published_stories") val publishedStories: Int = 0,
    @SerialName("last_refresh") val lastRefresh: RefreshRunInfo? = null,
)

@Serializable
data class RefreshRunInfo(
    val id: Int = 0,
    @SerialName("trigger_type") val triggerType: String = "",
    @SerialName("started_at") val startedAt: String = "",
    @SerialName("finished_at") val finishedAt: String? = null,
    val status: String = "",
    @SerialName("sources_checked") val sourcesChecked: Int = 0,
    @SerialName("articles_fetched") val articlesFetched: Int = 0,
    @SerialName("articles_upserted") val articlesUpserted: Int = 0,
    @SerialName("error_summary") val errorSummary: String? = null,
)

@Serializable
data class RefreshResponse(
    val status: String = "ok",
    val trigger: String = "manual",
    @SerialName("started_at") val startedAt: String = "",
    @SerialName("finished_at") val finishedAt: String = "",
    @SerialName("sources_checked") val sourcesChecked: Int = 0,
    @SerialName("articles_fetched") val articlesFetched: Int = 0,
    @SerialName("articles_upserted") val articlesUpserted: Int = 0,
    val errors: List<String> = emptyList(),
)
