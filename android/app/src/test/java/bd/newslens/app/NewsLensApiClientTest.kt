package bd.newslens.app

import bd.newslens.app.data.model.CreateSourcePayload
import bd.newslens.app.data.model.UpdateSourcePayload
import bd.newslens.app.data.network.ApiException
import bd.newslens.app.data.network.NewsLensApiClient
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test

class NewsLensApiClientTest {
    private lateinit var server: MockWebServer
    private lateinit var client: NewsLensApiClient

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        client = NewsLensApiClient(allowHttpForTests = true)
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun detectsPlaceholderBaseUrl() {
        assertTrue(client.isPlaceholderBaseUrl("https://newslens-bd-api.YOUR-SUBDOMAIN.workers.dev"))
        assertTrue(client.isPlaceholderBaseUrl(""))
        assertTrue(!client.isPlaceholderBaseUrl("https://newslens-bd-api.shmbd.workers.dev"))
    }

    @Test
    fun rejectsCleartextHttpInProductionMode() = runTest {
        val prodClient = NewsLensApiClient(allowHttpForTests = false)
        try {
            prodClient.fetchHealth("http://example.com")
            fail("Expected ApiException for cleartext HTTP URL")
        } catch (e: ApiException) {
            assertTrue(e.message.orEmpty().contains("HTTPS"))
        }
    }

    @Test
    fun parsesEventsSourcesHealthAndRefreshPayloads() = runTest {
        val baseUrl = server.url("/").toString().trimEnd('/')

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "generated_at": "2026-12-04T23:00:00Z",
                      "total_articles": 2,
                      "count": 1,
                      "events": [
                        {
                          "id": "evt_abc123",
                          "title": "Dhaka Metro Rail extends evening schedule",
                          "summary": "DMTCL announced additional evening departures.",
                          "summary_mode": "extractive",
                          "category": "Transport",
                          "languages": ["en"],
                          "source_count": 2,
                          "published_at": "2026-12-04T22:15:00Z",
                          "updated_at": "2026-12-04T22:40:00Z",
                          "image_url": "https://example.com/metro.jpg",
                          "articles": [
                            {
                              "id": "a1",
                              "source_id": "daily_star",
                              "source_name": "The Daily Star",
                              "language": "en",
                              "title": "Dhaka Metro Rail extends evening schedule",
                              "url": "https://www.thedailystar.net/news/metro",
                              "excerpt": "DMTCL announced additional evening departures.",
                              "published_at": "2026-12-04T22:15:00Z"
                            }
                          ]
                        }
                      ]
                    }
                    """.trimIndent()
                )
        )

        val eventsResp = client.fetchEvents(baseUrl = baseUrl, limit = 30, language = "en", query = "metro")
        assertEquals(1, eventsResp.count)
        assertEquals("evt_abc123", eventsResp.events.first().id)
        assertEquals(2, eventsResp.events.first().sourceCount)

        val recordedEventsReq = server.takeRequest()
        assertTrue(recordedEventsReq.path.orEmpty().startsWith("/api/events?"))
        assertTrue(recordedEventsReq.path.orEmpty().contains("limit=30"))
        assertTrue(recordedEventsReq.path.orEmpty().contains("language=en"))
        assertTrue(recordedEventsReq.path.orEmpty().contains("q=metro"))

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "status": "ok",
                      "version": "0.3.0",
                      "database": "ok",
                      "article_count": 42,
                      "active_sources": 8,
                      "configured_sources": 55,
                      "last_refresh": {
                        "id": 3,
                        "trigger_type": "cron",
                        "started_at": "2026-12-04T22:45:00Z",
                        "finished_at": "2026-12-04T22:45:12Z",
                        "status": "ok",
                        "sources_checked": 18,
                        "articles_fetched": 42,
                        "articles_upserted": 42
                      }
                    }
                    """.trimIndent()
                )
        )

        val health = client.fetchHealth(baseUrl)
        assertEquals("ok", health.status)
        assertEquals(42, health.articleCount)
        assertEquals(55, health.configuredSources)
        assertEquals("cron", health.lastRefresh?.triggerType)
        server.takeRequest()

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "status": "ok",
                      "trigger": "manual",
                      "sources_checked": 1,
                      "articles_fetched": 6,
                      "articles_upserted": 6,
                      "errors": []
                    }
                    """.trimIndent()
                )
        )

        val refresh = client.triggerRefresh(baseUrl, refreshToken = "secret-xyz", sourceId = "daily_star")
        assertEquals(6, refresh.articlesUpserted)
        val refreshReq = server.takeRequest()
        assertEquals("POST", refreshReq.method)
        assertEquals("/api/refresh?source_id=daily_star", refreshReq.path)
        assertEquals("secret-xyz", refreshReq.getHeader("x-refresh-token"))
    }

    @Test
    fun supportsDynamicSourceCrudEndpoints() = runTest {
        val baseUrl = server.url("/").toString().trimEnd('/')

        server.enqueue(
            MockResponse()
                .setResponseCode(201)
                .setBody(
                    """
                    {
                      "status": "created",
                      "source": {
                        "id": "rajshahi_daily",
                        "name": "Rajshahi Daily",
                        "native_name": "রাজশাহী ডেইলি",
                        "language": "bn",
                        "category": "Regional",
                        "homepage_url": "https://rajshahidaily.example.com",
                        "feed_url": "https://rajshahidaily.example.com/feed",
                        "enabled": true,
                        "is_custom": true
                      }
                    }
                    """.trimIndent()
                )
        )

        val created = client.createSource(
            baseUrl = baseUrl,
            refreshToken = "tok-1",
            payload = CreateSourcePayload(
                name = "Rajshahi Daily",
                nativeName = "রাজশাহী ডেইলি",
                language = "bn",
                category = "Regional",
                homepageUrl = "https://rajshahidaily.example.com",
            ),
        )
        assertEquals("rajshahi_daily", created.source.id)
        assertTrue(created.source.isCustom)
        val postReq = server.takeRequest()
        assertEquals("POST", postReq.method)
        assertEquals("/api/sources", postReq.path)
        assertEquals("tok-1", postReq.getHeader("x-refresh-token"))

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "status": "updated",
                      "source": {
                        "id": "rajshahi_daily",
                        "name": "Rajshahi Daily",
                        "language": "bn",
                        "category": "Regional",
                        "homepage_url": "https://rajshahidaily.example.com",
                        "feed_url": "https://rajshahidaily.example.com/feed",
                        "enabled": false,
                        "is_custom": true
                      }
                    }
                    """.trimIndent()
                )
        )

        val updated = client.updateSource(
            baseUrl = baseUrl,
            refreshToken = "tok-1",
            sourceId = "rajshahi_daily",
            payload = UpdateSourcePayload(enabled = false),
        )
        assertFalse(updated.source.enabled)
        val patchReq = server.takeRequest()
        assertEquals("PATCH", patchReq.method)
        assertEquals("/api/sources/rajshahi_daily", patchReq.path)

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"status":"deleted","id":"rajshahi_daily"}""")
        )

        val deleted = client.deleteSource(baseUrl = baseUrl, refreshToken = "tok-1", sourceId = "rajshahi_daily")
        assertEquals("deleted", deleted.status)
        val deleteReq = server.takeRequest()
        assertEquals("DELETE", deleteReq.method)
        assertEquals("/api/sources/rajshahi_daily", deleteReq.path)
    }

    @Test
    fun parsesAiEditionNewsroomRunAndLogs() = runTest {
        val baseUrl = server.url("/").toString().trimEnd('/')

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "generated_at": "2026-12-05T20:00:00Z",
                      "language": "bn",
                      "count": 1,
                      "stories": [
                        {
                          "id": "story_bb1",
                          "event_key": "evt_bb1",
                          "scope": "national",
                          "category": "অর্থনীতি",
                          "priority_tier": "breaking",
                          "importance_score": 88,
                          "headline_bn": "মূল্যস্ফীতি নিয়ন্ত্রণে বাংলাদেশ ব্যাংকের নতুন নীতিমালা",
                          "lead_bn": "নতুন নীতিমালা ঘোষণা করেছে কেন্দ্রীয় ব্যাংক।",
                          "body_bn": "বিস্তারিত প্রতিবেদন।",
                          "key_points_bn": ["মূল পয়েন্ট ১", "মূল পয়েন্ট ২"],
                          "source_analysis_bn": "২টি সূত্র যাচাইকৃত।",
                          "editor_verdict": "published",
                          "editor_notes_bn": "AI Editor যাচাইকৃত।",
                          "generation_mode": "workers_ai",
                          "source_count": 2,
                          "published_at": "2026-12-05T19:30:00Z",
                          "updated_at": "2026-12-05T19:45:00Z",
                          "articles": []
                        }
                      ]
                    }
                    """.trimIndent()
                )
        )

        val edition = client.fetchEdition(baseUrl = baseUrl, limit = 30, scope = "national")
        assertEquals("bn", edition.language)
        assertEquals(1, edition.count)
        assertEquals("breaking", edition.stories.first().priorityTier)
        assertEquals(88, edition.stories.first().importanceScore)
        val edReq = server.takeRequest()
        assertTrue(edReq.path.orEmpty().contains("/api/edition"))
        assertTrue(edReq.path.orEmpty().contains("scope=national"))

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "status": "ok",
                      "candidates_evaluated": 20,
                      "eligible_candidates": 6,
                      "dropped_low_priority": 14,
                      "published": 3,
                      "updated": 0,
                      "held": 1,
                      "skipped": 2,
                      "story_ids": ["story_bb1"]
                    }
                    """.trimIndent()
                )
        )

        val runRes = client.runNewsroom(baseUrl = baseUrl, refreshToken = "tok-2", maxStories = 4)
        assertEquals(3, runRes.published)
        assertEquals(14, runRes.droppedLowPriority)
        val runReq = server.takeRequest()
        assertEquals("POST", runReq.method)
        assertEquals("/api/newsroom/run?max_stories=4", runReq.path)
        assertEquals("tok-2", runReq.getHeader("x-refresh-token"))

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "count": 1,
                      "logs": [
                        {
                          "id": 1,
                          "event_key": "evt_bb1",
                          "candidate_title": "বাংলাদেশ ব্যাংকের নীতিমালা",
                          "scope": "national",
                          "importance_score": 88,
                          "source_count": 2,
                          "decision": "published",
                          "reason_bn": "২টি সূত্র যাচাইকৃত",
                          "story_id": "story_bb1",
                          "created_at": "2026-12-05T19:45:00Z"
                        }
                      ]
                    }
                    """.trimIndent()
                )
        )

        val logs = client.fetchEditorialLogs(baseUrl = baseUrl, limit = 10)
        assertEquals(1, logs.count)
        assertEquals("published", logs.logs.first().decision)
        server.takeRequest()
    }
}
