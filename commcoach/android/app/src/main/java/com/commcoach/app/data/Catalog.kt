package com.commcoach.app.data

import org.json.JSONException
import org.json.JSONObject

data class Intention(val key: String, val title: String, val tip: String)

data class Catalog(val advice: List<String>, val intentions: List<Intention>) {
    companion object {
        @Throws(JSONException::class)
        fun parse(json: String): Catalog {
            val root = JSONObject(json)
            val advice = root.getJSONArray("general_advice")
            val items = root.getJSONArray("intentions")
            return Catalog(
                advice = List(advice.length()) { advice.getString(it) },
                intentions = List(items.length()) {
                    val item = items.getJSONObject(it)
                    Intention(item.getString("key"), item.getString("title"), item.getString("tip"))
                },
            )
        }

        /**
         * Used only until the server has been reached once, so first-run setup works offline.
         * server/intentions.py is the real source and replaces this.
         */
        val BUILT_IN = Catalog(
            advice = listOf(
                "Pick one to three goals. Focused goals make later feedback clearer.",
                "Keep your device close and the room reasonably quiet for the best audio.",
                "Tell people you are recording, and only record where that is allowed.",
            ),
            intentions = listOf(
                Intention("clarity", "Speak more clearly", "Use short sentences and pause instead of filling silence."),
                Intention("listening", "Listen better", "Let the other person finish, then take a breath before you answer."),
                Intention("confidence", "Sound more confident", "Trim hedges like \"I guess\" or \"sort of\" and state your point first."),
                Intention("calm", "Stay calm in hard conversations", "Slow down, lower your voice and name the issue before reacting."),
                Intention("language", "Improve grammar and vocabulary", "Work on one repeated mistake at a time; it sticks better."),
                Intention("professional", "Prepare for interviews and meetings", "Lead with the answer, add one example, then stop."),
            ),
        )
    }
}
