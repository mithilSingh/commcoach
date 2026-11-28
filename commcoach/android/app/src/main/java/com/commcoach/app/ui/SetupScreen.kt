package com.commcoach.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.commcoach.app.data.Intention

private const val CONSENT_TEXT =
    "I understand CommCoach records audio while it is listening, including when the screen is off " +
        "or another app is open, and I will only record people who have agreed, where required by law."

@Composable
fun SetupScreen(viewModel: MainViewModel) {
    val form = viewModel.form
    val catalog = viewModel.catalog
    val muted = MaterialTheme.colorScheme.onSurfaceVariant

    BackHandler(enabled = viewModel.hasProfile) { viewModel.closeSetup() }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 24.dp),
    ) {
        Text(
            "What do you want from CommCoach?",
            style = MaterialTheme.typography.headlineSmall,
            fontWeight = FontWeight.SemiBold,
        )
        Spacer(Modifier.height(8.dp))
        Text("Pick the goals that matter most. They guide the feedback you get later.", color = muted)
        Spacer(Modifier.height(12.dp))
        catalog.advice.forEach {
            Text("•  $it", color = muted, style = MaterialTheme.typography.bodyMedium)
        }
        Spacer(Modifier.height(16.dp))

        catalog.intentions.forEach { item ->
            GoalOption(item, checked = item.key in form.selected) { viewModel.setGoal(item.key, it) }
            Spacer(Modifier.height(10.dp))
        }

        OutlinedTextField(
            value = form.custom,
            onValueChange = viewModel::setCustom,
            label = { Text("Anything else you want to work on?") },
            placeholder = { Text("Optional") },
            minLines = 3,
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(16.dp))

        OutlinedTextField(
            value = form.serverUrl,
            onValueChange = viewModel::setServerUrl,
            label = { Text("Server address") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
            supportingText = {
                Text(form.serverMessage ?: "Emulator: http://10.0.2.2:8000. For a real phone, see the README.")
            },
            modifier = Modifier.fillMaxWidth(),
        )
        TextButton(onClick = { viewModel.checkServer() }) { Text("Check connection") }
        Spacer(Modifier.height(8.dp))

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .toggleable(value = form.consent, role = Role.Checkbox, onValueChange = viewModel::setConsent)
                .padding(vertical = 8.dp),
        ) {
            Checkbox(checked = form.consent, onCheckedChange = null)
            Spacer(Modifier.width(12.dp))
            Text(CONSENT_TEXT, color = muted, style = MaterialTheme.typography.bodyMedium)
        }
        Spacer(Modifier.height(16.dp))

        Button(
            onClick = viewModel::save,
            enabled = viewModel.canSave,
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier.fillMaxWidth().height(52.dp),
        ) {
            Text("Continue", fontWeight = FontWeight.SemiBold)
        }
        if (viewModel.hasProfile) {
            TextButton(
                onClick = viewModel::closeSetup,
                modifier = Modifier.align(Alignment.CenterHorizontally),
            ) {
                Text("Cancel", color = muted)
            }
        }
    }
}

@Composable
private fun GoalOption(item: Intention, checked: Boolean, onChange: (Boolean) -> Unit) {
    val colors = MaterialTheme.colorScheme
    Surface(
        shape = RoundedCornerShape(12.dp),
        color = colors.surfaceVariant,
        border = BorderStroke(1.dp, if (checked) colors.primary else colors.outlineVariant),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier
                .toggleable(value = checked, role = Role.Checkbox, onValueChange = onChange)
                .padding(14.dp),
        ) {
            Checkbox(checked = checked, onCheckedChange = null)
            Spacer(Modifier.width(12.dp))
            Column {
                Text(item.title, fontWeight = FontWeight.SemiBold, color = colors.onSurface)
                Text(item.tip, style = MaterialTheme.typography.bodySmall, color = colors.onSurfaceVariant)
            }
        }
    }
}
