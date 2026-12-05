package bd.newslens.app

import bd.newslens.app.data.network.ApiException
import bd.newslens.app.data.network.NewsLensApiClient
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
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
                      "version": "0.2.0",
                      "database": "ok",
                      "article_count": 42,
                      "active_sources": 8,
                      "last_refresh": {
                        "id": 3,
                        "trigger_type": "cron",
                        "started_at": "2026-12-04T22:45:00Z",
                        "finished_at": "2026-12-04T22:45:12Z",
                        "status": "ok",
                        "sources_checked": 10,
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
                      "sources_checked": 10,
                      "articles_fetched": 18,
                      "articles_upserted": 18,
                      "errors": []
                    }
                    """.trimIndent()
                )
        )

        val refresh = client.triggerRefresh(baseUrl, refreshToken = "secret-xyz")
        assertEquals(18, refresh.articlesUpserted)
        val refreshReq = server.takeRequest()
        assertEquals("POST", refreshReq.method)
        assertEquals("secret-xyz", refreshReq.getHeader("x-refresh-token"))
    }
}
