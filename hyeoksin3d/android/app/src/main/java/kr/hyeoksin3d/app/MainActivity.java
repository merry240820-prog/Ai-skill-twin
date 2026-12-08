package kr.hyeoksin3d.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.text.InputType;
import android.util.Base64;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 혁신3D 안드로이드 앱 — 같은 Wi-Fi의 PC에서 켜 둔 혁신3D에 접속해 화면을 쓴다.
 * 3D 계산(형상·도면·해석·채팅/바이브 설계)은 PC가 하고, 이 앱은 화면(WebView)만 맡는다.
 *
 * 1) PC 혁신3D → 채팅 설계 ⚙ 설정 → '폰 연결' 켜기
 * 2) 앱에서 'PC 찾기'(자동) 또는 주소 입력 → PC 화면에 보이는 6자리 PIN 입력
 */
public class MainActivity extends Activity {
    private static final String PREFS = "hyeoksin3d";
    private static final int DEFAULT_PORT = 8770;
    private static final int FILE_REQUEST = 7;
    private static final String NAVY = "#13254A";
    private static final String ACCENT = "#1F4FD1";

    private WebView web;
    private FrameLayout root;
    private View setupView;
    private TextView status;
    private LinearLayout found;
    private EditText address;
    private ValueCallback<Uri[]> fileCallback;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private boolean mainFrameFailed;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor(NAVY));
        setContentView(root);
        String saved = prefs().getString("url", "");
        if (saved.isEmpty()) showSetup(null);
        else openPc(saved);
    }

    private SharedPreferences prefs() {
        return getSharedPreferences(PREFS, MODE_PRIVATE);
    }

    private int dp(float v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    // ------------------------------------------------------------------ 연결 화면
    private void showSetup(String error) {
        if (web != null) web.setVisibility(View.GONE);
        if (setupView != null) root.removeView(setupView);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(40), dp(24), dp(24));
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        scroll.addView(box);

        TextView title = new TextView(this);
        title.setText("혁신3D");
        title.setTextColor(Color.WHITE);
        title.setTextSize(30);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        box.addView(title);

        TextView sub = new TextView(this);
        sub.setText("PC에서 켜 둔 혁신3D에 연결합니다.\nPC: 채팅 설계 ⚙ 설정 → '폰 연결'을 켜고, 폰과 PC가 같은 Wi-Fi인지 확인하세요.");
        sub.setTextColor(Color.parseColor("#C9D4F2"));
        sub.setTextSize(14);
        sub.setGravity(Gravity.CENTER);
        sub.setPadding(0, dp(8), 0, dp(20));
        box.addView(sub);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(18), dp(18), dp(18), dp(18));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.WHITE);
        bg.setCornerRadius(dp(16));
        card.setBackground(bg);
        box.addView(card, new LinearLayout.LayoutParams(Math.min(dp(420), getResources().getDisplayMetrics().widthPixels - dp(48)),
                ViewGroup.LayoutParams.WRAP_CONTENT));

        Button scan = button("PC 찾기 (자동)", true);
        scan.setOnClickListener(v -> discover());
        card.addView(scan);

        found = new LinearLayout(this);
        found.setOrientation(LinearLayout.VERTICAL);
        card.addView(found);

        TextView or = new TextView(this);
        or.setText("또는 PC 화면에 보이는 주소를 직접 입력");
        or.setTextColor(Color.parseColor("#44526B"));
        or.setTextSize(13);
        or.setPadding(0, dp(16), 0, dp(6));
        card.addView(or);

        address = new EditText(this);
        address.setHint("예) 192.168.0.10:8770");
        address.setSingleLine(true);
        address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setImeOptions(EditorInfo.IME_ACTION_GO);
        String saved = prefs().getString("url", "");
        if (!saved.isEmpty()) address.setText(saved.replace("http://", "").replaceAll("/$", ""));
        address.setOnEditorActionListener((v, id, ev) -> { connectTyped(); return true; });
        card.addView(address);

        Button go = button("연결", false);
        go.setOnClickListener(v -> connectTyped());
        card.addView(go);

        status = new TextView(this);
        status.setTextSize(13);
        status.setPadding(0, dp(12), 0, 0);
        status.setTextColor(Color.parseColor(error != null ? "#DC2626" : "#44526B"));
        status.setText(error != null ? error : "처음 연결하면 PC 화면에 보이는 6자리 PIN을 물어봅니다.");
        card.addView(status);

        setupView = scroll;
        root.addView(scroll, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private Button button(String text, boolean primary) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(15);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setTextColor(primary ? Color.WHITE : Color.parseColor(ACCENT));
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(primary ? Color.parseColor(ACCENT) : Color.parseColor("#E6EDFD"));
        bg.setCornerRadius(dp(10));
        b.setBackground(bg);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(48));
        lp.topMargin = dp(8);
        b.setLayoutParams(lp);
        return b;
    }

    private void connectTyped() {
        String s = address.getText().toString().trim();
        if (s.isEmpty()) {
            status.setText("주소를 입력하세요");
            return;
        }
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://" + s;
        Uri u = Uri.parse(s);
        if (u.getHost() == null) {
            status.setText("주소 형식이 올바르지 않습니다");
            return;
        }
        if (u.getPort() == -1) s = s.replaceAll("/+$", "") + ":" + DEFAULT_PORT;
        openPc(s);
    }

    // ------------------------------------------------------------------ PC 자동 찾기 (UDP 브로드캐스트)
    private void discover() {
        status.setTextColor(Color.parseColor("#44526B"));
        status.setText("같은 Wi-Fi에서 혁신3D PC를 찾는 중…");
        found.removeAllViews();
        new Thread(() -> {
            Map<String, String> pcs = new LinkedHashMap<>();
            String err = null;
            try (DatagramSocket s = new DatagramSocket()) {
                s.setBroadcast(true);
                s.setSoTimeout(400);
                byte[] q = "HYEOKSIN3D?".getBytes(StandardCharsets.US_ASCII);
                InetAddress all = InetAddress.getByName("255.255.255.255");
                long end = System.currentTimeMillis() + 2500;
                int sent = 0;
                byte[] buf = new byte[512];
                while (System.currentTimeMillis() < end) {
                    if (sent < 3) {
                        s.send(new DatagramPacket(q, q.length, all, DEFAULT_PORT + 1));
                        sent++;
                    }
                    try {
                        DatagramPacket p = new DatagramPacket(buf, buf.length);
                        s.receive(p);
                        JSONObject o = new JSONObject(new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8));
                        if (!"Hyeoksin3D".equals(o.optString("app"))) continue;
                        String url = "http://" + p.getAddress().getHostAddress() + ":" + o.optInt("port", DEFAULT_PORT);
                        pcs.put(url, o.optString("name", "혁신3D") + " · " + p.getAddress().getHostAddress());
                    } catch (SocketTimeoutException ignored) {
                        // 다시 보낸다
                    } catch (Exception ignored) {
                        // 다른 응답은 무시
                    }
                }
            } catch (Exception e) {
                err = e.getMessage();
            }
            final String error = err;
            ui.post(() -> showFound(pcs, error));
        }).start();
    }

    private void showFound(Map<String, String> pcs, String error) {
        found.removeAllViews();
        if (pcs.isEmpty()) {
            status.setTextColor(Color.parseColor("#B45309"));
            status.setText("PC를 찾지 못했습니다" + (error != null ? " (" + error + ")" : "")
                    + ".\n· PC에서 '폰 연결'이 켜져 있는지\n· 같은 Wi-Fi인지\n· Windows 방화벽에서 혁신3D를 허용했는지 확인하고, 안 되면 주소를 직접 입력하세요.");
            return;
        }
        status.setTextColor(Color.parseColor("#15803D"));
        status.setText("PC " + pcs.size() + "대를 찾았습니다. 눌러서 연결하세요.");
        for (Map.Entry<String, String> e : pcs.entrySet()) {
            Button b = button(e.getValue(), false);
            b.setOnClickListener(v -> openPc(e.getKey()));
            found.addView(b);
        }
    }

    // ------------------------------------------------------------------ 화면(WebView)
    private void openPc(String url) {
        if (!url.endsWith("/")) url = url + "/";
        prefs().edit().putString("url", url).apply();
        if (setupView != null) {
            root.removeView(setupView);
            setupView = null;
        }
        if (web == null) createWebView();
        web.setVisibility(View.VISIBLE);
        mainFrameFailed = false;
        web.loadUrl(url);
    }

    private void createWebView() {
        WebView.setWebContentsDebuggingEnabled(false);
        web = new WebView(this);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(false);
        ws.setAllowContentAccess(true);
        ws.setLoadWithOverviewMode(true);
        ws.setUseWideViewPort(true);
        ws.setSupportZoom(false);
        ws.setMediaPlaybackRequiresUserGesture(true);
        ws.setUserAgentString(ws.getUserAgentString() + " Hyeoksin3DAndroid/" + BuildConfigVersion.NAME);
        CookieManager.getInstance().setAcceptCookie(true);
        web.addJavascriptInterface(new Bridge(), "H3DAndroid");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                Uri home = Uri.parse(prefs().getString("url", ""));
                if (u.getHost() != null && u.getHost().equals(home.getHost()) && u.getPort() == home.getPort()) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) {
                    // 열 앱이 없으면 무시
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) {
                    mainFrameFailed = true;
                    showSetup("PC에 연결할 수 없습니다: " + err.getDescription()
                            + "\nPC의 혁신3D가 켜져 있고 '폰 연결'이 켜져 있는지 확인하세요.");
                }
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                if (mainFrameFailed) return;
                // 화면의 '저장'이 Windows 앱처럼 저장 함수를 찾도록 같은 모양의 다리를 놓는다
                view.evaluateJavascript("window.pywebview={api:{save_file:function(n,b){return Promise.resolve(H3DAndroid.saveFile(n,b));}}};"
                        + "document.body&&document.body.classList.add('android');", null);
                CookieManager.getInstance().flush();
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                Intent i = new Intent(Intent.ACTION_GET_CONTENT);
                i.addCategory(Intent.CATEGORY_OPENABLE);
                i.setType("*/*"); // STEP·DXF는 휴대폰에 정해진 형식이 없어 모든 파일을 보여 준다
                try {
                    startActivityForResult(Intent.createChooser(i, "파일 선택"), FILE_REQUEST);
                } catch (Exception e) {
                    fileCallback = null;
                    toast("파일 선택 창을 열 수 없습니다");
                    return false;
                }
                return true;
            }
        });
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request == FILE_REQUEST && fileCallback != null) {
            fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            fileCallback = null;
            return;
        }
        super.onActivityResult(request, result, data);
    }

    /** 화면(JavaScript)에서 부르는 저장 기능: 받은 파일을 '다운로드/Hyeoksin3D'에 넣는다. */
    private class Bridge {
        @JavascriptInterface
        public String saveFile(String name, String b64) {
            try {
                byte[] data = Base64.decode(b64, Base64.DEFAULT);
                String safe = name.replaceAll("[\\\\/:*?\"<>|]", "_");
                String where;
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    ContentResolver cr = getContentResolver();
                    ContentValues cv = new ContentValues();
                    cv.put(MediaStore.MediaColumns.DISPLAY_NAME, safe);
                    cv.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/Hyeoksin3D");
                    Uri uri = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                    if (uri == null) throw new IllegalStateException("다운로드 폴더에 쓸 수 없습니다");
                    try (OutputStream os = cr.openOutputStream(uri)) {
                        if (os == null) throw new IllegalStateException("다운로드 폴더에 쓸 수 없습니다");
                        os.write(data);
                    }
                    where = "다운로드/Hyeoksin3D/" + safe;
                } else {
                    File dir = new File(getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), "Hyeoksin3D");
                    if (!dir.exists() && !dir.mkdirs()) throw new IllegalStateException("폴더를 만들 수 없습니다");
                    File f = new File(dir, safe);
                    try (FileOutputStream os = new FileOutputStream(f)) {
                        os.write(data);
                    }
                    where = f.getAbsolutePath();
                }
                final String msg = "저장: " + where;
                ui.post(() -> toast(msg));
                return where;
            } catch (Exception e) {
                final String msg = "저장하지 못했습니다: " + e.getMessage();
                ui.post(() -> toast(msg));
                return "";
            }
        }
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }

    @Override
    public void onBackPressed() {
        if (setupView != null) {
            if (web != null && !mainFrameFailed && !prefs().getString("url", "").isEmpty()) {
                root.removeView(setupView);
                setupView = null;
                web.setVisibility(View.VISIBLE);
                return;
            }
            super.onBackPressed();
            return;
        }
        if (web != null && web.canGoBack()) {
            web.goBack();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("혁신3D")
                .setItems(new String[]{"다시 불러오기", "다른 PC에 연결", "앱 종료"}, (d, which) -> {
                    if (which == 0) web.reload();
                    else if (which == 1) showSetup(null);
                    else finish();
                })
                .show();
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        super.onDestroy();
    }
}
