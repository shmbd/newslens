package bd.newslens.app.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.FilterList
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Sync
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import bd.newslens.app.data.model.NewsSource
import bd.newslens.app.ui.viewmodel.NewsLensUiState
import bd.newslens.app.util.BrowserLauncher

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SourcesScreen(
    uiState: NewsLensUiState,
    onRefreshSources: () -> Unit,
    onFilterBySource: (NewsSource) -> Unit,
    onAddSource: (
        name: String,
        nativeName: String,
        language: String,
        category: String,
        homepageUrl: String,
        feedUrl: String,
        onSuccess: () -> Unit,
    ) -> Unit,
    onToggleSourceEnabled: (NewsSource, Boolean) -> Unit,
    onDeleteSource: (NewsSource) -> Unit,
    onRefreshSingleSource: (NewsSource) -> Unit,
    onDismissStatusMessage: () -> Unit,
) {
    val context = LocalContext.current
    var searchQuery by rememberSaveable { mutableStateOf("") }
    var selectedCategory by rememberSaveable { mutableStateOf("All") }
    var showAddDialog by rememberSaveable { mutableStateOf(false) }

    val categories = rememberCategories(uiState.sources)
    val enabledCount = uiState.sources.count { it.enabled }

    val filteredSources = uiState.sources.filter { src ->
        val matchesCategory = selectedCategory == "All" ||
            src.category.equals(selectedCategory, ignoreCase = true)
        val q = searchQuery.trim()
        val matchesSearch = q.isEmpty() ||
            src.name.contains(q, ignoreCase = true) ||
            src.nativeName.contains(q, ignoreCase = true) ||
            src.homepageUrl.contains(q, ignoreCase = true) ||
            src.category.contains(q, ignoreCase = true)
        matchesCategory && matchesSearch
    }

    Box(modifier = Modifier.fillMaxSize()) {
        Column(modifier = Modifier.fillMaxSize()) {
            TopAppBar(
                title = {
                    Column {
                        Text(
                            text = "Publishers",
                            style = MaterialTheme.typography.headlineMedium,
                        )
                        Text(
                            text = "$enabledCount active · ${uiState.sources.size} Bangladeshi outlets",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                },
                actions = {
                    IconButton(onClick = onRefreshSources) {
                        Icon(Icons.Default.Refresh, contentDescription = "Refresh publishers")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
            )

            if (uiState.isLoadingSources || uiState.isMutatingSource) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            }

            OutlinedTextField(
                value = searchQuery,
                onValueChange = { searchQuery = it },
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 6.dp),
                placeholder = { Text("Search newspapers (Bangla or English)…") },
                singleLine = true,
                leadingIcon = { Icon(Icons.Default.Search, contentDescription = null) },
                trailingIcon = {
                    if (searchQuery.isNotEmpty()) {
                        IconButton(onClick = { searchQuery = "" }) {
                            Icon(Icons.Default.Close, contentDescription = "Clear search")
                        }
                    }
                },
                shape = RoundedCornerShape(14.dp),
            )

            LazyRow(
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(categories) { category ->
                    FilterChip(
                        selected = selectedCategory == category,
                        onClick = { selectedCategory = category },
                        label = { Text(category) },
                    )
                }
            }

            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f))

            LazyColumn(
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 12.dp, bottom = 88.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                if (!uiState.sourceStatusMessage.isNullOrBlank()) {
                    item {
                        Surface(
                            color = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.5f),
                            shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Text(
                                    text = uiState.sourceStatusMessage,
                                    style = MaterialTheme.typography.bodySmall,
                                    modifier = Modifier.weight(1f),
                                )
                                IconButton(
                                    onClick = onDismissStatusMessage,
                                    modifier = Modifier.size(24.dp),
                                ) {
                                    Icon(
                                        Icons.Default.Close,
                                        contentDescription = "Dismiss",
                                        modifier = Modifier.size(16.dp),
                                    )
                                }
                            }
                        }
                    }
                }

                if (uiState.sourcesError != null) {
                    item {
                        Surface(
                            color = MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.4f),
                            shape = RoundedCornerShape(12.dp),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(
                                text = "Showing fallback publisher directory (${uiState.sourcesError})",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurface,
                                modifier = Modifier.padding(12.dp),
                            )
                        }
                    }
                }

                items(filteredSources, key = { it.id }) { source ->
                    SourceCard(
                        source = source,
                        isSelected = uiState.selectedSourceId == source.id,
                        isBusy = uiState.isMutatingSource,
                        onFilterClick = { onFilterBySource(source) },
                        onOpenHomepage = { BrowserLauncher.openUrl(context, source.homepageUrl) },
                        onToggleEnabled = { enabled -> onToggleSourceEnabled(source, enabled) },
                        onRefreshSingle = { onRefreshSingleSource(source) },
                        onDelete = { onDeleteSource(source) },
                    )
                }
            }
        }

        ExtendedFloatingActionButton(
            onClick = { showAddDialog = true },
            icon = { Icon(Icons.Default.Add, contentDescription = null) },
            text = { Text("Add Source") },
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(16.dp),
        )
    }

    if (showAddDialog) {
        AddSourceDialog(
            isSubmitting = uiState.isMutatingSource,
            onDismiss = { if (!uiState.isMutatingSource) showAddDialog = false },
            onSubmit = { name, nativeName, language, category, homepageUrl, feedUrl ->
                onAddSource(name, nativeName, language, category, homepageUrl, feedUrl) {
                    showAddDialog = false
                }
            },
        )
    }
}

private fun rememberCategories(sources: List<NewsSource>): List<String> {
    val preferredOrder = listOf("National", "Global", "Online", "Business", "TV News", "Regional", "Sports")
    val present = sources.map { it.category }.filter { it.isNotBlank() }.distinct()
    val ordered = preferredOrder.filter { p -> present.any { it.equals(p, ignoreCase = true) } }
    val extras = present.filter { c -> preferredOrder.none { it.equals(c, ignoreCase = true) } }.sorted()
    return listOf("All") + ordered + extras
}

@Composable
private fun SourceCard(
    source: NewsSource,
    isSelected: Boolean,
    isBusy: Boolean,
    onFilterClick: () -> Unit,
    onOpenHomepage: () -> Unit,
    onToggleEnabled: (Boolean) -> Unit,
    onRefreshSingle: () -> Unit,
    onDelete: () -> Unit,
) {
    OutlinedCard(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onFilterClick),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.outlinedCardColors(
            containerColor = if (isSelected) {
                MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.35f)
            } else if (!source.enabled) {
                MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.45f)
            } else {
                MaterialTheme.colorScheme.surface
            },
        ),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                    ) {
                        Text(
                            text = source.name,
                            style = MaterialTheme.typography.titleMedium,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f, fill = false),
                        )
                        Surface(
                            color = if (source.language == "bn") {
                                MaterialTheme.colorScheme.secondaryContainer
                            } else {
                                MaterialTheme.colorScheme.primaryContainer
                            },
                            shape = RoundedCornerShape(6.dp),
                        ) {
                            Text(
                                text = if (source.language == "bn") "বাংলা" else "EN",
                                style = MaterialTheme.typography.labelSmall,
                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                            )
                        }
                        if (source.isCustom) {
                            Surface(
                                color = MaterialTheme.colorScheme.tertiaryContainer,
                                shape = RoundedCornerShape(6.dp),
                            ) {
                                Text(
                                    text = "Custom",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = MaterialTheme.colorScheme.onTertiaryContainer,
                                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp),
                                )
                            }
                        }
                    }

                    if (source.nativeName.isNotBlank() && source.nativeName != source.name) {
                        Spacer(modifier = Modifier.height(2.dp))
                        Text(
                            text = source.nativeName,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }

                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = buildString {
                            append(source.category)
                            append(" · ")
                            append(source.homepageUrl.removePrefix("https://").removePrefix("http://"))
                            if (!source.lastStatus.isNullOrBlank()) {
                                append(" · ")
                                append(source.lastStatus)
                            }
                        },
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                }

                Spacer(modifier = Modifier.width(8.dp))
                Switch(
                    checked = source.enabled,
                    enabled = !isBusy,
                    onCheckedChange = onToggleEnabled,
                )
            }

            Spacer(modifier = Modifier.height(6.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                TextButton(onClick = onFilterClick) {
                    Icon(Icons.Default.FilterList, contentDescription = null, modifier = Modifier.size(16.dp))
                    Spacer(modifier = Modifier.width(4.dp))
                    Text("Headlines")
                }
                IconButton(onClick = onRefreshSingle, enabled = !isBusy) {
                    Icon(
                        imageVector = Icons.Default.Sync,
                        contentDescription = "Refresh ${source.name}",
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(18.dp),
                    )
                }
                if (source.homepageUrl.isNotBlank()) {
                    IconButton(onClick = onOpenHomepage) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.OpenInNew,
                            contentDescription = "Open ${source.name}",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
                if (source.isCustom) {
                    IconButton(onClick = onDelete, enabled = !isBusy) {
                        Icon(
                            imageVector = Icons.Default.DeleteOutline,
                            contentDescription = "Remove ${source.name}",
                            tint = MaterialTheme.colorScheme.secondary,
                            modifier = Modifier.size(18.dp),
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun AddSourceDialog(
    isSubmitting: Boolean,
    onDismiss: () -> Unit,
    onSubmit: (
        name: String,
        nativeName: String,
        language: String,
        category: String,
        homepageUrl: String,
        feedUrl: String,
    ) -> Unit,
) {
    var name by rememberSaveable { mutableStateOf("") }
    var nativeName by rememberSaveable { mutableStateOf("") }
    var homepageUrl by rememberSaveable { mutableStateOf("https://") }
    var feedUrl by rememberSaveable { mutableStateOf("") }
    var language by rememberSaveable { mutableStateOf("bn") }
    var category by rememberSaveable { mutableStateOf("National") }

    val canSubmit = !isSubmitting &&
        name.trim().length >= 2 &&
        (homepageUrl.trim().startsWith("https://") || homepageUrl.trim().startsWith("http://")) &&
        homepageUrl.trim().length > 10

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Add Newspaper Source") },
        text = {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text(
                    text = "Add any Bangladeshi or international newspaper to your Worker's D1 database. Leave Feed URL blank to auto-discover its RSS/Atom feed.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )

                OutlinedTextField(
                    value = name,
                    onValueChange = { name = it },
                    label = { Text("Publisher Name *") },
                    placeholder = { Text("e.g., Daily Kalbela") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                OutlinedTextField(
                    value = nativeName,
                    onValueChange = { nativeName = it },
                    label = { Text("Bangla Name (optional)") },
                    placeholder = { Text("e.g., দৈনিক কালবেলা") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                OutlinedTextField(
                    value = homepageUrl,
                    onValueChange = { homepageUrl = it },
                    label = { Text("Website URL *") },
                    placeholder = { Text("https://example.com") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                OutlinedTextField(
                    value = feedUrl,
                    onValueChange = { feedUrl = it },
                    label = { Text("RSS / Atom Feed URL (optional)") },
                    placeholder = { Text("Auto-discovered if left blank") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )

                Text(text = "Language", style = MaterialTheme.typography.labelMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    FilterChip(
                        selected = language == "bn",
                        onClick = { language = "bn" },
                        label = { Text("বাংলা") },
                    )
                    FilterChip(
                        selected = language == "en",
                        onClick = { language = "en" },
                        label = { Text("English") },
                    )
                }

                Text(text = "Category", style = MaterialTheme.typography.labelMedium)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    val cats = listOf("National", "Global", "Online", "Business", "TV News", "Regional", "Sports")
                    items(cats) { cat ->
                        FilterChip(
                            selected = category == cat,
                            onClick = { category = cat },
                            label = { Text(cat) },
                        )
                    }
                }
            }
        },
        confirmButton = {
            Button(
                enabled = canSubmit,
                onClick = { onSubmit(name, nativeName, language, category, homepageUrl, feedUrl) },
            ) {
                if (isSubmitting) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary,
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                }
                Text("Add & Sync")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss, enabled = !isSubmitting) {
                Text("Cancel")
            }
        },
    )
}
