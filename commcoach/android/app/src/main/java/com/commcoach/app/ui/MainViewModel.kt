package com.commcoach.app.ui

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.commcoach.app.CommCoachApp
import com.commcoach.app.core.CoachProfile
import com.commcoach.app.core.SessionInfo
import com.commcoach.app.core.normalizeServerUrl
import com.commcoach.app.data.Catalog
import com.commcoach.app.net.HttpUploadApi
import com.commcoach.app.upload.UploadScheduler
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

data class SetupForm(
    val selected: Set<String>,
    val custom: String,
    val consent: Boolean,
    val serverUrl: String,
    val serverMessage: String? = null,
)

data class HomeData(
    val recent: List<SessionInfo> = emptyList(),
    val waitingParts: Int = 0,
    val uploadProblem: String? = null,
)

class MainViewModel(application: Application) : AndroidViewModel(application) {
    private val app = application as CommCoachApp
    private val settings = app.settings
    private var serverCheck: Job? = null

    var catalog by mutableStateOf(cachedCatalog())
        private set
    var hasProfile by mutableStateOf(settings.profile != null)
        private set
    var showingSetup by mutableStateOf(settings.profile == null)
        private set
    var form by mutableStateOf(savedForm())
        private set
    var home by mutableStateOf(HomeData())
        private set

    init {
        if (showingSetup) checkServer(quiet = true)
    }

    val canSave: Boolean
        get() = form.consent &&
            (selectedKeys().isNotEmpty() || form.custom.isNotBlank()) &&
            normalizeServerUrl(form.serverUrl) != null

    fun openSetup() {
        form = savedForm()
        showingSetup = true
        checkServer(quiet = true)
    }

    fun closeSetup() {
        showingSetup = false
    }

    fun setGoal(key: String, checked: Boolean) {
        form = form.copy(selected = if (checked) form.selected + key else form.selected - key)
    }

    fun setCustom(text: String) {
        form = form.copy(custom = text.take(MAX_CUSTOM_LENGTH))
    }

    fun setConsent(value: Boolean) {
        form = form.copy(consent = value)
    }

    fun setServerUrl(text: String) {
        form = form.copy(serverUrl = text, serverMessage = null)
    }

    /** Fetches the goal list, which also shows whether the server address works. */
    fun checkServer(quiet: Boolean = false) {
        val typed = form.serverUrl
        val url = normalizeServerUrl(typed)
        if (url == null) {
            form = form.copy(serverMessage = "Enter an address that starts with http:// or https://")
            return
        }
        if (!quiet) form = form.copy(serverMessage = "Checking…")
        serverCheck?.cancel()
        serverCheck = viewModelScope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching {
                    val json = HttpUploadApi(url, settings.clientId).fetchCatalog()
                    json to Catalog.parse(json)
                }
            }
            if (form.serverUrl != typed) return@launch
            result
                .onSuccess { (json, fresh) ->
                    settings.catalogJson = json
                    catalog = fresh
                    if (!quiet) form = form.copy(serverMessage = "Connected")
                }
                .onFailure {
                    if (!quiet) form = form.copy(serverMessage = "Can't connect: ${it.message}")
                }
        }
    }

    fun save() {
        if (!canSave) return
        val url = normalizeServerUrl(form.serverUrl) ?: return
        settings.serverUrl = url
        settings.profile = CoachProfile(
            intentions = selectedKeys(),
            customIntention = form.custom.trim().ifEmpty { null },
            consentAtMs = settings.profile?.consentAtMs ?: System.currentTimeMillis(),
        )
        settings.uploadProblem = null
        hasProfile = true
        showingSetup = false
        retryUpload()
    }

    fun retryUpload() {
        UploadScheduler.uploadNow(getApplication<Application>())
    }

    suspend fun refreshHome() {
        val fresh = withContext(Dispatchers.IO) {
            runCatching {
                val all = app.outbox.sessions()
                HomeData(all.take(5), all.sumOf { it.waitingChunks }, settings.uploadProblem)
            }.getOrNull()
        }
        if (fresh != null) home = fresh
    }

    /** Selected goals in catalog order, leaving out any the server no longer offers. */
    private fun selectedKeys(): List<String> =
        catalog.intentions.map { it.key }.filter { it in form.selected }

    private fun cachedCatalog(): Catalog =
        settings.catalogJson?.let { runCatching { Catalog.parse(it) }.getOrNull() } ?: Catalog.BUILT_IN

    private fun savedForm(): SetupForm {
        val profile = settings.profile
        return SetupForm(
            selected = profile?.intentions?.toSet() ?: emptySet(),
            custom = profile?.customIntention.orEmpty(),
            consent = profile != null,
            serverUrl = settings.serverUrl,
        )
    }

    private companion object {
        const val MAX_CUSTOM_LENGTH = 500
    }
}
