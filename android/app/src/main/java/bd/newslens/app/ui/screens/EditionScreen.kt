package bd.newslens.app.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudOff
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import bd.newslens.app.data.model.PublishedStory
import bd.newslens.app.ui.viewmodel.NewsLensUiState
import bd.newslens.app.util.TimeFormatter
import coil.compose.AsyncImage

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun EditionScreen(
    uiState: NewsLensUiState,
    onStoryClick: (PublishedStory) -> Unit,
    onRefreshEdition: () -> Unit,
    onRunNewsroomNow: () -> Unit,
    onScopeSelected: (String) -> Unit,
    onCategorySelected: (String) -> Unit,
    onSearchQueryChanged: (String) -> Unit,
    onToggleSavedOnly: () -> Unit,
    onToggleBookmark: (PublishedStory) -> Unit,
    onOpenSettings: () -> Unit,
) {
    var searchExpanded by rememberSaveable { mutableStateOf(false) }

    Column(modifier = Modifier.fillMaxSize()) {
        TopAppBar(
            title = {
                Column {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = "NewsLens BD",
                            style = MaterialTheme.typography.headlineMedium,
                            color = MaterialTheme.colorScheme.onBackground,
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Surface(
                            shape = RoundedCornerShape(999.dp),
                            color = MaterialTheme.colorScheme.primaryContainer,
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                            ) {
                                Icon(
                                    imageVector = Icons.Default.AutoAwesome,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.onPrimaryContainer,
                                    modifier = Modifier.size(12.dp),
                                )
                                Spacer(modifier = Modifier.width(4.dp))
                                Text(
                                    text = "AI নিউজরুম",
                                    style = MaterialTheme.typography.labelSmall,
                                    fontWeight = FontWeight.Bold,
                                    color = MaterialTheme.colorScheme.onPrimaryContainer,
                                )
                            }
                        }
                    }
                    Text(
                        text = "জাতীয় ও বৈশ্বিক শীর্ষ সংবাদ · AI Journalist ও Editor যাচাইকৃত",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            },
            actions = {
                IconButton(onClick = {
                    searchExpanded = !searchExpanded
                    if (!searchExpanded) onSearchQueryChanged("")
                }) {
                    Icon(
                        imageVector = if (searchExpanded) Icons.Default.Close else Icons.Default.Search,
                        contentDescription = "খুঁজুন",
                    )
                }
                IconButton(onClick = onRefreshEdition) {
                    Icon(Icons.Default.Refresh, contentDescription = "রিফ্রেশ")
                }
            },
            colors = TopAppBarDefaults.topAppBarColors(
                containerColor = MaterialTheme.colorScheme.background,
            ),
        )

        if (uiState.isRunningNewsroom) {
            LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
        }

        if (searchExpanded) {
            OutlinedTextField(
                value = uiState.editionSearchQuery,
                onValueChange = onSearchQueryChanged,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 4.dp),
                placeholder = { Text("জাতীয় বা বৈশ্বিক সংবাদ খুঁজুন…") },
                singleLine = true,
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                trailingIcon = {
                    if (uiState.editionSearchQuery.isNotEmpty()) {
                        IconButton(onClick = { onSearchQueryChanged("") }) {
                            Icon(Icons.Default.Close, contentDescription = "মুছুন")
                        }
                    }
                },
                shape = RoundedCornerShape(14.dp),
            )
        }

        // Scope & Category filter strip
        LazyRow(
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val scopes = listOf(
                "all" to "সব শীর্ষ",
                "national" to "জাতীয়",
                "global" to "বৈশ্বিক",
            )
            items(scopes) { (key, label) ->
                FilterChip(
                    selected = uiState.selectedScope == key && uiState.selectedCategory == "সব" && !uiState.showSavedStoriesOnly,
                    onClick = {
                        onCategorySelected("সব")
                        onScopeSelected(key)
                    },
                    label = { Text(label) },
                )
            }

            val categories = listOf("অর্থনীতি", "রাজনীতি ও নীতি", "প্রযুক্তি ও বিজ্ঞান", "জলবায়ু ও স্বাস্থ্য")
            items(categories) { cat ->
                FilterChip(
                    selected = uiState.selectedCategory == cat && !uiState.showSavedStoriesOnly,
                    onClick = {
                        onScopeSelected("all")
                        onCategorySelected(if (uiState.selectedCategory == cat) "সব" else cat)
                    },
                    label = { Text(cat) },
                )
            }

            item {
                val savedCount = uiState.preferences.bookmarkedStories.size
                FilterChip(
                    selected = uiState.showSavedStoriesOnly,
                    onClick = onToggleSavedOnly,
                    label = { Text(if (savedCount > 0) "সংরক্ষিত ($savedCount)" else "সংরক্ষিত") },
                    leadingIcon = {
                        Icon(
                            imageVector = if (uiState.showSavedStoriesOnly) Icons.Default.Bookmark else Icons.Outlined.BookmarkBorder,
                            contentDescription = null,
                            modifier = Modifier.size(16.dp),
                        )
                    },
                )
            }
        }

        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f))

        PullToRefreshBox(
            isRefreshing = uiState.isLoadingEdition,
            onRefresh = onRefreshEdition,
            modifier = Modifier.fillMaxSize(),
        ) {
            val stories = uiState.displayedStories
            LazyColumn(
                contentPadding = PaddingValues(16.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                if (!uiState.newsroomMessage.isNullOrBlank()) {
                    item {
                        Surface(
                            color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.55f),
                            shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(
                                text = uiState.newsroomMessage,
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onPrimaryContainer,
                                modifier = Modifier.padding(12.dp),
                            )
                        }
                    }
                }

                if (uiState.editionError != null && !uiState.showSavedStoriesOnly) {
                    item {
                        OutlinedCard(
                            shape = RoundedCornerShape(16.dp),
                            colors = CardDefaults.outlinedCardColors(
                                containerColor = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.35f),
                            ),
                        ) {
                            Column(modifier = Modifier.padding(16.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Icon(
                                        Icons.Default.CloudOff,
                                        contentDescription = null,
                                        tint = MaterialTheme.colorScheme.secondary,
                                    )
                                    Spacer(modifier = Modifier.width(8.dp))
                                    Text("সংবাদ লোড করা যায়নি", style = MaterialTheme.typography.titleMedium)
                                }
                                Spacer(modifier = Modifier.height(6.dp))
                                Text(
                                    text = uiState.editionError,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                                Spacer(modifier = Modifier.height(10.dp))
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button(onClick = onRefreshEdition) { Text("আবার চেষ্টা করুন") }
                                    OutlinedButton(onClick = onOpenSettings) { Text("নিউজরুম সেটিংস") }
                                }
                            }
                        }
                    }
                }

                if (uiState.isLoadingEdition && stories.isEmpty()) {
                    item {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 48.dp),
                            contentAlignment = Alignment.Center,
                        ) {
                            CircularProgressIndicator()
                        }
                    }
                } else if (stories.isEmpty() && uiState.editionError == null) {
                    item {
                        OutlinedCard(
                            shape = RoundedCornerShape(16.dp),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(22.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                Icon(
                                    imageVector = Icons.Default.AutoAwesome,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(36.dp),
                                )
                                Spacer(modifier = Modifier.height(10.dp))
                                Text(
                                    text = if (uiState.showSavedStoriesOnly) {
                                        "কোনো সংরক্ষিত সংবাদ নেই"
                                    } else {
                                        "AI নিউজরুম এখনো সংস্করণ প্রকাশ করেনি"
                                    },
                                    style = MaterialTheme.typography.titleMedium,
                                )
                                Spacer(modifier = Modifier.height(6.dp))
                                Text(
                                    text = if (uiState.showSavedStoriesOnly) {
                                        "যেকোনো সংবাদের বুকমার্ক আইকনে ট্যাপ করে সংরক্ষণ করুন।"
                                    } else {
                                        "AI Journalist ও AI Editor প্রতি ১৫ মিনিটে শীর্ষ জাতীয় ও বৈশ্বিক সংবাদ বিশ্লেষণ করে প্রকাশ করেন। এখনই প্রথম সংস্করণ তৈরি করতে নিচের বাটনে ট্যাপ করুন।"
                                    },
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                )
                                if (!uiState.showSavedStoriesOnly) {
                                    Spacer(modifier = Modifier.height(14.dp))
                                    Button(
                                        onClick = onRunNewsroomNow,
                                        enabled = !uiState.isRunningNewsroom,
                                    ) {
                                        Text(if (uiState.isRunningNewsroom) "প্রস্তুত হচ্ছে…" else "এখনই AI নিউজরুম চালান")
                                    }
                                }
                            }
                        }
                    }
                } else {
                    items(stories, key = { it.id }) { story ->
                        val isSaved = uiState.preferences.bookmarkedStories.containsKey(story.id)
                        PublishedStoryCard(
                            story = story,
                            isBookmarked = isSaved,
                            onClick = { onStoryClick(story) },
                            onToggleBookmark = { onToggleBookmark(story) },
                        )
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun PublishedStoryCard(
    story: PublishedStory,
    isBookmarked: Boolean,
    onClick: () -> Unit,
    onToggleBookmark: () -> Unit,
) {
    val isBreaking = story.priorityTier == "breaking"
    val isLead = story.priorityTier == "lead"

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        elevation = CardDefaults.cardElevation(defaultElevation = if (isBreaking) 3.dp else 1.dp),
    ) {
        Column {
            if (!story.imageUrl.isNullOrBlank()) {
                AsyncImage(
                    model = story.imageUrl,
                    contentDescription = story.headlineBn,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(180.dp)
                        .clip(RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp)),
                )
            }

            Column(modifier = Modifier.padding(16.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    val (tierLabel, tierBg, tierFg) = when {
                        isBreaking -> Triple(
                            "ব্রেকিং",
                            MaterialTheme.colorScheme.secondary,
                            MaterialTheme.colorScheme.onSecondary,
                        )
                        isLead -> Triple(
                            "শীর্ষ সংবাদ",
                            MaterialTheme.colorScheme.primary,
                            MaterialTheme.colorScheme.onPrimary,
                        )
                        else -> Triple(
                            "গুরুত্বপূর্ণ",
                            MaterialTheme.colorScheme.primaryContainer,
                            MaterialTheme.colorScheme.onPrimaryContainer,
                        )
                    }
                    Surface(color = tierBg, shape = RoundedCornerShape(6.dp)) {
                        Text(
                            text = tierLabel,
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.Bold,
                            color = tierFg,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }

                    Spacer(modifier = Modifier.width(6.dp))

                    val scopeLabel = if (story.scope == "global") "বৈশ্বিক" else "জাতীয়"
                    Surface(
                        color = if (story.scope == "global") {
                            MaterialTheme.colorScheme.tertiaryContainer
                        } else {
                            MaterialTheme.colorScheme.surfaceVariant
                        },
                        shape = RoundedCornerShape(6.dp),
                    ) {
                        Text(
                            text = "$scopeLabel · ${story.category}",
                            style = MaterialTheme.typography.labelSmall,
                            color = if (story.scope == "global") {
                                MaterialTheme.colorScheme.onTertiaryContainer
                            } else {
                                MaterialTheme.colorScheme.onSurfaceVariant
                            },
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }

                    Spacer(modifier = Modifier.weight(1f))

                    IconButton(
                        onClick = onToggleBookmark,
                        modifier = Modifier.size(30.dp),
                    ) {
                        Icon(
                            imageVector = if (isBookmarked) Icons.Default.Bookmark else Icons.Outlined.BookmarkBorder,
                            contentDescription = "সংরক্ষণ",
                            tint = if (isBookmarked) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(20.dp),
                        )
                    }
                }

                Spacer(modifier = Modifier.height(10.dp))

                Text(
                    text = story.headlineBn,
                    style = if (isBreaking || isLead) MaterialTheme.typography.headlineMedium else MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 3,
                    overflow = TextOverflow.Ellipsis,
                )

                if (story.leadBn.isNotBlank()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = story.leadBn,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 4,
                        overflow = TextOverflow.Ellipsis,
                    )
                }

                Spacer(modifier = Modifier.height(12.dp))

                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Surface(
                        color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.6f),
                        shape = RoundedCornerShape(999.dp),
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        ) {
                            Icon(
                                imageVector = Icons.Default.Verified,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(12.dp),
                            )
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(
                                text = "${story.sourceCount}টি সূত্র · AI যাচাইকৃত",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onPrimaryContainer,
                            )
                        }
                    }

                    Surface(
                        color = MaterialTheme.colorScheme.surfaceVariant,
                        shape = RoundedCornerShape(999.dp),
                    ) {
                        Text(
                            text = "গুরুত্ব ${story.importanceScore}/100 · ${TimeFormatter.formatRelative(story.publishedAt)}",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                        )
                    }
                }
            }
        }
    }
}
