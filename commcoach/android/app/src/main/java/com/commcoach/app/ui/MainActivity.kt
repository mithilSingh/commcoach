package com.commcoach.app.ui

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.Surface
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import com.commcoach.app.upload.UploadScheduler

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            CommCoachTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val model: MainViewModel = viewModel()
                    Box(
                        modifier = Modifier.fillMaxSize().safeDrawingPadding(),
                        contentAlignment = Alignment.TopCenter,
                    ) {
                        Box(modifier = Modifier.widthIn(max = 560.dp).fillMaxSize()) {
                            if (model.showingSetup) SetupScreen(model) else HomeScreen(model)
                        }
                    }
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        // Opening the app is a good moment to retry without waiting out a delay.
        UploadScheduler.uploadNow(this)
    }
}
