package bd.newslens.app.data.network

import bd.newslens.app.data.model.EventsResponse
import bd.newslens.app.data.model.HealthResponse
import bd.newslens.app.data.model.RefreshResponse
import bd.newslens.app.data.model.SourcesResponse
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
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
    }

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

    suspend fun fetchSources(baseUrl: String): SourcesResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val request = Request.Builder()
            .url("$cleanBase/api/sources")
            .header("Accept", "application/json")
            .get()
            .build()

        executeAndDecode(request, SourcesResponse.serializer())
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
    ): RefreshResponse = withContext(Dispatchers.IO) {
        val cleanBase = normalizeAndValidateBaseUrl(baseUrl)
        val builder = Request.Builder()
            .url("$cleanBase/api/refresh")
            .header("Accept", "application/json")
            .post("{}".toRequestBody("application/json; charset=utf-8".toMediaType()))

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
                val hint = when (res.code) {
                    401 -> "Unauthorized (check x-refresh-token in Backend Settings)"
                    404 -> "Endpoint not found on Worker (${request.url.encodedPath})"
                    503 -> "Backend database unavailable (check D1 migration & binding)"
                    else -> "HTTP ${res.code}"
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

    companion object {
        fun defaultOkHttpClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(12, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(12, TimeUnit.SECONDS)
            .build()
    }
}
