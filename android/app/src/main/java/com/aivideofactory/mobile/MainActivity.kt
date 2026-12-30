package com.aivideofactory.mobile

import android.app.Activity
import android.os.Bundle
import android.graphics.Color
import android.text.InputType
import android.view.Gravity
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.*
import org.json.JSONObject

class MainActivity : Activity() {
    private lateinit var root: LinearLayout
    private lateinit var url: EditText
    private lateinit var token: EditText

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 24, 24, 24)
            setBackgroundColor(Color.rgb(11, 16, 32))
        }
        val title = TextView(this).apply {
            text = "AI VIDEO FACTORY"
            textSize = 24f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
        }
        url = EditText(this).apply {
            setText("http://192.168.1.10:8765")
            setTextColor(Color.WHITE)
            hint = "Server URL (e.g. http://192.168.1.10:8765)"
        }
        token = EditText(this).apply {
            setTextColor(Color.WHITE)
            hint = "Phone-server API token"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        val connect = Button(this).apply {
            text = "Connect securely"
            setOnClickListener { showDashboard() }
        }
        val help = TextView(this).apply {
            text = "Enter the token shown during Termux setup. Keep the server on a trusted local network; do not expose it to the public internet."
            textSize = 13f
            setTextColor(Color.LTGRAY)
        }
        root.addView(title)
        root.addView(url)
        root.addView(token)
        root.addView(connect)
        root.addView(help)
        setContentView(root)
    }

    private fun showDashboard() {
        val target = url.text.toString().trim().trimEnd('/')
        val secret = token.text.toString().trim()
        if (!(target.startsWith("http://") || target.startsWith("https://"))) {
            Toast.makeText(this, "Enter a valid server URL.", Toast.LENGTH_LONG).show()
            return
        }
        if (secret.length < 32) {
            Toast.makeText(this, "API token must contain at least 32 characters.", Toast.LENGTH_LONG).show()
            return
        }
        val web = WebView(this)
        web.settings.javaScriptEnabled = true
        var tokenInjected = false
        web.webViewClient = object : WebViewClient() {
            override fun onPageFinished(view: WebView, pageUrl: String) {
                if (!tokenInjected) {
                    tokenInjected = true
                    val safeToken = JSONObject.quote(secret)
                    view.evaluateJavascript(
                        "localStorage.setItem('factoryApiToken', $safeToken); location.reload();",
                        null
                    )
                }
            }
        }
        setContentView(web)
        web.loadUrl(target)
    }
}
