package bd.newslens.app.data.network

import bd.newslens.app.data.model.CreateSourcePayload
import bd.newslens.app.data.model.DeleteSourceResponse
import bd.newslens.app.data.model.EditionResponse
import bd.newslens.app.data.model.EditorialLogsResponse
import bd.newslens.app.data.model.EventsResponse
import bd.newslens.app.data.model.HealthResponse
import bd.newslens.app.data.model.NewsroomRunResponse
import bd.newslens.app.data.model.RefreshResponse
import bd.newslens.app.data.model.SourceMutationResponse
import bd.newslens.app.data.model.SourcesResponse
import bd.newslens.app.data.model.UpdateSourcePayload
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit

class ApiException(
    message: String,
    val statusCode: Int? = null,
    val isPlaceholderUrl: Boolean = false,
) : IOException(message)

class NewsLensApiClient(
    private val httpClient: OkHttpClient = defaultOkHttpClient(),
    private val allowHttpForTests: Boolean = false,
) {
    private val json = Json {
        ignoreUnknownKeys = true
        coerceInputValues = true
        isLenient = true
        encodeDefaults = true
    }

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    fun isPlaceholderBaseUrl(rawBaseUrl: String): Boolean {
        val trimmed = rawBaseUrl.trim()
        return trimmed.isEmpty() ||
            trimmed.contains("YOUR-SUBDOMAIN", ignoreCase = true) ||
            trimmed.contains("REPLACE_WITH", ignoreCase = true)
    }

    fun normalizeAndValidateBaseUrl(rawBaseUrl: String): String {
        val trimmed = rawBaseUrl.trim().trimEnd('/')
        if (isPlaceholderBaseUrl(trimmed)) {
            throw ApiException(
                message = "Backend URL is still set to the placeholder. Open Backend Settings to enter your deployed Cloudflare Worker URL.",
                isPlaceholderUrl = true,
            )
        }
        val parsed = trimmed.toHttpUrlOrNull()
            ?: throw ApiException("Invalid Backend URL: \"$trimmed\"")
        if (!allowHttpForTests && !parsed.isHttps) {
            throw ApiException("Production builds require an HTTPS Worker URL (usesCleartextTraffic=false).")
        }
        return trimmed
    }

    suspend fun fetchEdition(
        baseUrl: String,
        limit: Int = 30,
        scope: String? = null,
        category: String? = null,
        query: String? = null,
    ): EditionResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val urlBuilder = "$cleanBase/api/edition".toHttpUrlOrNull()?.newBuilder()
            ?: throw ApiException("Unable to construct /api/edition URL")
        urlBuilder.addQueryParameter("limit", limit.coerceIn(1, 100).toString())
        if (!scope.isNullOrBlank() && scope != "all") {
            urlBuilder.addQueryParameter("scope", scope)
        }
        if (!category.isNullOrBlank() && category != "সব") {
            urlBuilder.addQueryParameter("category", category)
        }
        if (!query.isNullOrBlank()) {
            urlBuilder.addQueryParameter("q", query.trim())
        }

        val request = Request.Builder()
            .url(urlBuilder.build())
            .header("Accept", "application/json")
            .get()
            .build()

        executeAndDecode(request, EditionResponse.serializer())
    }

    suspend fun runNewsroom(
        baseUrl: String,
        refreshToken: String?,
        maxStories: Int = 4,
    ): NewsroomRunResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val urlBuilder = "$cleanBase/api/newsroom/run".toHttpUrlOrNull()?.newBuilder()
            ?: throw ApiException("Unable to construct /api/newsroom/run URL")
        urlBuilder.addQueryParameter("max_stories", maxStories.coerceIn(1, 8).toString())

        val builder = Request.Builder()
            .url(urlBuilder.build())
            .header("Accept", "application/json")
            .post("{}".toRequestBody(jsonMediaType))
        if (!refreshToken.isNullOrBlank()) {
            builder.header("x-refresh-token", refreshToken.trim())
        }
        executeAndDecode(builder.build(), NewsroomRunResponse.serializer())
    }

    suspend fun fetchEditorialLogs(
        baseUrl: String,
        limit: Int = 25,
    ): EditorialLogsResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val urlBuilder = "$cleanBase/api/newsroom/logs".toHttpUrlOrNull()?.newBuilder()
            ?: throw ApiException("Unable to construct /api/newsroom/logs URL")
        urlBuilder.addQueryParameter("limit", limit.coerceIn(1, 100).toString())
        val request = Request.Builder()
            .url(urlBuilder.build())
            .header("Accept", "application/json")
            .get()
            .build()
        executeAndDecode(request, EditorialLogsResponse.serializer())
    }

    suspend fun fetchEvents(
        baseUrl: String,
        limit: Int = 30,
        language: String? = null,
        sourceId: String? = null,
        query: String? = null,
    ): EventsResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val urlBuilder = "$cleanBase/api/events".toHttpUrlOrNull()?.newBuilder()
            ?: throw ApiException("Unable to construct /api/events URL")
        urlBuilder.addQueryParameter("limit", limit.coerceIn(1, 100).toString())
        if (!language.isNullOrBlank() && language != "all") {
            urlBuilder.addQueryParameter("language", language)
        }
        if (!sourceId.isNullOrBlank()) {
            urlBuilder.addQueryParameter("source", sourceId)
        }
        if (!query.isNullOrBlank()) {
            urlBuilder.addQueryParameter("q", query.trim())
        }

        val request = Request.Builder()
            .url(urlBuilder.build())
            .header("Accept", "application/json")
            .get()
            .build()

        executeAndDecode(request, EventsResponse.serializer())
    }

    suspend fun fetchSources(
        baseUrl: String,
        includeDisabled: Boolean = true,
    ): SourcesResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val urlBuilder = "$cleanBase/api/sources".toHttpUrlOrNull()?.newBuilder()
            ?: throw ApiException("Unable to construct /api/sources URL")
        if (includeDisabled) {
            urlBuilder.addQueryParameter("include_disabled", "true")
        }

        val request = Request.Builder()
            .url(urlBuilder.build())
            .header("Accept", "application/json")
            .get()
            .build()

        executeAndDecode(request, SourcesResponse.serializer())
    }

    suspend fun createSource(
        baseUrl: String,
        refreshToken: String?,
        payload: CreateSourcePayload,
    ): SourceMutationResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val body = json.encodeToString(payload).toRequestBody(jsonMediaType)
        val builder = Request.Builder()
            .url("$cleanBase/api/sources")
            .header("Accept", "application/json")
            .post(body)
        if (!refreshToken.isNullOrBlank()) {
            builder.header("x-refresh-token", refreshToken.trim())
        }
        executeAndDecode(builder.build(), SourceMutationResponse.serializer())
    }

    suspend fun updateSource(
        baseUrl: String,
        refreshToken: String?,
        sourceId: String,
        payload: UpdateSourcePayload,
    ): SourceMutationResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val body = json.encodeToString(payload).toRequestBody(jsonMediaType)
        val builder = Request.Builder()
            .url("$cleanBase/api/sources/$sourceId")
            .header("Accept", "application/json")
            .patch(body)
        if (!refreshToken.isNullOrBlank()) {
            builder.header("x-refresh-token", refreshToken.trim())
        }
        executeAndDecode(builder.build(), SourceMutationResponse.serializer())
    }

    suspend fun deleteSource(
        baseUrl: String,
        refreshToken: String?,
        sourceId: String,
    ): DeleteSourceResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val builder = Request.Builder()
            .url("$cleanBase/api/sources/$sourceId")
            .header("Accept", "application/json")
            .delete()
        if (!refreshToken.isNullOrBlank()) {
            builder.header("x-refresh-token", refreshToken.trim())
        }
        executeAndDecode(builder.build(), DeleteSourceResponse.serializer())
    }

    suspend fun fetchHealth(baseUrl: String): HealthResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val request = Request.Builder()
            .url("$cleanBase/api/health")
            .header("Accept", "application/json")
            .get()
            .build()

        executeAndDecode(request, HealthResponse.serializer())
    }

    suspend fun triggerRefresh(
        baseUrl: String,
        refreshToken: String?,
        sourceId: String? = null,
        runNewsroom: Boolean = false,
    ): RefreshResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val urlBuilder = "$cleanBase/api/refresh".toHttpUrlOrNull()?.newBuilder()
            ?: throw ApiException("Unable to construct /api/refresh URL")
        if (!sourceId.isNullOrBlank()) {
            urlBuilder.addQueryParameter("source_id", sourceId)
        }
        if (runNewsroom) {
            urlBuilder.addQueryParameter("run_newsroom", "true")
        }
        val builder = Request.Builder()
            .url(urlBuilder.build())
            .header("Accept", "application/json")
            .post("{}".toRequestBody(jsonMediaType))

        if (!refreshToken.isNullOrBlank()) {
            builder.header("x-refresh-token", refreshToken.trim())
        }

        executeAndDecode(builder.build(), RefreshResponse.serializer())
    }

    private fun <T> executeAndDecode(
        request: Request,
        serializer: kotlinx.serialization.KSerializer<T>,
    ): T {
        val response = try {
            httpClient.newCall(request).execute()
        } catch (e: IOException) {
            throw ApiException("Network error contacting backend: ${e.message ?: "connection failed"}")
        }

        response.use { res ->
            val bodyStr = res.body?.string().orEmpty()
            if (!res.isSuccessful) {
                val detail = extractErrorDetail(bodyStr)
                val hint = when (res.code) {
                    401 -> "Unauthorized — enter your x-refresh-token in Backend Settings"
                    404 -> detail ?: "Not found on Worker (${request.url.encodedPath})"
                    409 -> detail ?: "Source already exists"
                    422 -> detail ?: "Could not discover RSS feed — enter Feed URL explicitly"
                    503 -> "Backend database unavailable (check D1 binding)"
                    else -> detail ?: "HTTP ${res.code}"
                }
                throw ApiException(hint, statusCode = res.code)
            }
            return try {
                json.decodeFromString(serializer, bodyStr)
            } catch (e: Exception) {
                throw ApiException("Unexpected JSON response from backend: ${e.message}")
            }
        }
    }

    private fun extractErrorDetail(body: String): String? {
        if (body.isBlank()) return null
        val match = Regex("\"detail\"\\s*:\\s*\"([^\"]+)\"").find(body)
        return match?.groupValues?.getOrNull(1)
    }

    companion object {
        fun defaultOkHttpClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .writeTimeout(15, TimeUnit.SECONDS)
            .build()
    }
}
