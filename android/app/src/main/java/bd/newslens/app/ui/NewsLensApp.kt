package bd.newslens.app.ui

import android.net.Uri
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Newspaper
import androidx.compose.material.icons.filled.Public
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import bd.newslens.app.ui.screens.EditionScreen
import bd.newslens.app.ui.screens.EventDetailScreen
import bd.newslens.app.ui.screens.EventsScreen
import bd.newslens.app.ui.screens.SettingsScreen
import bd.newslens.app.ui.screens.SourcesScreen
import bd.newslens.app.ui.screens.StoryDetailScreen
import bd.newslens.app.ui.theme.NewsLensTheme
import bd.newslens.app.ui.viewmodel.NewsLensViewModel

private enum class TopLevelTab(
    val route: String,
    val label: String,
    val icon: ImageVector,
) {
    EDITION("edition", "সংবাদ", Icons.Default.AutoAwesome),
    WIRE("events", "সব সূত্র", Icons.Default.Newspaper),
    SOURCES("sources", "পত্রিকা", Icons.Default.Public),
    SETTINGS("settings", "নিউজরুম", Icons.Default.Tune),
}

private const val STORY_DETAIL_ROUTE = "story/{storyId}"
private const val EVENT_DETAIL_ROUTE = "event/{eventId}"

@Composable
fun NewsLensApp(
    viewModel: NewsLensViewModel = viewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val navController = rememberNavController()
    val navBackStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = navBackStackEntry?.destination?.route

    val showBottomBar = TopLevelTab.entries.any { it.route == currentRoute }

    NewsLensTheme(themeMode = uiState.preferences.themeMode) {
        Scaffold(
            containerColor = MaterialTheme.colorScheme.background,
            bottomBar = {
                if (showBottomBar) {
                    NavigationBar(
                        containerColor = MaterialTheme.colorScheme.surface,
                    ) {
                        TopLevelTab.entries.forEach { tab ->
                            val selected = currentRoute == tab.route
                            NavigationBarItem(
                                selected = selected,
                                onClick = {
                                    navController.navigate(tab.route) {
                                        popUpTo(navController.graph.findStartDestination().id) {
                                            saveState = true
                                        }
                                        launchSingleTop = true
                                        restoreState = true
                                    }
                                },
                                icon = { Icon(tab.icon, contentDescription = tab.label) },
                                label = { Text(tab.label) },
                            )
                        }
                    }
                }
            },
        ) { innerPadding ->
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding),
            ) {
                NavHost(
                    navController = navController,
                    startDestination = TopLevelTab.EDITION.route,
                ) {
                    composable(TopLevelTab.EDITION.route) {
                        EditionScreen(
                            uiState = uiState,
                            onStoryClick = { story ->
                                navController.navigate("story/${Uri.encode(story.id)}")
                            },
                            onRefreshEdition = { viewModel.refreshEdition() },
                            onRunNewsroomNow = { viewModel.triggerNewsroomRun(maxStories = 4) },
                            onScopeSelected = { viewModel.setEditionScope(it) },
                            onCategorySelected = { viewModel.setEditionCategory(it) },
                            onSearchQueryChanged = { viewModel.setEditionSearchQuery(it) },
                            onToggleSavedOnly = { viewModel.toggleSavedStoriesOnly() },
                            onToggleBookmark = { viewModel.toggleStoryBookmark(it) },
                            onOpenSettings = {
                                navController.navigate(TopLevelTab.SETTINGS.route) {
                                    popUpTo(navController.graph.findStartDestination().id) {
                                        saveState = true
                                    }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                        )
                    }

                    composable(TopLevelTab.WIRE.route) {
                        EventsScreen(
                            uiState = uiState,
                            onEventClick = { event ->
                                navController.navigate("event/${Uri.encode(event.id)}")
                            },
                            onRefresh = { viewModel.refreshEvents() },
                            onLanguageSelected = { viewModel.setLanguageFilter(it) },
                            onSearchQueryChanged = { viewModel.setSearchQuery(it) },
                            onClearSourceFilter = { viewModel.selectSourceFilter(null) },
                            onToggleBookmarksOnly = { viewModel.toggleBookmarksOnly() },
                            onToggleBookmark = { viewModel.toggleBookmark(it) },
                            onOpenSettings = {
                                navController.navigate(TopLevelTab.SETTINGS.route) {
                                    popUpTo(navController.graph.findStartDestination().id) {
                                        saveState = true
                                    }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                            onEnableDemoPreview = { viewModel.enableDemoPreview() },
                            onExitDemoPreview = { viewModel.disableDemoAndLoadLive() },
                        )
                    }

                    composable(TopLevelTab.SOURCES.route) {
                        SourcesScreen(
                            uiState = uiState,
                            onRefreshSources = { viewModel.loadSources() },
                            onFilterBySource = { source ->
                                viewModel.selectSourceFilter(source)
                                navController.navigate(TopLevelTab.WIRE.route) {
                                    popUpTo(navController.graph.findStartDestination().id) {
                                        saveState = true
                                    }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                            onAddSource = { name, nativeName, language, category, homepageUrl, feedUrl, onSuccess ->
                                viewModel.addSource(
                                    name = name,
                                    nativeName = nativeName,
                                    language = language,
                                    category = category,
                                    homepageUrl = homepageUrl,
                                    feedUrl = feedUrl,
                                    onSuccess = onSuccess,
                                )
                            },
                            onToggleSourceEnabled = { source, enabled ->
                                viewModel.toggleSourceEnabled(source, enabled)
                            },
                            onDeleteSource = { source ->
                                viewModel.deleteSource(source)
                            },
                            onRefreshSingleSource = { source ->
                                viewModel.refreshSingleSource(source)
                            },
                            onDismissStatusMessage = {
                                viewModel.clearSourceStatusMessage()
                            },
                        )
                    }

                    composable(TopLevelTab.SETTINGS.route) {
                        SettingsScreen(
                            uiState = uiState,
                            onSaveBackendConfig = { url, token ->
                                viewModel.saveBackendConfig(url, token)
                            },
                            onCheckHealth = { viewModel.checkBackendHealth() },
                            onTriggerRefresh = { viewModel.triggerManualRefresh() },
                            onRunNewsroomNow = { viewModel.triggerNewsroomRun(maxStories = 4) },
                            onLoadEditorialLogs = { viewModel.loadEditorialLogs() },
                            onThemeSelected = { viewModel.setThemeMode(it) },
                            onToggleDemoPreview = { enable ->
                                if (enable) {
                                    viewModel.enableDemoPreview()
                                } else {
                                    viewModel.disableDemoAndLoadLive()
                                }
                            },
                        )
                    }

                    composable(
                        route = STORY_DETAIL_ROUTE,
                        arguments = listOf(navArgument("storyId") { type = NavType.StringType }),
                    ) { backStackEntry ->
                        val storyId = Uri.decode(backStackEntry.arguments?.getString("storyId").orEmpty())
                        val story = viewModel.findStoryById(storyId)
                        StoryDetailScreen(
                            story = story,
                            isBookmarked = story != null && uiState.preferences.bookmarkedStories.containsKey(story.id),
                            onBack = { navController.popBackStack() },
                            onToggleBookmark = { viewModel.toggleStoryBookmark(it) },
                        )
                    }

                    composable(
                        route = EVENT_DETAIL_ROUTE,
                        arguments = listOf(navArgument("eventId") { type = NavType.StringType }),
                    ) { backStackEntry ->
                        val eventId = Uri.decode(backStackEntry.arguments?.getString("eventId").orEmpty())
                        val event = viewModel.findEventById(eventId)
                        EventDetailScreen(
                            event = event,
                            isBookmarked = event != null && uiState.preferences.bookmarkedEvents.containsKey(event.id),
                            onBack = { navController.popBackStack() },
                            onToggleBookmark = { viewModel.toggleBookmark(it) },
                        )
                    }
                }
            }
        }
    }
}
