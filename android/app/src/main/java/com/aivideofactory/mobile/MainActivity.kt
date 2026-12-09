package com.aivideofactory.mobile

import android.app.Activity
import android.os.Bundle
import android.graphics.Color
import android.view.Gravity
import android.widget.*
import android.webkit.WebView
import android.webkit.WebViewClient

class MainActivity : Activity() {
    private lateinit var root: LinearLayout
    private lateinit var url: EditText
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(24, 24, 24, 24); setBackgroundColor(Color.rgb(11,16,32)) }
        val title = TextView(this).apply { text = "AI VIDEO FACTORY"; textSize = 24f; setTextColor(Color.WHITE); gravity = Gravity.CENTER }
        url = EditText(this).apply { setText("http://192.168.1.10:8765"); setTextColor(Color.WHITE); hint = "Server URL (e.g. http://192.168.1.10:8765)" }
        val connect = Button(this).apply { text = "Connect to server"; setOnClickListener { showDashboard() } }
        root.addView(title); root.addView(url); root.addView(connect)
        setContentView(root)
    }
    private fun showDashboard() {
        val web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.webViewClient = WebViewClient()
        web.loadUrl(url.text.toString().trim())
        setContentView(web)
    }
}
