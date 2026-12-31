package org.disgaead2.port;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.graphics.Color;
import android.hardware.display.DisplayManager;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.view.Display;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Milestone 0: Vulkan surface + gamepad + ISO document picker + secondary display (Thor). */
public final class MainActivity extends Activity implements DisplayManager.DisplayListener {
    private static final int PICK_GAME = 1, PICK_CORE = 2, PICK_SAVE_TREE = 3, PICK_SAVE_ZIP = 4, EXPORT_SAVE = 5, PICK_TRP = 6, PICK_GPU_DRIVER = 7, PICK_ISO = 8, PICK_PKG = 9;
    private static final String PREFS = "d2";
    private Montagem montagem;
    private Novidades novidades;
    private volatile boolean building;
    private volatile int buildPct;
    private volatile String buildPhase = "firmware", buildDetail = "";
    private String activeTab = "home";
    private LinearLayout sidebarPane, contentPane, contentWrap, trophyStrip;
    private View artSpacer;
    private android.widget.ScrollView contentScroll;
    private final TrophyInfo galleryTrophy = new TrophyInfo();
    private final java.util.Set<Integer> revealedHidden = new java.util.HashSet<>();
    private int trophyFilter = 0, trophySort = 0; // filter: 0=all,1=earned,2=missing; sort: 0=order,1=grade,2=date
    private int trophyLoadGen;
    private Button sidePlayBtn, sideNewsBtn;
    private TextView sideStatusTxt, editionBadgeTxt;
    private android.widget.ProgressBar buildProgBar;
    private TextView buildPctTxt, buildPhaseTxt, buildDetTxt;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private TextView info, iso, coreInfo, logView;
    private LinearLayout panelView;
    private boolean coreStarted;
    // The game core lives as long as the process, but Android may destroy and recreate the Activity while the app is in the
    // background; a new Activity must not offer "Play" again, it must pick the running game back up.
    private static boolean coreRunning;
    private static volatile boolean importing;   // the game folder is being copied
    private SecondScreen second;
    private DisplayManager displays;
    private int buttons;
    private float lx, ly, rx, ry;
    // On-screen controls (touch) merged with the physical controller.
    private TouchControls touchView;
    private TrophyToast trophyToast;
    private LinearLayout trophyPreviewCard;
    private android.widget.FrameLayout tpIconFrame;
    private android.widget.ImageView tpIcon;
    private TextView tpName, tpMeta, tpProgressTxt, tpHint;
    private View tpProgFill;
    private boolean tpVisible = false;
    private int tpFallbackCursor = 0;
    private int tpLastId = -999, tpLastRow = -999, tpLastCount = -1;
    private boolean tpLoading = false;
    private java.util.List<Integer> tpIds = java.util.Collections.emptyList();
    private java.util.Map<Integer, Long> tpEarned = java.util.Collections.emptyMap();
    private int tpPct = 0;
    private int tpLastHatDir = 0;

    // ---- Language: automatic (device) or one chosen inside the app ----
    private static final String KEY_LANG = "lang";
    private static final String[] LANGS = {"en", "pt", "ja", "es"};
    private static final String[] LANG_NAMES = {"English", "Português", "日本語", "Español"};

    private static java.util.Locale localeFor(String lang) {
        switch (lang) {
            case "pt": return new java.util.Locale("pt", "BR");
            case "en": return java.util.Locale.ENGLISH;
            case "ja": return java.util.Locale.JAPANESE;
            case "es": return new java.util.Locale("es");
            default: return null;
        }
    }

    @Override protected void attachBaseContext(android.content.Context base) {
        java.util.Locale loc = localeFor(base.getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_LANG, "en"));
        if (loc != null) {
            android.content.res.Configuration cfg = new android.content.res.Configuration(base.getResources().getConfiguration());
            cfg.setLocale(loc);
            base = base.createConfigurationContext(cfg);
        }
        super.attachBaseContext(base);
    }

    /** "pt", "es", "ja", "en"... the language the interface is showing now. */
    private String appLang() { return getResources().getConfiguration().getLocales().get(0).getLanguage(); }

    private String langLabel() {
        String cur = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_LANG, "en");
        for (int i = 0; i < LANGS.length; i++) if (LANGS[i].equals(cur)) return getString(R.string.lang_label, LANG_NAMES[i]);
        return getString(R.string.lang_label, LANG_NAMES[0]);
    }

    private void cycleLanguage() {
        String cur = getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_LANG, "en");
        int i = 0;
        for (int k = 0; k < LANGS.length; k++) if (LANGS[k].equals(cur)) i = k;
        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_LANG, LANGS[(i + 1) % LANGS.length]).apply();
        recreate();   // the interface is rebuilt in the new language; a running game keeps running
    }
    private android.app.Dialog menuDialog;
    private int tButtons;
    private float tlx, tly, trx, try_;
    private int hat;   // D-pad reported as a hat axis (bits 1024..8192)

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        montagem = new Montagem(this);
        novidades = new Novidades(this);

        FrameLayout root = new FrameLayout(this);
        SurfaceView surface = new SurfaceView(this);
        surface.getHolder().addCallback(new SurfaceHolder.Callback() {
            @Override public void surfaceCreated(SurfaceHolder holder) { NativeBridge.setSurface(holder.getSurface()); }
            @Override public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
                NativeBridge.setSurface(holder.getSurface());
            }
            @Override public void surfaceDestroyed(SurfaceHolder holder) { NativeBridge.setSurface(null); }
        });
        surface.setOnTouchListener((v, ev) -> {
            if (!coreStarted || (panelView != null && panelView.getVisibility() == View.VISIBLE) || !mouseEnabled())
                return false;
            int maskAct = ev.getActionMasked();
            if (maskAct == android.view.MotionEvent.ACTION_POINTER_DOWN && ev.getPointerCount() == 2) {
                NativeBridge.touchEvent(3, 0, 0);   // 2-finger tap = right click / Circle
                return true;
            }
            int act;
            if (maskAct == android.view.MotionEvent.ACTION_DOWN) act = 0;
            else if (maskAct == android.view.MotionEvent.ACTION_MOVE) act = 1;
            else if (maskAct == android.view.MotionEvent.ACTION_UP) act = 2;
            else if (maskAct == android.view.MotionEvent.ACTION_CANCEL) act = 4;
            else return true;
            float[] at = gamePoint(ev.getX(), ev.getY(), Math.max(1, v.getWidth()), Math.max(1, v.getHeight()), fitMode());
            int gx = Math.max(0, Math.min(1279, Math.round(at[0])));
            int gy = Math.max(0, Math.min(719, Math.round(at[1])));
            NativeBridge.touchEvent(act, gx, gy);
            return true;
        });
        root.addView(surface);
        surfaceView = surface;
        root.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            int w = r - l, h = b - t;
            if (w > 0 && h > 0) { viewW = w; viewH = h; applyBufferSize(); }
        });

        // Disgaea D2 full-theme 2-column gothic launcher:
        // Left obsidian sidebar with the player's own ICON0.PNG logo; right full-bleed showcase with PIC1.PNG
        // (Flonne, Laharl & Etna in vibrant color!) and a translucent gothic-framed content column on the left half.
        LinearLayout panel = new LinearLayout(this);
        panelView = panel;
        panel.setOrientation(LinearLayout.HORIZONTAL);
        panel.setBackgroundColor(0xFF0A0C12);

        info = new TextView(this);
        info.setTextColor(0xFF9EA6B5);
        info.setTextSize(12);
        iso = new TextView(this);
        iso.setTextColor(0xFFE6E9F0);
        iso.setTextSize(13);
        coreInfo = new TextView(this);
        coreInfo.setTextColor(0xFFC5CCD9);
        coreInfo.setTextSize(12);
        logView = new TextView(this);
        logView.setTextColor(0xFFE6E9F0);
        logView.setTextSize(12);
        logView.setTypeface(android.graphics.Typeface.MONOSPACE);

        sidebarPane = new LinearLayout(this);
        sidebarPane.setOrientation(LinearLayout.VERTICAL);
        sidebarPane.setBackground(new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0xF5151822, 0xF50C0E14, 0xF518121B}));
        sidebarPane.setPadding(dp(12), dp(12), dp(12), dp(10));

        // Load player's own PS3_GAME/ICON0.PNG logo (falls back to bundled generic home_title when game isn't installed).
        android.widget.ImageView title = new android.widget.ImageView(this);
        title.setAdjustViewBounds(true);
        title.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
        title.setMaxHeight(dp(64));
        boolean loadedGameLogo = false;
        try {
            File base = getExternalFilesDir(null);
            File iconFile = base == null ? null : new File(gameRoot(base), "PS3_GAME/ICON0.PNG");
            if (iconFile != null && iconFile.isFile()) {
                android.graphics.Bitmap logoBmp = android.graphics.BitmapFactory.decodeFile(iconFile.getAbsolutePath());
                if (logoBmp != null) {
                    title.setImageBitmap(logoBmp);
                    loadedGameLogo = true;
                }
            }
        } catch (Throwable ignored) { }
        if (!loadedGameLogo) {
            title.setImageResource(R.drawable.home_title);
            title.setMaxHeight(dp(60));
        }
        sidebarPane.addView(title, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        View titleRule = new View(this);
        titleRule.setBackground(new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{0x00D9A648, 0xFFD9A648, 0xFFC83246, 0x00C83246}));
        LinearLayout.LayoutParams trLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(1.5f));
        trLp.topMargin = dp(6);
        sidebarPane.addView(titleRule, trLp);

        sideStatusTxt = new TextView(this);
        sideStatusTxt.setTextSize(12.5f);
        sideStatusTxt.setTypeface(null, android.graphics.Typeface.BOLD);
        sideStatusTxt.setPadding(dp(2), dp(6), 0, dp(6));
        sidebarPane.addView(sideStatusTxt);

        sidePlayBtn = chunkyButton(getString(R.string.nav_play), 0xFFC83246, 0xFF7C1828, 14.5f);
        sidePlayBtn.setOnClickListener(v -> onPrimaryAction());
        sidebarPane.addView(sidePlayBtn, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(36)));

        LinearLayout navCol = new LinearLayout(this);
        navCol.setOrientation(LinearLayout.VERTICAL);
        navCol.setPadding(0, dp(6), 0, 0);
        addSideTab(navCol, "home", R.string.nav_home);
        addSideTab(navCol, "trofeus", R.string.nav_trophies);
        addSideTab(navCol, "opcoes", R.string.nav_options);
        addSideTab(navCol, "saves", R.string.nav_saves);
        addSideTab(navCol, "dados", R.string.nav_data);
        sideNewsBtn = addSideTab(navCol, "novidades", R.string.nav_news);
        addSideTab(navCol, "sobre", R.string.nav_about);
        android.widget.ScrollView navScroll = new android.widget.ScrollView(this);
        navScroll.addView(navCol);
        sidebarPane.addView(navScroll, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        TextView footer = new TextView(this);
        footer.setText("Disgaea D2  v" + appVersionName());
        footer.setTextColor(0xFF9AA2B2);
        footer.setTextSize(11);
        sidebarPane.addView(footer);

        View divider = new View(this);
        divider.setBackground(new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0xFF3E4554, 0xFFD9A648, 0xFFA8B0BC, 0xFFC83246, 0xFF3E4554}));

        // Right side: crisp full-color PIC1.PNG showcase with characters positioned prominently on the right.
        FrameLayout contentHost = new FrameLayout(this);
        contentHost.setBackground(new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TL_BR,
                new int[]{0xFF141824, 0xFF0B0D14, 0xFF1E131D}));

        File artBase = getExternalFilesDir(null);
        android.graphics.Bitmap picBmp = null;
        try {
            File pic = artBase == null ? null : new File(gameRoot(artBase), "PS3_GAME/PIC1.PNG");
            if (pic != null && pic.isFile()) {
                android.graphics.BitmapFactory.Options o = new android.graphics.BitmapFactory.Options();
                o.inPreferredConfig = android.graphics.Bitmap.Config.ARGB_8888;
                picBmp = android.graphics.BitmapFactory.decodeFile(pic.getAbsolutePath(), o);
            }
        } catch (Throwable ignored) { }

        if (picBmp != null) {
            final android.graphics.Bitmap showcaseBmp = picBmp;
            View showcaseView = new View(this) {
                private final android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG | android.graphics.Paint.ANTI_ALIAS_FLAG);
                @Override protected void onDraw(android.graphics.Canvas c) {
                    int vw = getWidth(), vh = getHeight();
                    if (vw <= 0 || vh <= 0) return;
                    // Focus on the main artwork area where Flonne, Laharl and Etna sit, ignoring the blank white left margin.
                    int bw = showcaseBmp.getWidth(), bh = showcaseBmp.getHeight();
                    int cropX = Math.round(bw * 0.30f);
                    android.graphics.Rect src = new android.graphics.Rect(cropX, 0, bw, bh);
                    float srcW = src.width(), srcH = src.height();
                    float scale = Math.max((float) vw / srcW, (float) vh / srcH);
                    float dw = srcW * scale, dh = srcH * scale;
                    float dx = (vw - dw) * 0.72f; // frame Flonne, Laharl & Etna cleanly across the right canvas
                    float dy = (vh - dh) * 0.5f;
                    c.drawBitmap(showcaseBmp, src, new android.graphics.RectF(dx, dy, dx + dw, dy + dh), p);
                }
            };
            contentHost.addView(showcaseView, new FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

            // Gentle vignette only along the left edge so Flonne, Laharl & Etna stay bright, sharp & vibrant!
            View leftFade = new View(this);
            leftFade.setBackground(new android.graphics.drawable.GradientDrawable(
                    android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT,
                    new int[]{0xD90A0C12, 0x550D1018, 0x000D1018, 0x000D1018, 0x180A0C12}));
            contentHost.addView(leftFade, new FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        }

        // Translucent gothic-bordered scroll card (all 4 diamond corners stay framed on screen!).
        contentPane = new LinearLayout(this);
        contentPane.setOrientation(LinearLayout.VERTICAL);
        contentPane.setPadding(dp(16), dp(14), dp(16), dp(16));

        contentScroll = new android.widget.ScrollView(this);
        contentScroll.setVerticalScrollBarEnabled(false);
        contentScroll.setBackground(gothicCard(0xC811141E, 0xC00A0C12, 10));
        contentScroll.setPadding(dp(2), dp(2), dp(2), dp(2));
        contentScroll.addView(contentPane);

        contentWrap = new LinearLayout(this);
        contentWrap.setOrientation(LinearLayout.HORIZONTAL);
        contentWrap.setPadding(dp(14), dp(14), dp(14), dp(14));
        contentWrap.addView(contentScroll, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 0.56f));
        artSpacer = new View(this);
        contentWrap.addView(artSpacer, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 0.44f));

        // Subtle region/edition pill floating in the top-right corner of the artwork.
        TextView editionBadge = new TextView(this);
        editionBadgeTxt = editionBadge;
        editionBadge.setText("BLUS / D2");
        if (artBase != null) {
            File gRoot = findGameRoot(gameRoot(artBase), 3);
            File sfo = gRoot == null ? null : new File(gRoot, "PS3_GAME/PARAM.SFO");
            if (sfo != null && sfo.isFile()) {
                try (java.io.FileInputStream fis = new java.io.FileInputStream(sfo)) {
                    byte[] sb = new byte[(int) Math.min(sfo.length(), 4096)];
                    int n = fis.read(sb);
                    String raw = n > 0 ? new String(sb, 0, n, StandardCharsets.ISO_8859_1) : "";
                    if (raw.contains("BLUS31313")) editionBadge.setText("US  •  BLUS31313");
                    else if (raw.contains("BLES01939")) editionBadge.setText("EU  •  BLES01939");
                    else if (raw.contains("BLJS10206")) editionBadge.setText("JP  •  BLJS10206");
                } catch (Throwable ignored) { }
            }
        }
        editionBadge.setTextColor(0xFFF6F2E8);
        editionBadge.setTextSize(10.5f);
        editionBadge.setTypeface(null, android.graphics.Typeface.BOLD);
        editionBadge.setPadding(dp(10), dp(4), dp(10), dp(4));
        editionBadge.setBackground(gothicCard(0xB8141722, 0xB80A0C12, 6));
        FrameLayout.LayoutParams ebLp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.END);
        ebLp.topMargin = dp(12);
        ebLp.rightMargin = dp(14);

        // Bottom-left trophy showcase strip on Home (5 real game icons + earned count; tapping opens the Trophy Gallery).
        trophyStrip = new LinearLayout(this);
        trophyStrip.setOrientation(LinearLayout.HORIZONTAL);
        trophyStrip.setGravity(Gravity.CENTER_VERTICAL);
        trophyStrip.setPadding(dp(7), dp(5), dp(10), dp(5));
        trophyStrip.setBackground(gothicCard(0xCC11141E, 0xCC0A0C12, 8));
        trophyStrip.setOnClickListener(v -> {
            if (building || importing) return;
            activeTab = "trofeus";
            refreshLauncher();
        });
        FrameLayout.LayoutParams tsLp = new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.WRAP_CONTENT, FrameLayout.LayoutParams.WRAP_CONTENT,
                Gravity.BOTTOM | Gravity.START);
        tsLp.bottomMargin = dp(12);
        tsLp.leftMargin = dp(14);
        trophyStrip.setVisibility(View.GONE);
        refreshHomeTrophyStrip();

        contentHost.addView(contentWrap, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        contentHost.addView(editionBadge, ebLp);
        contentHost.addView(trophyStrip, tsLp);

        panel.addView(sidebarPane, new LinearLayout.LayoutParams(dp(214), LinearLayout.LayoutParams.MATCH_PARENT));
        panel.addView(divider, new LinearLayout.LayoutParams(dp(2), LinearLayout.LayoutParams.MATCH_PARENT));
        panel.addView(contentHost, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.MATCH_PARENT, 1f));

        root.addView(panel, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));
        touchView = new TouchControls(this);
        touchView.setVisibility(View.GONE);
        touchView.setListener(new TouchControls.Listener() {
            @Override public void onTouchState(int b, float a, float c, float d, float e) {
                tButtons = b; tlx = a; tly = c; trx = d; try_ = e;
                pushInput();
            }
            @Override public void onMenu() { if (coreStarted) toggleLauncherOverlay(); }
        });
        root.addView(touchView, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));
        trophyToast = new TrophyToast(this);
        root.addView(trophyToast, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));
        buildTrophyPreviewCard(root);
        applyTouchSettings();
        setContentView(root);
        showGame();
        showCore();
        refreshLauncher();
        if (sidePlayBtn != null) {
            setLauncherSelected(sidePlayBtn);
            sidePlayBtn.post(() -> sidePlayBtn.requestFocus());
        }
        if (novidades.naHora()) checkUpdatesAsync(false);
        if (coreRunning) {   // recreated while the game was already running: back to the game, not to the home screen
            coreStarted = true;
            panelView.setVisibility(View.GONE);
        }

        displays = (DisplayManager) getSystemService(DISPLAY_SERVICE);
        displays.registerDisplayListener(this, handler);
        updateSecondScreen();
        handler.post(refresh);
    }

    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            String vulkan = NativeBridge.info();
            info.setText(vulkan);
            if (coreStarted) logView.setText(logTail(0, 10));
            updateTouchControls();
            pollTrophyEvents();
            pollUiEvents();
            pollTrophyPreview();
            if (second != null) second.setStatus(vulkan + "\n" + getString(R.string.status_input, describeInput()));
            handler.postDelayed(this, coreStarted ? 150 : 500);
        }
    };

    private void buildTrophyPreviewCard(FrameLayout root) {
        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
        int cardW = Math.max(dp(180), Math.min(dp(260), dm.widthPixels * 28 / 100));
        trophyPreviewCard = new LinearLayout(this);
        trophyPreviewCard.setOrientation(LinearLayout.VERTICAL);
        trophyPreviewCard.setGravity(android.view.Gravity.CENTER_HORIZONTAL);
        trophyPreviewCard.setPadding(dp(14), dp(14), dp(14), dp(12));
        trophyPreviewCard.setBackground(gothicCard(0xE8131620, 0xE80A0C12, 10));
        trophyPreviewCard.setClickable(false);
        trophyPreviewCard.setFocusable(false);
        trophyPreviewCard.setVisibility(View.GONE);

        tpIconFrame = new android.widget.FrameLayout(this);
        tpIconFrame.setPadding(dp(3), dp(3), dp(3), dp(3));
        tpIcon = new android.widget.ImageView(this);
        tpIcon.setScaleType(android.widget.ImageView.ScaleType.FIT_CENTER);
        tpIconFrame.addView(tpIcon, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        int iconSz = Math.max(dp(80), Math.min(dp(112), dm.heightPixels * 24 / 100));
        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(iconSz, iconSz);
        ilp.bottomMargin = dp(10);
        trophyPreviewCard.addView(tpIconFrame, ilp);

        tpName = new TextView(this);
        tpName.setTextColor(0xFFF5F6FA);
        tpName.setTextSize(14f);
        tpName.setTypeface(null, android.graphics.Typeface.BOLD);
        tpName.setGravity(android.view.Gravity.CENTER);
        tpName.setMaxLines(2);
        tpName.setEllipsize(android.text.TextUtils.TruncateAt.END);
        tpName.setShadowLayer(dp(2), 0, dp(1), 0xFF000000);
        trophyPreviewCard.addView(tpName, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        tpMeta = new TextView(this);
        tpMeta.setTextSize(11.5f);
        tpMeta.setTypeface(null, android.graphics.Typeface.BOLD);
        tpMeta.setGravity(android.view.Gravity.CENTER);
        tpMeta.setPadding(0, dp(4), 0, dp(8));
        trophyPreviewCard.addView(tpMeta, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        FrameLayout track = new FrameLayout(this);
        android.graphics.drawable.GradientDrawable trk = new android.graphics.drawable.GradientDrawable();
        trk.setCornerRadius(dp(3));
        trk.setColor(0xFF252A36);
        track.setBackground(trk);
        tpProgFill = new View(this);
        android.graphics.drawable.GradientDrawable fl = new android.graphics.drawable.GradientDrawable();
        fl.setCornerRadius(dp(3));
        fl.setColor(0xFFD9A648);
        tpProgFill.setBackground(fl);
        track.addView(tpProgFill, new FrameLayout.LayoutParams(0, FrameLayout.LayoutParams.MATCH_PARENT));
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(5));
        tlp.bottomMargin = dp(4);
        trophyPreviewCard.addView(track, tlp);

        tpProgressTxt = new TextView(this);
        tpProgressTxt.setTextColor(0xFFD9A648);
        tpProgressTxt.setTextSize(11.5f);
        tpProgressTxt.setTypeface(null, android.graphics.Typeface.BOLD);
        tpProgressTxt.setGravity(android.view.Gravity.CENTER);
        trophyPreviewCard.addView(tpProgressTxt);

        tpHint = new TextView(this);
        tpHint.setTextColor(0xFF9EA6B5);
        tpHint.setTextSize(10.5f);
        tpHint.setGravity(android.view.Gravity.CENTER);
        tpHint.setMaxLines(2);
        tpHint.setEllipsize(android.text.TextUtils.TruncateAt.END);
        tpHint.setPadding(0, dp(5), 0, 0);
        trophyPreviewCard.addView(tpHint);

        FrameLayout.LayoutParams clp = new FrameLayout.LayoutParams(cardW, FrameLayout.LayoutParams.WRAP_CONTENT,
                android.view.Gravity.TOP | android.view.Gravity.END);
        clp.topMargin = Math.max(dp(44), dm.heightPixels * 12 / 100);
        clp.rightMargin = Math.max(dp(16), dm.widthPixels * 35 / 1000);
        root.addView(trophyPreviewCard, clp);
    }

    private void hideTrophyPreview() {
        if (tpVisible) {
            tpVisible = false;
            tpLastId = -999;
            tpLastRow = -999;
            if (trophyPreviewCard != null) trophyPreviewCard.setVisibility(View.GONE);
        }
    }

    private void ensureTrophyPreviewData(Runnable onReady) {
        if (tpLoading) return;
        tpLoading = true;
        final File base = getExternalFilesDir(null);
        final File trophiesDir = base != null ? new File(base, "gamedata/trophies") : null;
        new Thread(() -> {
            try {
                TrophyInfo.language = appLang();
                boolean ok;
                synchronized (galleryTrophy) {
                    ok = galleryTrophy.load(gameRoot(base), trpExtra());
                }
                final java.util.Map<Integer, Long> earned = trophiesDir != null
                        ? TrophyInfo.readEarned(trophiesDir) : java.util.Collections.emptyMap();
                final java.util.List<Integer> ids;
                final int pct;
                synchronized (galleryTrophy) {
                    ids = ok ? galleryTrophy.ids() : java.util.Collections.emptyList();
                    pct = trophyPct(galleryTrophy, earned, ids);
                }
                runOnUiThread(() -> {
                    tpIds = ids;
                    tpEarned = earned;
                    tpPct = pct;
                    tpLoading = false;
                    if (onReady != null) onReady.run();
                });
            } catch (Throwable ignored) {
                runOnUiThread(() -> tpLoading = false);
            }
        }, "d2-tp-load").start();
    }

    private void pollTrophyPreview() {
        if (trophyPreviewCard == null || !coreStarted
                || (panelView != null && panelView.getVisibility() == View.VISIBLE)
                || (menuDialog != null && menuDialog.isShowing())) {
            hideTrophyPreview();
            return;
        }
        String raw = NativeBridge.trophyPreview();
        if (raw == null) {
            hideTrophyPreview();
            return;
        }
        String[] parts = raw.split("\\|");
        if (parts.length < 5) { hideTrophyPreview(); return; }
        int selId, rowIdx, count, r0Gallery;
        try {
            selId = Integer.parseInt(parts[1]);
            rowIdx = Integer.parseInt(parts[2]);
            count = Integer.parseInt(parts[3]);
            r0Gallery = Integer.parseInt(parts[4]);
        } catch (NumberFormatException e) { hideTrophyPreview(); return; }

        if (!tpVisible) {
            tpVisible = true;
            tpFallbackCursor = 0;
            tpLastId = -999;
            tpLastRow = -999;
            trophyPreviewCard.setVisibility(View.VISIBLE);
            ensureTrophyPreviewData(() -> {
                tpLastId = -999;
                pollTrophyPreview();
            });
        }
        if (tpIds.isEmpty()) return;

        int totalRows = count + (r0Gallery != 0 ? 1 : 0);
        if (totalRows <= 0) totalRows = tpIds.size() + (r0Gallery != 0 ? 1 : 0);
        int effRow = rowIdx >= 0 ? rowIdx : Math.max(0, Math.min(totalRows - 1, tpFallbackCursor));
        int effId = selId;
        if (effId < 0) {
            int tIdx = effRow - (r0Gallery != 0 ? 1 : 0);
            if (tIdx >= 0 && tIdx < tpIds.size()) effId = tpIds.get(tIdx);
        }
        if (effId == tpLastId && effRow == tpLastRow && count == tpLastCount) return;
        tpLastId = effId;
        tpLastRow = effRow;
        tpLastCount = count;
        renderTrophyPreview(effId, effRow == 0 && r0Gallery != 0);
    }

    private void renderTrophyPreview(int id, boolean isGalleryRow) {
        final int targetId = isGalleryRow && !tpIds.isEmpty() ? tpIds.get(0) : id;
        final boolean earned = !isGalleryRow && tpEarned.containsKey(targetId);
        final int done = tpEarned.size(), total = tpIds.size();
        tpProgressTxt.setText(done + " / " + total + "  •  " + tpPct + "%");
        View track = (View) tpProgFill.getParent();
        track.post(() -> {
            int w = track.getWidth();
            if (w > 0) {
                android.view.ViewGroup.LayoutParams lp = tpProgFill.getLayoutParams();
                lp.width = Math.max(tpPct > 0 ? dp(4) : 0, w * tpPct / 100);
                tpProgFill.setLayoutParams(lp);
            }
        });

        new Thread(() -> {
            final TrophyInfo.Entry e;
            synchronized (galleryTrophy) {
                e = galleryTrophy.get(targetId);
            }
            runOnUiThread(() -> {
                if (!tpVisible || (tpLastId != id && !(isGalleryRow && tpLastRow == 0))) return;
                android.graphics.drawable.GradientDrawable fr = new android.graphics.drawable.GradientDrawable();
                fr.setCornerRadius(dp(8));
                fr.setColor(0xFF0A0C12);
                fr.setStroke(dp(earned ? 2 : 1.5f), earned ? 0xFFD9A648 : 0xFF6C7484);
                tpIconFrame.setBackground(fr);
                if (e != null && e.icon != null) {
                    tpIcon.setImageBitmap(e.icon);
                    applyTrophyIconTint(tpIcon, earned || isGalleryRow);
                } else {
                    tpIcon.setImageDrawable(null);
                }
                if (isGalleryRow) {
                    tpName.setText(R.string.nav_trophies);
                    tpMeta.setText("◆  " + done + " / " + total);
                    tpMeta.setTextColor(0xFFF0C35E);
                    tpHint.setText("X  " + (appLang().startsWith("pt") ? "Abrir galeria completa" : "Open full gallery"));
                } else if (e != null) {
                    boolean secret = e.hidden && !earned;
                    tpName.setText(secret ? "???" : (e.name.isEmpty() ? ("#" + targetId) : e.name));
                    boolean pt = appLang().startsWith("pt");
                    String gName = "P".equals(e.grade) ? (pt ? "Platina" : "Platinum")
                            : "G".equals(e.grade) ? (pt ? "Ouro" : "Gold")
                            : "S".equals(e.grade) ? (pt ? "Prata" : "Silver")
                            : "Bronze";
                    String status = earned
                            ? (pt ? "Conquistado" : "Earned")
                            : (pt ? "Bloqueado" : "Locked");
                    tpMeta.setText((earned ? "★ " : "☆ ") + gName + "  •  " + status);
                    tpMeta.setTextColor(earned ? trophyGradeColor(e.grade) : 0xFF9EA6B5);
                    tpHint.setText(secret ? "" : e.detail.replace('\n', ' '));
                }
            });
        }, "d2-tp-icon").start();
    }

    private void toggleLauncherOverlay() {
        if (panelView == null) return;
        if (panelView.getVisibility() == View.VISIBLE) {
            panelView.setVisibility(View.GONE);
        } else {
            releaseGameInput();
            refreshLauncher();
            panelView.setVisibility(View.VISIBLE);
            if (sidePlayBtn != null) sidePlayBtn.requestFocus();
        }
    }

    /** Actions requested from the native PS3 options menu (Settings -> □). */
    private void pollUiEvents() {
        if (!coreStarted) return;
        for (int i = 0; i < 6; i++) {
            String e = NativeBridge.uiEvent();
            if (e == null) break;
            int bar = e.indexOf('|');
            if (bar < 0) continue;
            int kind = 0, arg = 0;
            try {
                kind = Integer.parseInt(e.substring(0, bar));
                arg = Integer.parseInt(e.substring(bar + 1));
            } catch (NumberFormatException ignored) { continue; }
            if (kind == 1) {
                syncSettingsFromCfg(arg == 1);
            } else if (kind == 2) {
                releaseGameInput();
                showSaves();
            } else if (kind == 3) {
                releaseGameInput();
                showTrophiesDialog();
            } else if (kind == 4) {
                releaseGameInput();
                refreshLauncher();
                if (panelView != null) {
                    panelView.setVisibility(View.VISIBLE);
                    if (sidePlayBtn != null) sidePlayBtn.requestFocus();
                }
            } else if (kind == 5) {
                releaseGameInput();
                final LinearLayout box = new LinearLayout(this);
                box.setOrientation(LinearLayout.VERTICAL);
                box.setPadding(dp(24), dp(20), dp(24), dp(20));
                box.setBackground(launcherPanel());
                final android.app.Dialog d = new android.app.Dialog(this, android.R.style.Theme_Material_Dialog_NoActionBar);
                d.setContentView(box);
                if (d.getWindow() != null) d.getWindow().setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
                d.show();
                quitGame(d, box);
            }
        }
    }

    /** Mirrors changes made in the native PS3 menu back into SharedPreferences & live Android views. */
    private void syncSettingsFromCfg(boolean notifyGameTextRestart) {
        File cfg = new File(getExternalFilesDir(null), "d2_android.cfg");
        if (!cfg.isFile()) return;
        SharedPreferences.Editor ed = getSharedPreferences(PREFS, MODE_PRIVATE).edit();
        try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader(cfg))) {
            String line;
            while ((line = br.readLine()) != null) {
                int eq = line.indexOf('=');
                if (eq <= 0) continue;
                String k = line.substring(0, eq).trim();
                String v = line.substring(eq + 1).trim();
                if ("lang".equals(k)) continue;
                int n;
                try { n = Integer.parseInt(v); } catch (NumberFormatException ignored) { continue; }
                if ("scale".equals(k) || "bufscale".equals(k)) ed.putInt(KEY_SCALE, n);
                else if ("outres".equals(k)) ed.putInt(KEY_OUTRES, Math.max(0, Math.min(3, n)));
                else if ("upscaler".equals(k)) ed.putInt(KEY_UPSCALER, Math.max(0, Math.min(2, n)));
                else if ("fit".equals(k)) ed.putInt(KEY_FIT, Math.max(0, Math.min(2, n)));
                else if ("fpscap".equals(k)) ed.putInt(KEY_FPS_CAP, n);
                else if ("speed".equals(k)) ed.putInt(KEY_SPEED, n);
                else if ("vsync".equals(k)) ed.putBoolean(KEY_VSYNC, n != 0);
                else if ("earlyflip".equals(k)) ed.putBoolean(KEY_EARLY, n != 0);
                else if ("showfps".equals(k)) ed.putInt(KEY_FPS_MODE, Math.max(0, Math.min(2, n)));
                else if ("fpspos".equals(k)) ed.putInt(KEY_FPS_POS, Math.max(0, Math.min(3, n)));
                else if ("perfmode".equals(k)) ed.putBoolean(KEY_PERF, n != 0);
                else if ("mouse".equals(k)) ed.putBoolean(KEY_MOUSE, n != 0);
                else if ("skipmovies".equals(k)) ed.putBoolean(KEY_SKIP_MOVIES, n != 0);
                else if ("gametext".equals(k)) ed.putBoolean(KEY_GAME_TEXT, n != 0);
                else if ("diag".equals(k)) ed.putBoolean(KEY_DIAG, n != 0);
                else if ("trophylock".equals(k)) ed.putBoolean(KEY_TROPHY_LOCK, n != 0);
                else if ("tcmode".equals(k)) ed.putInt(KEY_TC_MODE, Math.max(0, Math.min(2, n)));
                else if ("tcsize".equals(k)) ed.putInt(KEY_TC_SIZE, n);
                else if ("tcalpha".equals(k)) ed.putInt(KEY_TC_ALPHA, n);
                else if ("tchaptic".equals(k)) ed.putBoolean(KEY_TC_HAPTIC, n != 0);
                else if ("tclstick".equals(k)) ed.putBoolean(KEY_TC_LSTICK, n != 0);
                else if ("tcrstick".equals(k)) ed.putBoolean(KEY_TC_RSTICK, n != 0);
                else if ("sharpen".equals(k) || "scanlines".equals(k) || "crtmask".equals(k)
                        || "vignette".equals(k) || "vivid".equals(k) || "aa".equals(k)) {
                    ed.putInt("f_" + k, n);
                }
            }
        } catch (java.io.IOException ignored) { }
        ed.apply();
        applyBufferSize();
        applyTouchSettings();
        updateTouchControls();
        if (notifyGameTextRestart) toast(getString(R.string.game_text_restart));
    }

    /** Visual trophy gallery popup opened from the native PS3 Trophies tab. */
    private void showTrophiesDialog() {
        if (menuDialog != null && menuDialog.isShowing()) return;
        final LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(16), dp(20), dp(16));
        root.setBackground(launcherPanel());
        TextView title = new TextView(this);
        title.setText(R.string.nav_trophies);
        title.setTextColor(0xFFF2F4F8);
        title.setTextSize(20);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(title);
        final android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        final LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(content);
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        slp.topMargin = dp(8);
        root.addView(scroll, slp);
        final Button close = glassButton(getString(R.string.menu_resume), true, 0xFFD9A648);
        close.setMinimumHeight(dp(40));
        addRow(root, close);
        final android.app.Dialog dialog = new android.app.Dialog(this, android.R.style.Theme_Material_Dialog_NoActionBar);
        menuDialog = dialog;
        final Runnable[] reload = new Runnable[1];
        reload[0] = () -> {
            content.removeAllViews();
            populateTrophyGallery(content, reload[0], dialog::isShowing);
        };
        reload[0].run();
        close.setOnClickListener(v -> dialog.dismiss());
        dialog.setContentView(root);
        dialog.setOnDismissListener(d -> { if (menuDialog == dialog) menuDialog = null; });
        android.view.Window w = dialog.getWindow();
        if (w != null) {
            w.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
            w.setDimAmount(0.45f);
        }
        dialog.show();
        if (w != null) {
            android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
            w.setLayout(Math.min(dp(640), dm.widthPixels * 92 / 100), dm.heightPixels * 92 / 100);
        }
        close.requestFocus();
    }

    /** Trophy banners: the core reports each trophy it records (or blocks because of the trophy lock). */
    private void pollTrophyEvents() {
        if (trophyToast == null || !coreStarted) return;
        for (int i = 0; i < 6; i++) {
            String e = NativeBridge.trophyEvent();
            if (e == null) break;
            int bar = e.indexOf('|');
            if (bar < 0) continue;
            showTrophyBanner(e.substring(0, bar).equals("1"), e.substring(bar + 1));
        }
    }

    private final TrophyInfo trophyInfo = new TrophyInfo();

    private void showTrophyBanner(boolean blocked, String id) {
        if (trophyToast == null) return;
        TrophyInfo.Entry e = null;
        try {
            TrophyInfo.language = appLang();
            trophyInfo.load(gameRoot(), trpExtra());
            e = trophyInfo.get(Integer.parseInt(id));
        } catch (NumberFormatException ignored) { }
        String sub = getString(blocked ? R.string.trophy_blocked_sub : R.string.trophy_unlocked_sub, id);
        String title = getString(blocked ? R.string.trophy_blocked_title : R.string.trophy_unlocked_title);
        String grade = "";
        android.graphics.Bitmap icon = null;
        if (e != null) {
            if (!e.name.isEmpty()) sub = e.name;
            icon = e.icon;
            grade = e.grade;
            if (!blocked) title = gradeTitle(grade, title);
        }
        trophyToast.show(title, sub, blocked, icon, grade);
    }

    private String gradeTitle(String grade, String fallback) {
        switch (grade) {
            case "B": return getString(R.string.trophy_bronze);
            case "S": return getString(R.string.trophy_silver);
            case "G": return getString(R.string.trophy_gold);
            case "P": return getString(R.string.trophy_platinum);
            default: return fallback;
        }
    }

    /** A TROPHY.TRP the player picked by hand (used when the game folder does not contain one). */
    private File trpExtra() { return new File(getExternalFilesDir(null), "TROPHY.TRP"); }

    private int trophyCount() {
        File[] files = new File(getExternalFilesDir(null), "gamedata/trophies").listFiles((d, n) -> n.endsWith(".json"));
        int count = 0;
        if (files != null) for (File f : files) {
            try (java.io.BufferedReader r = new java.io.BufferedReader(new java.io.FileReader(f))) {
                String line;
                while ((line = r.readLine()) != null) if (line.contains("\"id\"")) count++;
            } catch (java.io.IOException ignored) { }
        }
        return count;
    }

    // Reset: with the game running the SDK keeps the trophies in memory and writes them back, so the game is closed through
    // the same quit gate (no save being written) right after the trophy files are deleted; the next start has none.
    private void confirmTrophyReset(final Button label) {
        glassPrompt(getString(R.string.trophy_reset_title),
                getString(coreStarted ? R.string.trophy_reset_msg_running : R.string.trophy_reset_msg), null,
                getString(R.string.trophy_reset_do), () -> doTrophyReset(label));
    }

    private void doTrophyReset(final Button label) {
        final boolean running = coreStarted;
        final int[] tries = {0};
        handler.post(new Runnable() {
            @Override public void run() {
                int state = running ? NativeBridge.requestStop() : 1;
                if (state == 0 && ++tries[0] <= 120) { handler.postDelayed(this, 250); return; }   // a save is being written
                File[] files = new File(getExternalFilesDir(null), "gamedata/trophies").listFiles((dir, n) -> n.endsWith(".json"));
                if (files != null) for (File f : files) //noinspection ResultOfMethodCallIgnored
                    f.delete();
                if (running) {
                    android.widget.Toast.makeText(MainActivity.this, R.string.trophy_reset_done_running, android.widget.Toast.LENGTH_LONG).show();
                    handler.postDelayed(() -> {
                        finishAndRemoveTask();
                        android.os.Process.killProcess(android.os.Process.myPid());
                    }, 1500);
                } else {
                    android.widget.Toast.makeText(MainActivity.this, R.string.trophy_reset_done, android.widget.Toast.LENGTH_LONG).show();
                    label.setText(getString(R.string.trophy_reset_button, trophyCount()));
                }
            }
        });
    }

    private String describeInput() {
        if (buttons == 0 && lx == 0 && ly == 0) return getString(R.string.no_pad);
        return String.format("0x%X  L(%.2f, %.2f)", buttons, lx, ly);
    }

    private void showGame() {
        if (importing) iso.setText(R.string.game_copying_wait);
        else iso.setText(findGameRoot(gameRoot(), 3) == null ? R.string.no_game : eboot() == null ? R.string.game_needs_package : R.string.game_ready);
    }

    private void importGame(Uri picked, boolean image) {
        if (importing || coreStarted) return;
        importing = true;
        getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        logView.setText("");
        showGame();
        final File files = getExternalFilesDir(null);
        new Thread(() -> {
            String problem = "", left = "";
            GameImport.Result outcome = GameImport.Result.FAILED;
            try (android.os.ParcelFileDescriptor pfd = image ? getContentResolver().openFileDescriptor(picked, "r") : null;
                 java.io.FileInputStream in = pfd == null ? null : new java.io.FileInputStream(pfd.getFileDescriptor())) {
                GameImport job = new GameImport(image ? new IsoSource(in.getChannel()) : new TreeSource(getContentResolver(), picked));
                outcome = job.run(new File(files, "game-app.part"), importedGame(files), (done, total) -> handler.post(() -> {
                        if (importing) iso.setText(getString(R.string.game_copying, total > 0 ? (int) (done * 100 / total) : 0, done >> 20, total >> 20));
                    }));
                problem = job.error;
                if (job.leftover != null) left = job.leftover.getName();
            } catch (java.io.IOException | RuntimeException e) {
                problem = String.valueOf(e.getMessage());
            }
            final GameImport.Result result = outcome;
            final String error = problem, leftover = left;
            handler.post(() -> {
                importing = false;
                getWindow().clearFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                trophyInfo.reset();
                synchronized (galleryTrophy) { galleryTrophy.reset(); }
                showGame();
                showCore();
                switch (result) {
                    case OK:
                        logView.setText(leftover.isEmpty() ? getString(R.string.game_copied)
                                : getString(R.string.game_copied) + "\n" + getString(R.string.game_old_left, leftover));
                        break;
                    case NO_GAME: logView.setText(R.string.game_not_there); break;
                    case UNREADABLE: logView.setText(R.string.game_unreadable); break;
                    case NO_SPACE: logView.setText(R.string.game_no_space); break;
                    default: logView.setText(getString(R.string.game_copy_failed, error));
                }
            });
        }, "game-import").start();
    }

    private File coreFile() { return new File(getFilesDir(), "libd2core.so"); }
    private File coreElf() { return new File(getFilesDir(), "EBOOT.elf"); }
    private File manualCoreMarker() { return new File(getFilesDir(), "libd2core.manual"); }
    private boolean legacyReady(boolean exeOk) {
        if (montagem == null || !montagem.legacyPronta() || eboot() == null) return false;
        return !montagem.hasToolkitAsset() || !exeOk || manualCoreMarker().isFile();
    }

    /** The copy made by "Choose game folder" when there is one; otherwise the folder the player filled by hand. */
    private static File importedGame(File files) { return new File(files, "game-app"); }
    private static File gameRoot(File files) {
        File own = importedGame(files);
        return findGameRoot(own, 0) != null ? own : new File(files, "game");
    }
    private File gameRoot() { return gameRoot(getExternalFilesDir(null)); }

    private static final String KEY_SCALE = "scale_pct", KEY_FPS = "show_fps", KEY_EARLY = "early_flip", KEY_TROPHY_LOCK = "trophy_lock", KEY_GPU_DRIVER = "gpu_driver", KEY_PERF = "perf_mode";
    private static final String KEY_UPSCALER = "upscaler", KEY_OUTRES = "out_res", KEY_FIT = "picture_fit", KEY_FPS_CAP = "fps_cap", KEY_FPS_MODE = "fps_mode", KEY_FPS_POS = "fps_pos", KEY_MOUSE = "mouse", KEY_SKIP_MOVIES = "skip_movies_106", KEY_GAME_TEXT = "game_text", KEY_SPEED = "game_speed", KEY_VSYNC = "vsync", KEY_DIAG = "diag_mode";
    private static final int[] SCALES = {50, 60, 67, 75, 100};
    private static final int[] SPEEDS = {100, 150, 200, 300};
    private static final int[] FPS_CAPS = {0, 30, 60, 120};
    private static final String[] LAUNCHER_TABS = {"home", "trofeus", "opcoes", "saves", "dados", "novidades", "sobre"};

    private SurfaceView surfaceView;
    private int viewW, viewH;

    /** Point of the game's 1280x720 picture under a touch. The picture is 16:9: centred with bars (fit 0), stretched (1) or cropped (2). */
    static float[] gamePoint(float x, float y, float w, float h, int fit) {
        float pw = w, ph = h;
        if (fit != 1 && Math.abs(w / h - 16f / 9f) > 0.03f) {
            boolean wide = w / h > 16f / 9f, cover = fit == 2;
            if (wide != cover) pw = h * 16f / 9f;
            else ph = w * 9f / 16f;
        }
        return new float[]{(x - (w - pw) / 2f) * 1280f / pw, (y - (h - ph) / 2f) * 720f / ph};
    }

    // External/display resolution (Tela, 1080p, 720p, 540p). Internal resolution scales the scene offscreen inside Vulkan.
    private void applyBufferSize() {
        if (surfaceView == null || viewW <= 0 || viewH <= 0) return;
        int m = outResMode();
        int tw = viewW, th = viewH;
        if (m == 1) { tw = 1920; th = 1080; }
        else if (m == 2) { tw = 1280; th = 720; }
        else if (m == 3) { tw = 960; th = 540; }
        if (m != 0 && viewW > viewH) {   // the system stretches this buffer over the whole view: give it the shape of the view
            if ((long) viewW * 9 >= (long) viewH * 16) tw = Math.round(th * (float) viewW / viewH) & ~1;
            else th = Math.round(tw * (float) viewH / viewW) & ~1;
        }
        if (viewH > viewW && tw > th) { int tmp = tw; tw = th; th = tmp; }
        surfaceView.getHolder().setFixedSize(Math.max(64, tw), Math.max(64, th));
    }

    // Image filters (same set as the Windows panel): level 0..3 each, FXAA 0/1. Saved under "f_<key>".
    private static final String[] FILTER_KEYS = {"sharpen", "scanlines", "crtmask", "vignette", "vivid", "aa"};

    private int filterLevel(String key) { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt("f_" + key, 0); }

    private String filterLabel(String key) {
        int level = filterLevel(key);
        int name = key.equals("sharpen") ? R.string.filter_sharpen : key.equals("scanlines") ? R.string.filter_scanlines
                : key.equals("crtmask") ? R.string.filter_crt : key.equals("vignette") ? R.string.filter_vignette
                : key.equals("vivid") ? R.string.filter_vivid : R.string.filter_fxaa;
        String value = key.equals("aa") ? getString(level != 0 ? R.string.level_on : R.string.level_off)
                : getString(level == 0 ? R.string.level_off : level == 1 ? R.string.level_low : level == 2 ? R.string.level_mid : R.string.level_high);
        return getString(name) + ": " + value;
    }

    private boolean trophyLock() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_TROPHY_LOCK, false); }

    private String trophyLockLabel() { return getString(trophyLock() ? R.string.trophy_lock_on : R.string.trophy_lock_off); }

    private int scalePct() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_SCALE, 100); }

    private int upscalerMode() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_UPSCALER, 1); }
    private int outResMode() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_OUTRES, 0); }
    private int fitMode() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_FIT, 0); }
    private int fpsCap() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_FPS_CAP, 0); }

    private int fpsMode() {
        android.content.SharedPreferences p = getSharedPreferences(PREFS, MODE_PRIVATE);
        if (p.contains(KEY_FPS_MODE)) return p.getInt(KEY_FPS_MODE, 0);
        return p.getBoolean(KEY_FPS, false) ? 1 : 0;
    }

    private boolean showFps() { return fpsMode() > 0; }

    private int fpsPos() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_FPS_POS, 0); }

    private int speedPct() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_SPEED, 100); }
    private boolean vsyncEnabled() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_VSYNC, true); }

    private boolean perfMode() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_PERF, true); }
    private String perfLabel() { return getString(perfMode() ? R.string.perf_on : R.string.perf_off); }
    private boolean earlyFlip() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_EARLY, true); }
    private boolean mouseEnabled() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_MOUSE, true); }
    // Skipped by default since 1.0.6: on some phones the opening video is black with sound. The key is new because the
    // old one was saved as "show" even when nobody chose it (syncSettingsFromCfg copies every line).
    private boolean skipMovies() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_SKIP_MOVIES, true); }
    private boolean gameTextPt() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_GAME_TEXT, true); }

    private boolean diagMode() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_DIAG, false); }
    private String diagLabel() { return getString(diagMode() ? R.string.diag_on : R.string.diag_off); }

    private String earlyLabel() { return getString(earlyFlip() ? R.string.early_on : R.string.early_off); }

    private String resolutionLabel() { return getString(R.string.internal_resolution, scalePct()); }

    private String upscalerLabel() {
        int m = upscalerMode();
        return getString(m == 1 ? R.string.upscaler_fsr : m == 2 ? R.string.upscaler_pp : R.string.upscaler_normal);
    }

    private String outResLabel() {
        int m = outResMode();
        String v = m == 1 ? "1080p" : m == 2 ? "720p" : m == 3 ? "540p" : getString(R.string.outres_screen);
        return getString(R.string.outres_fmt, v);
    }

    private String fitLabel() {
        int[] ids = {R.string.fit_0, R.string.fit_1, R.string.fit_2};
        return getString(R.string.fit_fmt, getString(ids[Math.max(0, Math.min(2, fitMode()))]));
    }

    private String fpsCapLabel() {
        int c = fpsCap();
        return getString(R.string.fpscap_fmt, c == 0 ? getString(R.string.fpscap_screen) : (c + " FPS"));
    }

    private String speedLabel() {
        int s = speedPct();
        return getString(R.string.speed_fmt, s == 150 ? "1.5x" : (s / 100) + "x");
    }

    private String vsyncLabel() { return getString(vsyncEnabled() ? R.string.vsync_on : R.string.vsync_off); }

    private String fpsLabel() {
        int m = fpsMode();
        return getString(m == 2 ? R.string.fps_mode_2 : m == 1 ? R.string.fps_mode_1 : R.string.fps_mode_0);
    }

    private String fpsPosLabel() {
        int[] ids = {R.string.fps_pos_0, R.string.fps_pos_1, R.string.fps_pos_2, R.string.fps_pos_3};
        return getString(R.string.fps_pos_fmt, getString(ids[Math.max(0, Math.min(3, fpsPos()))]));
    }

    private String mouseLabel() { return getString(mouseEnabled() ? R.string.mouse_on : R.string.mouse_off); }
    private String moviesLabel() { return getString(skipMovies() ? R.string.movies_skip : R.string.movies_show); }
    private String gameTextLabel() { return getString(gameTextPt() ? R.string.game_text_pt : R.string.game_text_orig); }

    // The core reads d2_android.cfg from external files dir (chdir base in d2_core_entry.cpp).
    private void writeSettings() {
        File dir = getExternalFilesDir(null);
        try (OutputStream out = new FileOutputStream(new File(dir, "d2_android.cfg"))) {
            StringBuilder text = new StringBuilder(
                    "scale=" + scalePct()
                    + "\nbufscale=" + scalePct()
                    + "\noutres=" + outResMode()
                    + "\nupscaler=" + upscalerMode()
                    + "\nfit=" + fitMode()
                    + "\nfpscap=" + fpsCap()
                    + "\nspeed=" + speedPct()
                    + "\nvsync=" + (vsyncEnabled() ? 1 : 0)
                    + "\nearlyflip=" + (earlyFlip() ? 1 : 0)
                    + "\nshowfps=" + fpsMode()
                    + "\nfpspos=" + fpsPos()
                    + "\ntrophylock=" + (trophyLock() ? 1 : 0)
                    + "\nperfmode=" + (perfMode() ? 1 : 0)
                    + "\nmouse=" + (mouseEnabled() ? 1 : 0)
                    + "\nskipmovies=" + (skipMovies() ? 1 : 0)
                    + "\ngametext=" + (gameTextPt() ? 1 : 0)
                    + "\ntcmode=" + tcMode()
                    + "\ntcsize=" + tcSize()
                    + "\ntcalpha=" + tcAlpha()
                    + "\ntchaptic=" + (tcHaptic() ? 1 : 0)
                    + "\ntclstick=" + (tcLeftStick() ? 1 : 0)
                    + "\ntcrstick=" + (tcRightStick() ? 1 : 0)
                    + "\ndiag=" + (diagMode() ? 1 : 0)
                    + "\nlang=" + (gameTextPt() ? "pt" : "en") + "\n");
            for (String key : FILTER_KEYS) text.append(key).append('=').append(filterLevel(key)).append('\n');
            out.write(text.toString().getBytes(StandardCharsets.UTF_8));
        } catch (java.io.IOException ignored) { }
    }

    /**
     * What the core needs to know before it starts and cannot find by itself. Goes straight to the process environment.
     * Versions up to 1.0.4 wrote an env.txt for this on every start: remove what is left of it.
     */
    private void passCoreEnvironment() {
        File old = new File(getExternalFilesDir(null), "env.txt");
        if (old.isFile()) old.delete();
        File trp = findTrophyFile(gameRoot(), 0);
        if (trp == null && trpExtra().isFile()) trp = trpExtra();
        try {
            if (trp != null && trp.isFile()) android.system.Os.setenv("D2_TROPHY_TRP", trp.getAbsolutePath(), true);
            else android.system.Os.unsetenv("D2_TROPHY_TRP");
            Intent launch = getIntent();
            String rlSession = launch != null ? launch.getStringExtra("RL_SESSION") : null;
            if (rlSession != null && !rlSession.isEmpty()) android.system.Os.setenv("RL_SESSION", rlSession, true);
            else android.system.Os.unsetenv("RL_SESSION");
            String rlMarker = launch != null ? launch.getStringExtra("RECOMPLAUNCHER") : null;
            if (rlMarker != null && !rlMarker.isEmpty()) android.system.Os.setenv("RECOMPLAUNCHER", rlMarker, true);
            else android.system.Os.unsetenv("RECOMPLAUNCHER");
        } catch (android.system.ErrnoException ignored) { }
    }

    private File logFile() { return new File(getExternalFilesDir(null), "d2core.log"); }

    private void showCore() {
        if (montagem != null && montagem.pronta()) {
            coreInfo.setText(getString(R.string.data_built) + "\n" + getString(R.string.game_folder, gameRoot().getAbsolutePath()));
        } else {
            File core = coreFile();
            String text = core.exists() ? getString(R.string.core_ready, String.valueOf(core.length() / (1024 * 1024)))
                    : getString(R.string.core_missing);
            coreInfo.setText(text + "\n" + getString(R.string.game_folder, gameRoot().getAbsolutePath()));
        }
        refreshLauncher();
    }

    private final java.util.Map<String, Button> sideTabs = new java.util.LinkedHashMap<>();

    private Button addSideTab(LinearLayout parent, String id, int labelRes) {
        Button b = chunkyButton(getString(labelRes), 0xFF252935, 0xFF171A22, 12f);
        b.setAllCaps(false);
        b.setGravity(android.view.Gravity.START | android.view.Gravity.CENTER_VERTICAL);
        b.setPadding(dp(11), dp(1), dp(11), dp(3));
        b.setOnClickListener(v -> {
            if (building || importing) return;
            activeTab = id;
            refreshLauncher();
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(29));
        lp.topMargin = dp(3);
        parent.addView(b, lp);
        sideTabs.put(id, b);
        return b;
    }

    private String appVersionName() {
        try { return getPackageManager().getPackageInfo(getPackageName(), 0).versionName; }
        catch (Exception ignored) { return "0.11.0"; }
    }

    private void onPrimaryAction() {
        if (coreStarted && panelView != null) {
            panelView.setVisibility(View.GONE);
            return;
        }
        if (building || importing) { activeTab = "dados"; refreshLauncher(); return; }
        File root = findGameRoot(gameRoot(), 3);
        boolean exeOk = montagem != null && montagem.hasExecutable(root);
        boolean readyPlay = (montagem != null && (montagem.pronta() || legacyReady(exeOk))) && root != null;
        if (readyPlay) { startCore(); return; }
        if (montagem != null && montagem.hasToolkitAsset() && montagem.hasGameData(root) && exeOk) {
            startBuild();
            return;
        }
        activeTab = "dados";
        refreshLauncher();
    }

    private void refreshLauncher() {
        if (contentPane == null || sideStatusTxt == null || sidePlayBtn == null) return;
        File root = findGameRoot(gameRoot(), 3);
        boolean gameOk = montagem != null && montagem.hasGameData(root);
        boolean exeOk = montagem != null && montagem.hasExecutable(root);
        boolean progOk = montagem != null && (montagem.pronta() || legacyReady(exeOk));

        if (building || importing) {
            sideStatusTxt.setText("●  " + getString(R.string.status_working));
            sideStatusTxt.setTextColor(0xFFF0C35E);
            sidePlayBtn.setEnabled(false);
        } else if (coreStarted) {
            sideStatusTxt.setText("●  " + getString(R.string.status_ready));
            sideStatusTxt.setTextColor(0xFF6CE59A);
            sidePlayBtn.setText(R.string.menu_resume);
            sidePlayBtn.setEnabled(true);
            setCandy(sidePlayBtn, 0xFFC83246, 0xFF7C1828);
        } else if (progOk && gameOk) {
            sideStatusTxt.setText("●  " + getString(R.string.status_ready));
            sideStatusTxt.setTextColor(0xFF6CE59A);
            sidePlayBtn.setText(R.string.nav_play);
            sidePlayBtn.setEnabled(true);
            setCandy(sidePlayBtn, 0xFFC83246, 0xFF7C1828);
        } else if (gameOk && exeOk && montagem.hasToolkitAsset()) {
            sideStatusTxt.setText("●  " + getString(R.string.status_need_build));
            sideStatusTxt.setTextColor(0xFFF0C35E);
            sidePlayBtn.setText(R.string.nav_build);
            sidePlayBtn.setEnabled(true);
            setCandy(sidePlayBtn, 0xFFC98B2B, 0xFF8C5B12);
        } else {
            sideStatusTxt.setText("●  " + getString(R.string.status_missing));
            sideStatusTxt.setTextColor(0xFFE06C75);
            sidePlayBtn.setText(R.string.nav_install);
            sidePlayBtn.setEnabled(true);
            setCandy(sidePlayBtn, 0xFF4F596E, 0xFF323947);
        }

        if (sideNewsBtn != null && novidades != null) {
            boolean hasNew = novidades.nova(Novidades.deviceLangKey()) != null;
            sideNewsBtn.setText(hasNew ? getString(R.string.nav_news) + "  •  " + getString(R.string.news_badge) : getString(R.string.nav_news));
        }

        for (java.util.Map.Entry<String, Button> e : sideTabs.entrySet()) {
            boolean sel = e.getKey().equals(activeTab) && !building && !importing;
            setCandy(e.getValue(), sel ? 0xFFA32638 : 0xFF222631, sel ? 0xFF5F1320 : 0xFF151821);
            e.getValue().setEnabled(!building && !importing);
        }

        contentPane.removeAllViews();
        buildProgBar = null; buildPctTxt = null; buildPhaseTxt = null; buildDetTxt = null;
        final boolean isHome = !building && "home".equals(activeTab);
        final boolean isTrophies = !building && "trofeus".equals(activeTab);
        if (contentScroll != null) {
            contentScroll.setVisibility(isHome ? View.GONE : View.VISIBLE);
            LinearLayout.LayoutParams slp = (LinearLayout.LayoutParams) contentScroll.getLayoutParams();
            if (slp != null) { slp.weight = isTrophies ? 0.86f : 0.56f; contentScroll.setLayoutParams(slp); }
        }
        if (artSpacer != null) {
            LinearLayout.LayoutParams alp = (LinearLayout.LayoutParams) artSpacer.getLayoutParams();
            if (alp != null) { alp.weight = isTrophies ? 0.14f : 0.44f; artSpacer.setLayoutParams(alp); }
        }
        if (trophyStrip != null) {
            trophyStrip.setVisibility(isHome && trophyStrip.getChildCount() > 0 ? View.VISIBLE : View.GONE);
        }
        if (editionBadgeTxt != null) {
            editionBadgeTxt.setVisibility(isTrophies ? View.GONE : View.VISIBLE);
        }
        if (building) {
            renderBuildProgress();
        } else if ("home".equals(activeTab)) {
            refreshHomeTrophyStrip();
        } else if ("trofeus".equals(activeTab)) {
            renderTrophiesTab();
        } else if ("opcoes".equals(activeTab)) {
            renderOptionsTab();
        } else if ("saves".equals(activeTab)) {
            renderSavesTab();
        } else if ("dados".equals(activeTab)) {
            renderDataTab(root, gameOk, exeOk, progOk);
        } else if ("novidades".equals(activeTab)) {
            renderNewsTab();
        } else {
            renderAboutTab();
        }
    }

    private TextView paneTitle(String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(0xFFF2F4F8);
        t.setTextSize(20);
        t.setTypeface(null, android.graphics.Typeface.BOLD);
        t.setShadowLayer(dp(2), 0, dp(1), 0xFF000000);
        t.setPadding(0, 0, 0, dp(6));
        contentPane.addView(t);
        View rule = new View(this);
        rule.setBackground(new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{0xFFD9A648, 0xFF6C7484, 0x003E4554}));
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(1.5f));
        rlp.bottomMargin = dp(10);
        contentPane.addView(rule, rlp);
        return t;
    }

    private TextView paneNote(String text) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(0xFF9EA6B5);
        t.setTextSize(12.5f);
        t.setPadding(0, dp(4), 0, dp(8));
        t.setLineSpacing(0, 1.15f);
        contentPane.addView(t);
        return t;
    }

    private void paneRow(String left, String right, int rightColor) {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setPadding(dp(4), dp(5), dp(4), dp(5));
        TextView a = new TextView(this);
        a.setText(left); a.setTextColor(0xFFE2E6EE); a.setTextSize(14);
        TextView b = new TextView(this);
        b.setText(right); b.setTextColor(rightColor); b.setTextSize(14); b.setTypeface(null, android.graphics.Typeface.BOLD);
        l.addView(a, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        l.addView(b);
        contentPane.addView(l);
    }

    private Button paneBtn(String text, int top, int bot) {
        Button b = chunkyButton(text, top, bot, 12.5f);
        b.setAllCaps(false);
        b.setGravity(android.view.Gravity.START | android.view.Gravity.CENTER_VERTICAL);
        b.setPadding(dp(12), dp(6), dp(12), dp(8));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(40));
        lp.topMargin = dp(5);
        contentPane.addView(b, lp);
        return b;
    }

    private void updateBuildViews() {
        if (buildProgBar == null) { refreshLauncher(); return; }
        int pct100 = Math.max(0, Math.min(100, buildPct / 10));
        buildProgBar.setIndeterminate(buildPct <= 0);
        buildProgBar.setProgress(buildPct);
        if (buildPctTxt != null) buildPctTxt.setText(getString(R.string.building_pct, pct100));
        if (buildPhaseTxt != null) buildPhaseTxt.setText(phaseTextRes());
        if (buildDetTxt != null && buildDetail != null) buildDetTxt.setText(buildDetail);
    }

    private int phaseTextRes() {
        return "ferramentas".equals(buildPhase) ? R.string.phase_ferramentas
                : "traducao".equals(buildPhase) ? R.string.phase_traducao
                : "conversao".equals(buildPhase) ? R.string.phase_conversao
                : "compilacao".equals(buildPhase) ? R.string.phase_compilacao
                : "ligacao".equals(buildPhase) ? R.string.phase_ligacao
                : "pronto".equals(buildPhase) ? R.string.phase_pronto
                : R.string.phase_firmware;
    }

    private void renderBuildProgress() {
        paneTitle(getString(R.string.nav_build));
        int pct100 = Math.max(0, Math.min(100, buildPct / 10));
        buildPctTxt = new TextView(this);
        buildPctTxt.setText(getString(R.string.building_pct, pct100));
        buildPctTxt.setTextColor(0xFFF5F0FF);
        buildPctTxt.setTextSize(17);
        buildPctTxt.setTypeface(null, android.graphics.Typeface.BOLD);
        buildPctTxt.setPadding(0, dp(16), 0, dp(8));
        contentPane.addView(buildPctTxt);

        buildProgBar = new android.widget.ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        buildProgBar.setMax(1000);
        buildProgBar.setIndeterminate(buildPct <= 0);
        buildProgBar.setProgress(buildPct);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(14));
        blp.bottomMargin = dp(10);
        contentPane.addView(buildProgBar, blp);

        buildPhaseTxt = paneNote(getString(phaseTextRes()));
        buildDetTxt = new TextView(this);
        buildDetTxt.setText(buildDetail != null ? buildDetail : "");
        buildDetTxt.setTextColor(0xFF8BE9FD);
        buildDetTxt.setTextSize(12);
        buildDetTxt.setTypeface(android.graphics.Typeface.MONOSPACE);
        buildDetTxt.setPadding(0, 0, 0, dp(12));
        contentPane.addView(buildDetTxt);

        paneNote(getString(R.string.build_note));
        Button cancel = chunkyButton(getString(R.string.cancel), 0xFFB3261E, 0xFF7D1610, 14);
        cancel.setOnClickListener(v -> { if (montagem != null) montagem.cancel(); });
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(dp(180), dp(44));
        clp.topMargin = dp(10);
        contentPane.addView(cancel, clp);
    }

    private static int trophyGradeColor(String grade) {
        if ("P".equals(grade)) return 0xFFD9E6F5;
        if ("G".equals(grade)) return 0xFFF0C35E;
        if ("S".equals(grade)) return 0xFFBFC8D6;
        return 0xFFCD8F5A;
    }

    private static int trophyGradeRank(String grade) {
        if ("P".equals(grade)) return 0;
        if ("G".equals(grade)) return 1;
        if ("S".equals(grade)) return 2;
        return 3;
    }

    private String trophyGradeName(String grade) {
        if ("P".equals(grade)) return "P";
        if ("G".equals(grade)) return "G";
        if ("S".equals(grade)) return "S";
        return "B";
    }

    private static int trophyPct(TrophyInfo ti, java.util.Map<Integer, Long> earned, java.util.List<Integer> ids) {
        int totalPts = 0, gotPts = 0;
        for (int id : ids) {
            String g = ti.peek(id).grade;
            int pts = "G".equals(g) ? 90 : "S".equals(g) ? 30 : "P".equals(g) ? 0 : 15;
            totalPts += pts;
            if (earned.containsKey(id)) gotPts += pts;
        }
        if (totalPts <= 0) return ids.isEmpty() ? 0 : (earned.size() * 100 / ids.size());
        return Math.min(100, (int) Math.round(gotPts * 100.0 / totalPts));
    }

    private static void applyTrophyIconTint(android.widget.ImageView iv, boolean earned) {
        if (earned) {
            iv.clearColorFilter();
            iv.setAlpha(1f);
        } else {
            android.graphics.ColorMatrix cm = new android.graphics.ColorMatrix();
            cm.setSaturation(0f);
            iv.setColorFilter(new android.graphics.ColorMatrixColorFilter(cm));
            iv.setAlpha(0.55f);
        }
    }

    private void refreshHomeTrophyStrip() {
        final File base = getExternalFilesDir(null);
        if (base == null || trophyStrip == null) return;
        final File trophiesDir = new File(base, "gamedata/trophies");
        new Thread(() -> {
            try {
                TrophyInfo.language = appLang();
                boolean ok;
                synchronized (galleryTrophy) {
                    ok = galleryTrophy.load(gameRoot(base), trpExtra());
                }
                final java.util.Map<Integer, Long> earned = TrophyInfo.readEarned(trophiesDir);
                final java.util.List<Integer> ids;
                final java.util.List<android.graphics.Bitmap> icons = new java.util.ArrayList<>();
                final java.util.List<Boolean> iconEarned = new java.util.ArrayList<>();
                final int pct;
                synchronized (galleryTrophy) {
                    ids = ok ? galleryTrophy.ids() : java.util.Collections.emptyList();
                    // Prefer earned icons first, then fill up to 5 from the start of the list.
                    java.util.List<Integer> pick = new java.util.ArrayList<>();
                    for (int id : ids) if (earned.containsKey(id) && pick.size() < 5) pick.add(id);
                    for (int id : ids) if (!pick.contains(id) && pick.size() < 5) pick.add(id);
                    for (int id : pick) {
                        TrophyInfo.Entry e = galleryTrophy.get(id);
                        if (e != null && e.icon != null) {
                            icons.add(e.icon);
                            iconEarned.add(earned.containsKey(id));
                        }
                    }
                    pct = trophyPct(galleryTrophy, earned, ids);
                }
                if (ids.isEmpty()) return;
                runOnUiThread(() -> {
                    if (trophyStrip == null) return;
                    trophyStrip.removeAllViews();
                    for (int i = 0; i < icons.size(); i++) {
                        android.widget.ImageView iv = new android.widget.ImageView(MainActivity.this);
                        iv.setImageBitmap(icons.get(i));
                        iv.setScaleType(android.widget.ImageView.ScaleType.CENTER_CROP);
                        boolean got = iconEarned.get(i);
                        applyTrophyIconTint(iv, got);
                        iv.setBackground(glass(0xFF141722, got ? 0xFFF0C35E : 0xFF4F5769, 4));
                        iv.setPadding(dp(1), dp(1), dp(1), dp(1));
                        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(dp(30), dp(30));
                        ilp.rightMargin = dp(4);
                        trophyStrip.addView(iv, ilp);
                    }
                    TextView txt = new TextView(MainActivity.this);
                    txt.setText(earned.size() + "/" + ids.size() + "  •  " + pct + "%");
                    txt.setTextColor(0xFFF0C35E);
                    txt.setTextSize(12f);
                    txt.setTypeface(null, android.graphics.Typeface.BOLD);
                    txt.setPadding(dp(4), 0, 0, 0);
                    trophyStrip.addView(txt);
                    trophyStrip.setVisibility(!building && "home".equals(activeTab) ? View.VISIBLE : View.GONE);
                });
            } catch (Throwable ignored) { }
        }, "d2-home-trophies").start();
    }

    private Button trophyChip(String label, boolean active, Runnable onClick) {
        Button b = chunkyButton(label, active ? 0xFFA32638 : 0xFF232732, active ? 0xFF5F1320 : 0xFF151821, 10.5f);
        b.setAllCaps(false);
        b.setPadding(dp(6), dp(2), dp(6), dp(4));
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setOnClickListener(v -> onClick.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, dp(28));
        lp.rightMargin = dp(4);
        b.setLayoutParams(lp);
        return b;
    }

    private void showTrophyDetailDialog(int id, TrophyInfo.Entry e, boolean earned, long ts) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(18), dp(20), dp(18));
        root.setBackground(launcherPanel());

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        android.widget.ImageView iv = new android.widget.ImageView(this);
        if (e.icon != null) iv.setImageBitmap(e.icon);
        iv.setScaleType(android.widget.ImageView.ScaleType.CENTER_CROP);
        applyTrophyIconTint(iv, earned);
        int gCol = trophyGradeColor(e.grade);
        iv.setBackground(glass(0xFF12151E, gCol, 8));
        iv.setPadding(dp(2), dp(2), dp(2), dp(2));
        head.addView(iv, new LinearLayout.LayoutParams(dp(72), dp(72)));

        LinearLayout meta = new LinearLayout(this);
        meta.setOrientation(LinearLayout.VERTICAL);
        meta.setPadding(dp(14), 0, 0, 0);
        TextView title = new TextView(this);
        title.setText(!e.name.isEmpty() ? e.name : getString(R.string.trophy_fallback_name, id));
        title.setTextColor(earned ? 0xFFF0C35E : 0xFFF2F4F8);
        title.setTextSize(17);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        meta.addView(title);

        String gradeLabel = "P".equals(e.grade) ? "PLATINUM" : "G".equals(e.grade) ? "GOLD" : "S".equals(e.grade) ? "SILVER" : "BRONZE";
        TextView badge = new TextView(this);
        String st = earned ? getString(R.string.trophy_earned_badge) : getString(R.string.trophy_locked_badge);
        if (earned && ts > 0) {
            st += "  •  " + new java.text.SimpleDateFormat("dd/MM/yyyy HH:mm", java.util.Locale.getDefault())
                    .format(new java.util.Date(ts * 1000L));
        }
        badge.setText("◆ " + gradeLabel + "   •   " + st);
        badge.setTextColor(gCol);
        badge.setTextSize(12);
        badge.setTypeface(null, android.graphics.Typeface.BOLD);
        badge.setPadding(0, dp(4), 0, 0);
        meta.addView(badge);
        head.addView(meta, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(head);

        if (!e.detail.isEmpty()) {
            TextView desc = new TextView(this);
            desc.setText(e.detail);
            desc.setTextColor(0xFFDCE1EC);
            desc.setTextSize(13.5f);
            desc.setLineSpacing(0, 1.2f);
            desc.setPadding(0, dp(12), 0, dp(6));
            root.addView(desc);
        }

        final android.app.Dialog dialog = glassDialog(root);
        Button close = glassButton(getString(android.R.string.ok), true, 0xFFD9A648);
        close.setOnClickListener(v -> dialog.dismiss());
        addRow(root, close);
        dialog.show();
        android.view.Window w = dialog.getWindow();
        if (w != null) w.setLayout(Math.min(dp(460), getResources().getDisplayMetrics().widthPixels - dp(40)),
                android.view.WindowManager.LayoutParams.WRAP_CONTENT);
    }

    private static File findTrophyFile(File dir, int depth) {
        if (dir == null || depth > 5) return null;
        File[] list = dir.listFiles();
        if (list == null) return null;
        for (File c : list) if (c.isFile() && c.getName().equalsIgnoreCase("TROPHY.TRP")) return c;
        for (File c : list) {
            if (!c.isDirectory() || c.getName().equalsIgnoreCase("USRDIR")) continue;
            File r = findTrophyFile(c, depth + 1);
            if (r != null) return r;
        }
        return null;
    }

    private void renderTrophiesTab() {
        paneTitle(getString(R.string.nav_trophies));
        populateTrophyGallery(contentPane, this::renderTrophiesTab, () -> "trofeus".equals(activeTab));
    }

    private void populateTrophyGallery(final LinearLayout host, final Runnable onReload, final java.util.function.BooleanSupplier stillActive) {
        final int gen = ++trophyLoadGen;
        final File base = getExternalFilesDir(null);
        final File trophiesDir = base == null ? null : new File(base, "gamedata/trophies");
        final LinearLayout listHost = new LinearLayout(this);
        listHost.setOrientation(LinearLayout.VERTICAL);

        final TextView loadingNote = new TextView(this);
        loadingNote.setText(R.string.status_working);
        loadingNote.setTextColor(0xFF9EA6B5);
        loadingNote.setTextSize(12.5f);
        loadingNote.setPadding(0, dp(4), 0, dp(8));
        host.addView(loadingNote);
        host.addView(listHost);

        new Thread(() -> {
            TrophyInfo.language = appLang();
            final boolean ok;
            final java.util.List<Integer> allIds;
            final java.util.Map<Integer, Long> earned = TrophyInfo.readEarned(trophiesDir);
            final java.util.Map<Integer, TrophyInfo.Entry> snapshot = new java.util.HashMap<>();
            synchronized (galleryTrophy) {
                ok = base != null && galleryTrophy.load(gameRoot(base), trpExtra());
                allIds = ok ? galleryTrophy.ids() : new java.util.ArrayList<>();
                if (!ok) for (int i = 0; i < 74; i++) allIds.add(i);
                for (int id : allIds) {
                    TrophyInfo.Entry src = galleryTrophy.peek(id);
                    TrophyInfo.Entry copy = new TrophyInfo.Entry();
                    copy.id = id;
                    copy.name = src.name;
                    copy.detail = src.detail;
                    copy.grade = src.grade.isEmpty() ? (id == 0 ? "P" : "B") : src.grade;
                    copy.group = src.group;
                    copy.platinum = src.platinum;
                    copy.hidden = src.hidden;
                    copy.icon = src.icon;
                    snapshot.put(id, copy);
                }
            }
            final java.util.List<Integer> needed = new java.util.ArrayList<>();
            for (int id : allIds) {
                TrophyInfo.Entry e = snapshot.get(id);
                if (e != null && (e.platinum == 0 || (e.group == 0 && !"P".equals(e.grade)))) needed.add(id);
            }
            final int[] gTot = new int[4], gGot = new int[4];
            int needGot = 0;
            for (int id : allIds) {
                TrophyInfo.Entry e = snapshot.get(id);
                int r = trophyGradeRank(e != null ? e.grade : "B");
                gTot[r]++;
                if (earned.containsKey(id)) gGot[r]++;
            }
            for (int id : needed) if (earned.containsKey(id)) needGot++;
            final int pct;
            synchronized (galleryTrophy) { pct = trophyPct(galleryTrophy, earned, needed.isEmpty() ? allIds : needed); }
            final int needGotFinal = needGot;

            runOnUiThread(() -> {
                if (gen != trophyLoadGen || !stillActive.getAsBoolean()) return;
                host.removeView(loadingNote);
                listHost.removeAllViews();

                // ---- Summary Card ----
                LinearLayout sumCard = new LinearLayout(MainActivity.this);
                sumCard.setOrientation(LinearLayout.VERTICAL);
                sumCard.setPadding(dp(12), dp(10), dp(12), dp(10));
                sumCard.setBackground(glass(0xCC161A25, 0xFF7D8696, 8));

                LinearLayout topRow = new LinearLayout(MainActivity.this);
                topRow.setOrientation(LinearLayout.HORIZONTAL);
                topRow.setGravity(Gravity.CENTER_VERTICAL);
                TextView platTxt = new TextView(MainActivity.this);
                platTxt.setText(getString(R.string.trophy_gallery_plat, needGotFinal, needed.isEmpty() ? allIds.size() : needed.size()));
                platTxt.setTextColor(0xFFF2F4F8);
                platTxt.setTextSize(13.5f);
                platTxt.setTypeface(null, android.graphics.Typeface.BOLD);
                TextView pctTxt = new TextView(MainActivity.this);
                pctTxt.setText(pct + "%");
                pctTxt.setTextColor(0xFFF0C35E);
                pctTxt.setTextSize(16f);
                pctTxt.setTypeface(null, android.graphics.Typeface.BOLD);
                topRow.addView(platTxt, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
                topRow.addView(pctTxt);
                sumCard.addView(topRow);

                // Sleek gold progress bar
                FrameLayout barTrack = new FrameLayout(MainActivity.this);
                barTrack.setBackground(glass(0xFF0A0C12, 0xFF3E4554, 4));
                View barFill = new View(MainActivity.this);
                barFill.setBackground(new android.graphics.drawable.GradientDrawable(
                        android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT,
                        new int[]{0xFFC83246, 0xFFD9A648, 0xFFF5D47A}));
                LinearLayout.LayoutParams btlp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(8));
                btlp.topMargin = dp(6);
                btlp.bottomMargin = dp(8);
                barTrack.addView(barFill, new FrameLayout.LayoutParams(0, FrameLayout.LayoutParams.MATCH_PARENT));
                barTrack.post(() -> {
                    int w = barTrack.getWidth();
                    if (w > 0) {
                        android.view.ViewGroup.LayoutParams flp = barFill.getLayoutParams();
                        flp.width = Math.max(pct > 0 ? dp(6) : 0, Math.round(w * pct / 100f));
                        barFill.setLayoutParams(flp);
                    }
                });
                sumCard.addView(barTrack, btlp);

                LinearLayout gradeRow = new LinearLayout(MainActivity.this);
                gradeRow.setOrientation(LinearLayout.HORIZONTAL);
                gradeRow.setGravity(Gravity.CENTER_VERTICAL);
                String[] gCodes = {"P", "G", "S", "B"};
                for (int i = 0; i < 4; i++) {
                    TextView gv = new TextView(MainActivity.this);
                    gv.setText("◆ " + gCodes[i] + " " + gGot[i] + "/" + gTot[i]);
                    gv.setTextColor(trophyGradeColor(gCodes[i]));
                    gv.setTextSize(12f);
                    gv.setTypeface(null, android.graphics.Typeface.BOLD);
                    gv.setPadding(0, 0, dp(12), 0);
                    gradeRow.addView(gv);
                }
                TextView totTxt = new TextView(MainActivity.this);
                totTxt.setText(getString(R.string.trophy_gallery_total, earned.size(), allIds.size()));
                totTxt.setTextColor(0xFFB5BDCB);
                totTxt.setTextSize(11.5f);
                totTxt.setGravity(Gravity.END);
                gradeRow.addView(totTxt, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
                sumCard.addView(gradeRow);
                LinearLayout.LayoutParams scLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                scLp.bottomMargin = dp(8);
                listHost.addView(sumCard, scLp);

                if (!ok) {
                    TextView miss = new TextView(MainActivity.this);
                    miss.setText(R.string.trophy_icons_missing);
                    miss.setTextColor(0xFFF0C35E);
                    miss.setTextSize(12f);
                    miss.setPadding(dp(2), 0, dp(2), dp(6));
                    listHost.addView(miss);
                }

                // ---- Filter & Sort Bar ----
                android.widget.HorizontalScrollView chipScroll = new android.widget.HorizontalScrollView(MainActivity.this);
                chipScroll.setHorizontalScrollBarEnabled(false);
                LinearLayout chipRow = new LinearLayout(MainActivity.this);
                chipRow.setOrientation(LinearLayout.HORIZONTAL);
                chipRow.addView(trophyChip(getString(R.string.trophy_filter_all), trophyFilter == 0, () -> { trophyFilter = 0; onReload.run(); }));
                chipRow.addView(trophyChip(getString(R.string.trophy_filter_earned), trophyFilter == 1, () -> { trophyFilter = 1; onReload.run(); }));
                chipRow.addView(trophyChip(getString(R.string.trophy_filter_missing), trophyFilter == 2, () -> { trophyFilter = 2; onReload.run(); }));
                View sep = new View(MainActivity.this);
                sep.setBackgroundColor(0xFF454D5E);
                LinearLayout.LayoutParams sepLp = new LinearLayout.LayoutParams(dp(1), dp(18));
                sepLp.leftMargin = dp(2); sepLp.rightMargin = dp(6); sepLp.gravity = Gravity.CENTER_VERTICAL;
                chipRow.addView(sep, sepLp);
                chipRow.addView(trophyChip(getString(R.string.trophy_sort_order), trophySort == 0, () -> { trophySort = 0; onReload.run(); }));
                chipRow.addView(trophyChip(getString(R.string.trophy_sort_grade), trophySort == 1, () -> { trophySort = 1; onReload.run(); }));
                chipRow.addView(trophyChip(getString(R.string.trophy_sort_date), trophySort == 2, () -> { trophySort = 2; onReload.run(); }));
                chipScroll.addView(chipRow);
                LinearLayout.LayoutParams cslp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                cslp.bottomMargin = dp(8);
                listHost.addView(chipScroll, cslp);

                // ---- Build sorted/filtered groups ----
                java.util.List<Integer> filtered = new java.util.ArrayList<>();
                for (int id : allIds) {
                    boolean got = earned.containsKey(id);
                    if (trophyFilter == 1 && !got) continue;
                    if (trophyFilter == 2 && got) continue;
                    filtered.add(id);
                }
                if (filtered.isEmpty()) {
                    TextView emp = new TextView(MainActivity.this);
                    emp.setText(R.string.trophy_empty);
                    emp.setTextColor(0xFF9EA6B5);
                    emp.setTextSize(13f);
                    emp.setPadding(dp(4), dp(10), dp(4), dp(10));
                    listHost.addView(emp);
                    return;
                }

                java.util.Map<Integer, android.widget.ImageView> iconViews = new java.util.HashMap<>();
                java.util.List<Integer> groupsOrder = new java.util.ArrayList<>();
                if (trophySort == 0) {
                    for (int id : filtered) {
                        int g = snapshot.get(id).group;
                        if (!groupsOrder.contains(g)) groupsOrder.add(g);
                    }
                    java.util.Collections.sort(groupsOrder);
                } else {
                    groupsOrder.add(-1);
                }

                java.text.SimpleDateFormat df = new java.text.SimpleDateFormat("dd/MM/yy HH:mm", java.util.Locale.getDefault());
                for (int g : groupsOrder) {
                    java.util.List<Integer> rows = new java.util.ArrayList<>();
                    int gMembers = 0, gEarned = 0;
                    if (g >= 0) {
                        for (int id : allIds) if (snapshot.get(id).group == g) { gMembers++; if (earned.containsKey(id)) gEarned++; }
                        for (int id : filtered) if (snapshot.get(id).group == g) rows.add(id);
                    } else {
                        rows.addAll(filtered);
                    }
                    if (trophySort == 1) {
                        java.util.Collections.sort(rows, (a, b) -> {
                            int cmp = Integer.compare(trophyGradeRank(snapshot.get(a).grade), trophyGradeRank(snapshot.get(b).grade));
                            return cmp != 0 ? cmp : Integer.compare(a, b);
                        });
                    } else if (trophySort == 2) {
                        java.util.Collections.sort(rows, (a, b) -> {
                            long ta = earned.containsKey(a) ? earned.get(a) : -1L;
                            long tb = earned.containsKey(b) ? earned.get(b) : -1L;
                            int cmp = Long.compare(tb, ta);
                            return cmp != 0 ? cmp : Integer.compare(a, b);
                        });
                    }
                    if (g >= 0) {
                        LinearLayout gh = new LinearLayout(MainActivity.this);
                        gh.setOrientation(LinearLayout.HORIZONTAL);
                        gh.setPadding(dp(2), dp(8), dp(2), dp(4));
                        TextView gn = new TextView(MainActivity.this);
                        String rawG = g == 0 ? getString(R.string.trophy_group_main) : galleryTrophy.groupName(g);
                        gn.setText(rawG.isEmpty() ? getString(R.string.trophy_group_dlc, g) : rawG);
                        gn.setTextColor(0xFFF0C35E);
                        gn.setTextSize(13f);
                        gn.setTypeface(null, android.graphics.Typeface.BOLD);
                        TextView gc = new TextView(MainActivity.this);
                        gc.setText(gEarned + "/" + gMembers);
                        gc.setTextColor(0xFFB5BDCB);
                        gc.setTextSize(12f);
                        gh.addView(gn, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
                        gh.addView(gc);
                        listHost.addView(gh);
                    }

                    for (int id : rows) {
                        final TrophyInfo.Entry e = snapshot.get(id);
                        final boolean got = earned.containsKey(id);
                        final long ts = got && earned.get(id) != null ? earned.get(id) : 0L;
                        final boolean isMasked = e.hidden && !got && !revealedHidden.contains(id);
                        final int gCol = trophyGradeColor(e.grade);

                        LinearLayout row = new LinearLayout(MainActivity.this);
                        row.setOrientation(LinearLayout.HORIZONTAL);
                        row.setGravity(Gravity.CENTER_VERTICAL);
                        row.setPadding(dp(8), dp(7), dp(10), dp(7));
                        row.setBackground(glass(got ? 0xDD1A1D28 : 0xB811141C, got ? gCol : 0xFF3A4150, 7));

                        android.widget.ImageView iv = new android.widget.ImageView(MainActivity.this);
                        iv.setScaleType(android.widget.ImageView.ScaleType.CENTER_CROP);
                        iv.setBackground(glass(0xFF0E1016, got ? gCol : 0xFF454D5E, 5));
                        iv.setPadding(dp(1), dp(1), dp(1), dp(1));
                        if (e.icon != null) iv.setImageBitmap(e.icon);
                        applyTrophyIconTint(iv, got);
                        iconViews.put(id, iv);
                        row.addView(iv, new LinearLayout.LayoutParams(dp(46), dp(46)));

                        LinearLayout mid = new LinearLayout(MainActivity.this);
                        mid.setOrientation(LinearLayout.VERTICAL);
                        mid.setPadding(dp(10), 0, dp(8), 0);
                        TextView nameTxt = new TextView(MainActivity.this);
                        nameTxt.setText(isMasked ? getString(R.string.trophy_hidden)
                                : (!e.name.isEmpty() ? e.name : getString(R.string.trophy_fallback_name, id)));
                        nameTxt.setTextColor(got ? 0xFFF0C35E : isMasked ? 0xFF8E96A8 : 0xFFE6E9F0);
                        nameTxt.setTextSize(13f);
                        nameTxt.setTypeface(null, android.graphics.Typeface.BOLD);
                        mid.addView(nameTxt);
                        if (!isMasked && !e.detail.isEmpty()) {
                            TextView desc = new TextView(MainActivity.this);
                            desc.setText(e.detail);
                            desc.setTextColor(0xFFA5ADBC);
                            desc.setTextSize(11.5f);
                            desc.setMaxLines(2);
                            desc.setEllipsize(android.text.TextUtils.TruncateAt.END);
                            mid.addView(desc);
                        }
                        row.addView(mid, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));

                        LinearLayout right = new LinearLayout(MainActivity.this);
                        right.setOrientation(LinearLayout.VERTICAL);
                        right.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
                        TextView gradeBadge = new TextView(MainActivity.this);
                        gradeBadge.setText("◆ " + trophyGradeName(e.grade));
                        gradeBadge.setTextColor(gCol);
                        gradeBadge.setTextSize(11.5f);
                        gradeBadge.setTypeface(null, android.graphics.Typeface.BOLD);
                        right.addView(gradeBadge);
                        if (got) {
                            TextView dateTxt = new TextView(MainActivity.this);
                            dateTxt.setText(ts > 0 ? df.format(new java.util.Date(ts * 1000L)) : getString(R.string.trophy_earned_badge));
                            dateTxt.setTextColor(0xFF8DE0A7);
                            dateTxt.setTextSize(10f);
                            right.addView(dateTxt);
                        }
                        row.addView(right);

                        row.setOnClickListener(v -> {
                            if (isMasked) {
                                revealedHidden.add(id);
                                onReload.run();
                            } else {
                                TrophyInfo.Entry full;
                                synchronized (galleryTrophy) { full = galleryTrophy.get(id); }
                                showTrophyDetailDialog(id, full, got, ts);
                            }
                        });

                        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                        rlp.bottomMargin = dp(5);
                        listHost.addView(row, rlp);
                    }
                }

                // Decode missing PNG icons smoothly in the background.
                if (ok) {
                    final java.util.List<Integer> toDecode = new java.util.ArrayList<>();
                    for (int id : filtered) if (snapshot.get(id).icon == null) toDecode.add(id);
                    if (!toDecode.isEmpty()) {
                        new Thread(() -> {
                            for (int id : toDecode) {
                                if (gen != trophyLoadGen) return;
                                final android.graphics.Bitmap bmp;
                                synchronized (galleryTrophy) {
                                    TrophyInfo.Entry e = galleryTrophy.get(id);
                                    bmp = e != null ? e.icon : null;
                                }
                                if (bmp == null) continue;
                                final android.widget.ImageView target = iconViews.get(id);
                                if (target != null) {
                                    runOnUiThread(() -> {
                                        if (gen == trophyLoadGen) target.setImageBitmap(bmp);
                                    });
                                }
                            }
                        }, "d2-trophy-icons").start();
                    }
                }
            });
        }, "d2-trophy-list").start();
    }

    private void renderOptionsTab() {
        paneTitle(getString(R.string.nav_options));
        final Button res = paneBtn(resolutionLabel(), 0xFF262B36, 0xFF181B23);
        res.setOnClickListener(v -> {
            int next = 0;
            for (int i = 0; i < SCALES.length; i++) if (SCALES[i] == scalePct()) next = (i + 1) % SCALES.length;
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_SCALE, SCALES[next]).apply();
            res.setText(resolutionLabel()); applyBufferSize(); writeSettings();
        });
        final Button outR = paneBtn(outResLabel(), 0xFF262B36, 0xFF181B23);
        outR.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_OUTRES, (outResMode() + 1) % 4).apply();
            outR.setText(outResLabel()); applyBufferSize(); writeSettings();
        });
        final Button ups = paneBtn(upscalerLabel(), 0xFF262B36, 0xFF181B23);
        ups.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_UPSCALER, (upscalerMode() + 1) % 3).apply();
            ups.setText(upscalerLabel()); applyBufferSize(); writeSettings();
        });
        final Button fit = paneBtn(fitLabel(), 0xFF262B36, 0xFF181B23);
        fit.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FIT, (fitMode() + 1) % 3).apply();
            fit.setText(fitLabel()); writeSettings();
        });
        final Button fcap = paneBtn(fpsCapLabel(), 0xFF262B36, 0xFF181B23);
        fcap.setOnClickListener(v -> {
            int next = 0;
            for (int i = 0; i < FPS_CAPS.length; i++) if (FPS_CAPS[i] == fpsCap()) next = (i + 1) % FPS_CAPS.length;
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FPS_CAP, FPS_CAPS[next]).apply();
            fcap.setText(fpsCapLabel()); writeSettings();
        });
        final Button spd = paneBtn(speedLabel(), 0xFF262B36, 0xFF181B23);
        spd.setOnClickListener(v -> {
            int next = 0;
            for (int i = 0; i < SPEEDS.length; i++) if (SPEEDS[i] == speedPct()) next = (i + 1) % SPEEDS.length;
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_SPEED, SPEEDS[next]).apply();
            spd.setText(speedLabel()); writeSettings();
        });
        final Button vsy = paneBtn(vsyncLabel(), 0xFF262B36, 0xFF181B23);
        vsy.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_VSYNC, !vsyncEnabled()).apply();
            vsy.setText(vsyncLabel()); writeSettings();
        });
        final Button fps = paneBtn(fpsLabel(), 0xFF262B36, 0xFF181B23);
        fps.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FPS_MODE, (fpsMode() + 1) % 3).apply();
            fps.setText(fpsLabel()); writeSettings();
        });
        final Button fpsP = paneBtn(fpsPosLabel(), 0xFF262B36, 0xFF181B23);
        fpsP.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FPS_POS, (fpsPos() + 1) % 4).apply();
            fpsP.setText(fpsPosLabel()); writeSettings();
        });
        final Button early = paneBtn(earlyLabel(), 0xFF262B36, 0xFF181B23);
        early.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_EARLY, !earlyFlip()).apply();
            early.setText(earlyLabel()); writeSettings();
        });
        final Button perf = paneBtn(perfLabel(), 0xFF262B36, 0xFF181B23);
        perf.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_PERF, !perfMode()).apply();
            perf.setText(perfLabel()); writeSettings();
        });
        final Button diag = paneBtn(diagLabel(), 0xFF262B36, 0xFF181B23);
        diag.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_DIAG, !diagMode()).apply();
            diag.setText(diagLabel()); writeSettings();
        });
        paneNote(getString(R.string.diag_note));
        final Button mouse = paneBtn(mouseLabel(), 0xFF262B36, 0xFF181B23);
        mouse.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_MOUSE, !mouseEnabled()).apply();
            mouse.setText(mouseLabel()); writeSettings();
        });
        final Button movies = paneBtn(moviesLabel(), 0xFF262B36, 0xFF181B23);
        movies.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_SKIP_MOVIES, !skipMovies()).apply();
            movies.setText(moviesLabel()); writeSettings();
        });
        final Button gtext = paneBtn(gameTextLabel(), 0xFF262B36, 0xFF181B23);
        gtext.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_GAME_TEXT, !gameTextPt()).apply();
            gtext.setText(gameTextLabel()); writeSettings();
            if (coreStarted) toast(getString(R.string.game_text_restart));
        });
        final Button lang = paneBtn(langLabel(), 0xFF262B36, 0xFF181B23);
        lang.setOnClickListener(v -> cycleLanguage());
        final Button adv = paneBtn(getString(R.string.home_settings), 0xFF394152, 0xFF232834);
        adv.setOnClickListener(v -> showGameMenu(false));
    }

    private void renderSavesTab() {
        paneTitle(getString(R.string.nav_saves));
        final File files = getExternalFilesDir(null);
        Button manage = paneBtn(getString(R.string.saves_button), 0xFFC49234, 0xFF875E14);
        manage.setOnClickListener(v -> showSaves());
        paneNote(getString(R.string.saves_help));
        if (files != null) {
            java.util.List<SaveSlots.Slot> slots = SaveSlots.list(files);
            if (slots.isEmpty()) {
                paneNote(getString(R.string.saves_empty));
            } else {
                for (SaveSlots.Slot s : slots) {
                    paneRow(s.title(), s.saves + "x", 0xFFF0C35E);
                }
            }
        }
    }

    private void renderDataTab(File root, boolean gameOk, boolean exeOk, boolean progOk) {
        paneTitle(getString(R.string.nav_data));
        boolean splitBuilt = montagem != null && montagem.pronta();
        boolean legacyBuilt = montagem != null && montagem.legacyPronta();
        paneRow(getString(R.string.data_game_row),
                getString(gameOk ? R.string.data_installed : R.string.data_missing),
                gameOk ? 0xFF6CE59A : 0xFFE06C75);
        paneRow(getString(R.string.data_exe_row),
                getString(exeOk ? R.string.data_installed : R.string.data_missing),
                exeOk ? 0xFF6CE59A : 0xFFE06C75);
        paneRow(getString(R.string.data_prog_row),
                splitBuilt ? getString(R.string.data_built)
                        : legacyBuilt ? getString(R.string.data_pc_core)
                        : getString(R.string.data_not_built),
                progOk ? 0xFF6CE59A : (gameOk && exeOk ? 0xFFF0C35E : 0xFF9EA6B5));
        final int dlc = montagem != null ? montagem.dlcCount() : Montagem.DLC_NONE;
        paneRow(getString(R.string.data_dlc_row),
                dlc > 0 ? getString(R.string.data_installed) + " (" + dlc + ")"
                        : getString(dlc == Montagem.DLC_UNREADABLE ? R.string.dlc_unreadable : R.string.dlc_none),
                dlc > 0 ? 0xFF6CE59A : dlc == Montagem.DLC_UNREADABLE ? 0xFFE06C75 : 0xFF9EA6B5);

        if (montagem != null && montagem.hasToolkitAsset() && gameOk && exeOk) {
            Button buildBtn = paneBtn(getString(R.string.build_game), 0xFFC98B2B, 0xFF8C5B12);
            buildBtn.setOnClickListener(v -> startBuild());
            paneNote(getString(R.string.build_note));
        }

        Button pickIso = paneBtn(getString(R.string.choose_game) + " (ISO / PS3_GAME)", 0xFF3A4356, 0xFF232936);
        pickIso.setOnClickListener(v -> {
            if (importing) return;
            new android.app.AlertDialog.Builder(this, android.app.AlertDialog.THEME_DEVICE_DEFAULT_DARK).setTitle(R.string.choose_game)
                    .setItems(new CharSequence[]{getString(R.string.choose_game_iso), getString(R.string.choose_game_folder)}, (dialog, which) -> {
                        if (which == 0) startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                                .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), PICK_ISO);
                        else startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), PICK_GAME);
                    }).show();
        });

        Button addPkg = paneBtn(getString(R.string.add_pkg), 0xFF3A4356, 0xFF232936);
        addPkg.setOnClickListener(v -> startActivityForResult(
                new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), PICK_PKG));
        paneNote(getString(dlc == Montagem.DLC_UNREADABLE ? R.string.dlc_unreadable_note : R.string.dlc_note));
        if (montagem != null && !montagem.listUpdatePkgs().isEmpty()) {
            paneNote(getString(R.string.pkg_list, android.text.TextUtils.join(", ", montagem.listUpdatePkgs())));
        }

        Button pickCore = paneBtn(getString(R.string.home_core), 0xFF2F3545, 0xFF1D212C);
        pickCore.setOnClickListener(v -> startActivityForResult(
                new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), PICK_CORE));

        Button pickTrp = paneBtn(getString(R.string.trophy_pick_button), 0xFF2F3545, 0xFF1D212C);
        pickTrp.setOnClickListener(v -> startActivityForResult(
                new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), PICK_TRP));

        Button share = paneBtn(getString(R.string.share_log), 0xFF262B36, 0xFF181B23);
        share.setOnClickListener(v -> {
            Intent send = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, logTail(120, 200));
            startActivity(Intent.createChooser(send, getString(R.string.share_log)));
        });

        if (iso != null && iso.getText().length() > 0) paneNote(iso.getText().toString());
        if (logView != null && logView.getText().length() > 0) paneNote(logView.getText().toString());
    }

    private void renderNewsTab() {
        paneTitle(getString(R.string.nav_news));
        String lk = Novidades.deviceLangKey();
        Novidades.Versao n = novidades.nova(lk);
        paneRow(getString(R.string.news_installed), appVersionName(), 0xFFE2E6EE);
        String st = Novidades.procurando ? getString(R.string.news_checking)
                : n != null ? getString(R.string.news_new, n.nome)
                : novidades.ultima() > 0 ? getString(R.string.news_uptodate,
                        java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.SHORT, java.text.DateFormat.SHORT)
                                .format(new java.util.Date(novidades.ultima())))
                : getString(R.string.news_never);
        paneRow(getString(R.string.news_status), st, Novidades.procurando || n != null ? 0xFFF0C35E : 0xFF6CE59A);
        if (n != null) paneNote(getString(R.string.news_howto));

        Button check = paneBtn(getString(R.string.news_check_btn), 0xFFC49234, 0xFF875E14);
        check.setOnClickListener(v -> checkUpdatesAsync(true));
        Button gh = paneBtn(getString(R.string.news_github_btn), 0xFF394152, 0xFF232834);
        gh.setOnClickListener(v -> {
            try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(Novidades.PAGINA))); }
            catch (Exception e) { toast(Novidades.PAGINA); }
        });
        final Button autoChk = paneBtn(getString(novidades.aoAbrir() ? R.string.news_auto_on : R.string.news_auto_off), 0xFF262B36, 0xFF181B23);
        autoChk.setOnClickListener(v -> {
            novidades.aoAbrir(!novidades.aoAbrir());
            autoChk.setText(novidades.aoAbrir() ? R.string.news_auto_on : R.string.news_auto_off);
        });

        for (Novidades.Versao ver : novidades.lista(lk)) {
            TextView h = new TextView(this);
            h.setText(ver.nome + "   " + ver.data + (ver.codigo > novidades.instalada ? "   [" + getString(R.string.news_badge) + "]" : ""));
            h.setTextColor(0xFFF0C35E);
            h.setTextSize(15);
            h.setTypeface(null, android.graphics.Typeface.BOLD);
            h.setPadding(0, dp(12), 0, dp(4));
            contentPane.addView(h);
            for (String s : ver.notas) {
                TextView item = new TextView(this);
                item.setText("•  " + s);
                item.setTextColor(0xFFE2E6EE);
                item.setTextSize(13.5f);
                item.setPadding(dp(6), dp(2), 0, dp(2));
                contentPane.addView(item);
            }
        }
    }

    private void renderAboutTab() {
        paneTitle(getString(R.string.nav_about));
        paneNote(getString(R.string.about_body, appVersionName()));
    }

    private void checkUpdatesAsync(boolean userTriggered) {
        if (Novidades.procurando || novidades == null) return;
        Novidades.procurando = true;
        refreshLauncher();
        final String lk = Novidades.deviceLangKey();
        new Thread(() -> {
            String err = null;
            try {
                novidades.procura(lk);
            } catch (java.io.IOException e) {
                err = getString(R.string.news_failed);
            }
            final String msg = err;
            Novidades.procurando = false;
            handler.post(() -> {
                if (isFinishing()) return;
                refreshLauncher();
                if (userTriggered) {
                    Novidades.Versao nv = novidades.nova(lk);
                    String shown = msg != null ? msg : (nv != null ? getString(R.string.news_new, nv.nome) + "\n\n" + getString(R.string.news_howto) : getString(R.string.news_latest));
                    new android.app.AlertDialog.Builder(this, android.app.AlertDialog.THEME_DEVICE_DEFAULT_DARK).setMessage(shown).setPositiveButton(android.R.string.ok, null).show();
                }
            });
        }, "d2-novidades").start();
    }

    private void startBuild() {
        if (building || importing || montagem == null) return;
        building = true;
        buildPct = 0;
        buildPhase = "ferramentas";
        buildDetail = "";
        activeTab = "dados";
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        refreshLauncher();
        final File root = findGameRoot(gameRoot(), 3);
        new Thread(() -> {
            String finalMsg;
            boolean ok = false;
            try {
                montagem.monta(root, (pct, phase, det) -> handler.post(() -> {
                    if (!building) return;
                    buildPct = pct;
                    buildPhase = phase;
                    if (det != null && !det.isEmpty()) buildDetail = det;
                    updateBuildViews();
                }));
                ok = true;
                manualCoreMarker().delete();
                finalMsg = getString(R.string.build_done);
            } catch (Montagem.BuildException be) {
                if ("e_cancelado".equals(be.key)) finalMsg = getString(R.string.build_cancelled);
                else finalMsg = getString(R.string.build_err_fmt, be.getMessage());
            } catch (Exception e) {
                finalMsg = getString(R.string.build_err_fmt, e.getMessage());
            }
            final String shown = finalMsg;
            final boolean builtOk = ok;
            handler.post(() -> {
                building = false;
                if (logView != null) logView.setText(shown);
                showGame();
                showCore();
                refreshLauncher();
                if (!isFinishing()) {
                    new android.app.AlertDialog.Builder(this, android.app.AlertDialog.THEME_DEVICE_DEFAULT_DARK)
                            .setMessage(shown)
                            .setPositiveButton(android.R.string.ok, (d, w) -> {
                                if (builtOk) refreshLauncher();
                            }).show();
                }
            });
        }, "d2-montagem").start();
    }

    /** Copies the chosen .pkg files and installs them at once; the game does not have to be built again for DLC. */
    private void importPkgs(java.util.List<Uri> uris) {
        if (importing || building || montagem == null || coreStarted) return;
        importing = true;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (logView != null) logView.setText(R.string.pkg_installing);
        refreshLauncher();
        new Thread(() -> {
            StringBuilder report = new StringBuilder();
            boolean copied = false;
            montagem.updatesDir.mkdirs();
            for (Uri uri : uris) {
                String name = "update.pkg";
                long size = 0;
                try (android.database.Cursor c = getContentResolver().query(uri, null, null, null, null)) {
                    if (c != null && c.moveToFirst()) {
                        int idx = c.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME);
                        String n = idx >= 0 ? c.getString(idx) : null;
                        if (n != null && !n.isEmpty()) name = new File(n).getName();
                        idx = c.getColumnIndex(android.provider.OpenableColumns.SIZE);
                        if (idx >= 0 && !c.isNull(idx)) size = c.getLong(idx);
                    }
                } catch (Exception ignored) { }
                if (!name.toLowerCase(java.util.Locale.ROOT).endsWith(".pkg")) {
                    line(report, getString(R.string.pkg_not_pkg, name));
                    continue;
                }
                if (montagem.updatesDir.getUsableSpace() < 2 * size + (64L << 20)) {   // the copy and the installed files
                    line(report, name + ": " + getString(R.string.game_no_space));
                    continue;
                }
                File dst = new File(montagem.updatesDir, name);
                File tmp = new File(montagem.updatesDir, name + ".part");
                try (InputStream in = getContentResolver().openInputStream(uri);
                     OutputStream out = new FileOutputStream(tmp)) {
                    if (in == null) throw new java.io.IOException("open");
                    byte[] buf = new byte[1 << 20];
                    for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
                    if (dst.exists()) dst.delete();
                    if (!tmp.renameTo(dst)) throw new java.io.IOException("rename");
                    copied = true;
                } catch (Exception e) {
                    tmp.delete();
                    line(report, getString(R.string.game_copy_failed, name + ": " + e.getMessage()));
                }
            }
            if (copied && montagem.hasToolkitAsset()) {
                try {
                    for (Montagem.Pacote p : montagem.instalaPacotes(null)) line(report, describe(p));
                } catch (Exception e) {
                    line(report, getString(R.string.build_err_fmt, e.getMessage()));
                }
            } else if (copied) {
                line(report, getString(R.string.pkg_added, android.text.TextUtils.join(", ", montagem.listUpdatePkgs())));
            }
            final String shown = report.toString();
            handler.post(() -> {
                importing = false;
                getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                if (logView != null) logView.setText(shown);
                showGame();
                showCore();
                refreshLauncher();
                if (!isFinishing())
                    new android.app.AlertDialog.Builder(this, android.app.AlertDialog.THEME_DEVICE_DEFAULT_DARK)
                            .setMessage(shown).setPositiveButton(android.R.string.ok, null).show();
            });
        }, "d2-pkg").start();
    }

    private static void line(StringBuilder to, String text) {
        if (to.length() > 0) to.append("\n\n");
        to.append(text);
    }

    private String describe(Montagem.Pacote p) {
        switch (p.estado) {
            case "installed": case "added":
                return getString("NPUB31321".equals(p.titulo) ? R.string.pkg_dlc_ok : R.string.pkg_update_ok, p.arquivo);
            case "same": return getString(R.string.pkg_same, p.arquivo);
            case "waiting": return getString(R.string.pkg_waiting, p.arquivo, p.detalhe);
            default: return getString(R.string.pkg_refused, p.arquivo, p.detalhe);
        }
    }

    /** Log without the per-frame spam: the first `headLines` interesting lines, a frame counter and the last `lines` lines. */
    private String logTail(int headLines, int lines) {
        File log = logFile();
        if (!log.exists()) return "";
        try (RandomAccessFile f = new RandomAccessFile(log, "r")) {
            long size = f.length(), from = Math.max(0, size - 6L * 1024 * 1024);
            byte[] data = new byte[(int) (size - from)];
            f.seek(from);
            f.readFully(data);
            String[] all = new String(data, StandardCharsets.UTF_8).split("\n");
            java.util.ArrayList<String> kept = new java.util.ArrayList<>();
            String lastFrame = null;
            int profileRows = 0;
            for (String line : all) {
                if (line.startsWith("[rsx] presented guest frame")) { lastFrame = line; continue; }
                // The profiler prints ~100 lines per thread every 30 s; they crowd out everything else. Keep each
                // thread's header and its hottest few rows.
                if (line.startsWith("[profile]")) {
                    if (line.contains(" thread ")) profileRows = 0;
                    if (++profileRows > 7) continue;
                }
                kept.add(line);
            }
            StringBuilder out = new StringBuilder(deviceLine());
            if (from > 0) out.append("(log truncated: only the last 6 MB)\n");
            int head = Math.min(headLines, kept.size());
            for (int i = 0; i < head; i++) out.append(kept.get(i)).append('\n');
            int tailStart = Math.max(head, kept.size() - lines);
            if (tailStart > head) {
                // The omitted middle is where the interesting events usually are (surface lost/recreated, texture cache,
                // errors, profiler results): keep those lines, drop only the routine ones.
                int shown = 0, skipped = 0;
                for (int i = head; i < tailStart; i++) {
                    String line = kept.get(i);
                    boolean key = line.startsWith("[vulkan]") || line.startsWith("[perf]") || line.startsWith("[profile]") || line.contains("rror")
                            || line.contains("fail") || line.contains("exhausted") || line.contains("unsupported")
                            || line.contains("texture") || line.contains("surface") || line.startsWith("[cellAudio] AAudio paused")
                            || line.startsWith("[cellAudio] AAudio resumed") || line.startsWith("[d2] trophy")
                            || line.contains("TROPHY UNLOCKED") || line.startsWith("[sceNpTrophy]") || line.startsWith("[D2 cheats]");
                    if (line.startsWith("[vulkan][slow]")) {   // only the real stalls: hundreds of 35 ms lines would fill the cap
                        int p = line.indexOf("period=");
                        key = p >= 0 && parseMs(line, p + 7) >= 150;
                    }
                    if (line.startsWith("[diag]") || line.startsWith("[fps]") || line.startsWith("[config]")) {   // the performance report: always
                        out.append(line).append('\n');
                        continue;
                    }
                    if (key && shown < 260 && !line.startsWith("[vulkan][pace]")) { out.append(line).append('\n'); shown++; }
                    else skipped++;
                }
                out.append("... ").append(skipped).append(" routine lines omitted ...\n");
            }
            for (int i = tailStart; i < kept.size(); i++) out.append(kept.get(i)).append('\n');
            if (lastFrame != null) out.append(lastFrame).append('\n');
            return out.toString();
        } catch (java.io.IOException e) {
            return "(log: " + e + ")";
        }
    }

    /** First line of a shared log: app version and device, so a report says where it comes from. */
    private String deviceLine() {
        String soc = android.os.Build.VERSION.SDK_INT >= 31 ? android.os.Build.SOC_MANUFACTURER + " " + android.os.Build.SOC_MODEL : android.os.Build.HARDWARE;
        return "app " + appVersionName() + " | " + android.os.Build.MANUFACTURER + " " + android.os.Build.MODEL + " | " + soc
                + " | Android " + android.os.Build.VERSION.RELEASE + "\n";
    }

    private static double parseMs(String line, int from) {
        int end = from;
        while (end < line.length() && (Character.isDigit(line.charAt(end)) || line.charAt(end) == '.')) end++;
        try { return Double.parseDouble(line.substring(from, end)); } catch (NumberFormatException e) { return 0; }
    }

    private static File child(File dir, String name) {
        File[] list = dir.listFiles();
        if (list == null) return null;
        for (File f : list) if (f.getName().equalsIgnoreCase(name)) return f;
        return null;
    }

    /** Finds the folder that contains PS3_GAME (up to 3 levels deep, any letter case). */
    private static File findGameRoot(File dir, int depth) {
        if (child(dir, "PS3_GAME") != null) return dir;
        File[] list = dir.listFiles();
        if (depth <= 0 || list == null) return null;
        for (File f : list) {
            if (!f.isDirectory()) continue;
            File found = findGameRoot(f, depth - 1);
            if (found != null) return found;
        }
        return null;
    }

    private static String listing(File dir, String indent, int depth) {
        StringBuilder out = new StringBuilder();
        File[] list = dir.listFiles();
        if (list == null) return indent + "(cannot read " + dir + ")\n";
        java.util.Arrays.sort(list);
        int shown = 0;
        for (File f : list) {
            if (shown++ >= 12) { out.append(indent).append("...\n"); break; }
            out.append(indent).append(f.getName()).append(f.isDirectory() ? "/" : "").append('\n');
            if (f.isDirectory() && depth > 0) out.append(listing(f, indent + "  ", depth - 1));
        }
        return out.toString();
    }

    // ---- Custom GPU driver (Turnip, Adreno only). Drivers are .zip files with a meta.json ("libraryName") and the .so, imported by the user. ----
    private File driversDir() { return new File(getFilesDir(), "gpu_drivers"); }
    private String gpuDriverId() { return getSharedPreferences(PREFS, MODE_PRIVATE).getString(KEY_GPU_DRIVER, ""); }
    private java.util.List<String> installedDrivers() {
        java.util.List<String> out = new java.util.ArrayList<>();
        File[] dirs = driversDir().listFiles();
        if (dirs != null) for (File d : dirs) if (d.isDirectory() && new File(d, "meta.json").isFile()) out.add(d.getName());
        java.util.Collections.sort(out);
        return out;
    }
    private String driverLibraryName(File dir) {
        try (java.io.InputStream in = new java.io.FileInputStream(new File(dir, "meta.json"))) {
            java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream();
            byte[] b = new byte[4096];
            int n;
            while ((n = in.read(b)) > 0) buf.write(b, 0, n);
            return new org.json.JSONObject(buf.toString("UTF-8")).optString("libraryName", "");
        } catch (java.io.IOException | org.json.JSONException e) { return ""; }
    }
    private String gpuDriverLabel() {
        String id = gpuDriverId();
        return getString(R.string.gpu_driver_label, id.isEmpty() ? getString(R.string.gpu_driver_system) : id);
    }
    /** Tells the native layer which driver the next game start uses; the system driver when none is chosen or the files are missing. */
    private void applyGpuDriver() {
        String id = gpuDriverId();
        File dir = new File(driversDir(), id);
        String lib = id.isEmpty() ? "" : driverLibraryName(dir);
        if (lib.isEmpty() || !new File(dir, lib).isFile()) { NativeBridge.setCustomDriver("", "", ""); return; }
        NativeBridge.setCustomDriver(getApplicationInfo().nativeLibraryDir, dir.getAbsolutePath() + "/", lib);
    }
    private void importGpuDriver(Uri uri) {
        new Thread(() -> {
            String message;
            File tmp = new File(driversDir(), ".importing");
            try {
                deleteTree(tmp);
                if (!tmp.mkdirs()) throw new java.io.IOException("mkdir");
                String canonicalTmp = tmp.getCanonicalPath() + File.separator;
                try (java.util.zip.ZipInputStream zip = new java.util.zip.ZipInputStream(getContentResolver().openInputStream(uri))) {
                    java.util.zip.ZipEntry e;
                    long total = 0;
                    while ((e = zip.getNextEntry()) != null) {
                        if (e.isDirectory()) continue;
                        File out = new File(tmp, new File(e.getName()).getName());   // flat: drivers keep everything at the root
                        if (!out.getCanonicalPath().startsWith(canonicalTmp)) continue;
                        try (OutputStream os = new FileOutputStream(out)) {
                            byte[] b = new byte[65536];
                            int n;
                            while ((n = zip.read(b)) > 0) { total += n; if (total > 200L * 1024 * 1024) throw new java.io.IOException("too big"); os.write(b, 0, n); }
                        }
                    }
                }
                String lib = driverLibraryName(tmp);
                if (lib.isEmpty() || !new File(tmp, lib).isFile()) throw new java.io.IOException("meta");
                String name = "driver";
                try (java.io.InputStream in = new java.io.FileInputStream(new File(tmp, "meta.json"))) {
                    java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream();
                    byte[] b = new byte[4096];
                    int n;
                    while ((n = in.read(b)) > 0) buf.write(b, 0, n);
                    name = new org.json.JSONObject(buf.toString("UTF-8")).optString("name", name);
                } catch (org.json.JSONException ignored) { }
                name = name.replaceAll("[^A-Za-z0-9._ -]", "_").trim();
                if (name.isEmpty()) name = "driver";
                File dest = new File(driversDir(), name);
                deleteTree(dest);
                if (!tmp.renameTo(dest)) throw new java.io.IOException("rename");
                getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_GPU_DRIVER, name).apply();
                message = getString(R.string.gpu_driver_imported, name);
            } catch (java.io.IOException | RuntimeException e) {
                deleteTree(tmp);
                message = getString(R.string.gpu_driver_bad);
            }
            final String text = message;
            runOnUiThread(() -> toast(text));
        }).start();
    }
    private static void deleteTree(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteTree(k);
        f.delete();
    }

    /** EBOOT.elf/BIN resolved from on-device build, game folder, or legacy imported package. */
    private File eboot() {
        File montElf = new File(montagem != null ? montagem.workDir : getFilesDir(), "EBOOT.elf");
        if (montElf.isFile()) return montElf;
        File ext = getExternalFilesDir(null);
        for (String title : new String[]{"BLJS10206", "BLUS31313"}) {
            File u = new File(ext, "dev_hdd0/game/" + title + "/USRDIR/EBOOT.BIN");
            if (u.isFile()) return u;
        }
        if (coreElf().isFile()) return coreElf();
        File root = findGameRoot(gameRoot(), 3), game = root == null ? null : child(root, "PS3_GAME");
        File usr = game == null ? null : child(game, "USRDIR");
        if (usr != null) {
            File elf = child(usr, "EBOOT.elf");
            if (elf != null && elf.isFile()) return elf;
            File bin = child(usr, "EBOOT.BIN");
            if (bin != null && bin.isFile()) return bin;
        }
        return null;
    }

    private void startCore() {
        if (coreStarted || importing || building) return;
        boolean split = montagem != null && montagem.pronta();
        boolean exeOk = montagem != null && montagem.hasExecutable(findGameRoot(gameRoot(), 3));
        boolean legacy = !split && legacyReady(exeOk);
        if (!split && !legacy) { logView.setText(R.string.core_missing); return; }
        File root = findGameRoot(gameRoot(), 3);
        File eboot = eboot();
        if (root == null || eboot == null) {
            boolean locked = gameRoot().isDirectory() && gameRoot().listFiles() == null;   // made over USB: Android keeps it from the app
            logView.setText(getString(locked ? R.string.game_locked : R.string.game_missing) + "\n" + gameRoot() + "\n" + listing(gameRoot(), "  ", 2));
            return;
        }
        writeSettings();
        passCoreEnvironment();
        applyGpuDriver();
        try { SaveSlots.autoBackup(getExternalFilesDir(null)); } catch (java.io.IOException | RuntimeException ignored) { }
        String error = split
                ? NativeBridge.startSplitCore(montagem.runtimeSo.getAbsolutePath(), montagem.gameSo.getAbsolutePath(),
                        eboot.getAbsolutePath(), root.getAbsolutePath(), logFile().getAbsolutePath())
                : NativeBridge.startCore(coreFile().getAbsolutePath(), eboot.getAbsolutePath(),
                        root.getAbsolutePath(), logFile().getAbsolutePath());
        if (error != null) {
            logView.setText(error);
            toast(error);
            return;
        }
        coreStarted = true;
        coreRunning = true;
        panelView.setVisibility(android.view.View.GONE); // the game gets the whole screen; Back brings the panel back
    }

    private void importCore(Uri uri) {
        new Thread(() -> {
            String message = null;
            try (InputStream in = getContentResolver().openInputStream(uri)) {
                GameImport.core(in, coreFile(), coreElf(), getExternalFilesDir(null));
                try (OutputStream m = new FileOutputStream(manualCoreMarker())) { m.write('1'); }
            } catch (java.io.IOException | RuntimeException e) {
                message = "import: " + e;
            }
            final String shown = message;
            handler.post(() -> { showCore(); showGame(); if (shown != null) logView.setText(shown); });
        }).start();
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_CORE && result == RESULT_OK && data != null && data.getData() != null) {
            importCore(data.getData());
            return;
        }
        if (request == PICK_GPU_DRIVER && result == RESULT_OK && data != null && data.getData() != null) {
            importGpuDriver(data.getData());
            return;
        }
        if (request == PICK_TRP && result == RESULT_OK && data != null && data.getData() != null) {
            final Uri picked = data.getData();
            new Thread(() -> {
                boolean ok = TrophyInfo.extractFromIso(getContentResolver(), picked, trpExtra());   // a game disc image
                if (!ok) {   // otherwise a TROPHY.TRP picked directly
                    try (java.io.InputStream in = getContentResolver().openInputStream(picked);
                         OutputStream out = new FileOutputStream(trpExtra())) {
                        byte[] buf = new byte[65536];
                        int n;
                        while (in != null && (n = in.read(buf)) > 0) out.write(buf, 0, n);
                    } catch (java.io.IOException | RuntimeException e) { /* reported below */ }
                }
                trophyInfo.reset();
                synchronized (galleryTrophy) { galleryTrophy.reset(); }
                final boolean good = trophyInfo.load(new File("/nonexistent"), trpExtra());
                runOnUiThread(() -> toast(good ? getString(R.string.trophy_icons_found2, trophyInfo.count(), trophyInfo.namedCount())
                        : getString(R.string.trophy_icons_bad, 0)));
            }).start();
            return;
        }
        if (request == PICK_SAVE_TREE && result == RESULT_OK && data != null && data.getData() != null) {
            importSave(data.getData(), true);
            return;
        }
        if (request == PICK_SAVE_ZIP && result == RESULT_OK && data != null && data.getData() != null) {
            importSave(data.getData(), false);
            return;
        }
        if (request == EXPORT_SAVE && result == RESULT_OK && data != null && data.getData() != null && exportSlot != null) {
            exportSave(data.getData());
            return;
        }
        if (request == PICK_GAME && result == RESULT_OK && data != null && data.getData() != null) importGame(data.getData(), false);
        if (request == PICK_ISO && result == RESULT_OK && data != null && data.getData() != null) importGame(data.getData(), true);
        if (request == PICK_PKG && result == RESULT_OK && data != null) {
            java.util.ArrayList<Uri> picked = new java.util.ArrayList<>();
            if (data.getClipData() != null)
                for (int i = 0; i < data.getClipData().getItemCount(); i++) picked.add(data.getClipData().getItemAt(i).getUri());
            else if (data.getData() != null) picked.add(data.getData());
            if (!picked.isEmpty()) importPkgs(picked);
        }
    }

    private static int mask(int keyCode) {
        switch (keyCode) {
            case KeyEvent.KEYCODE_BUTTON_A: return 1;
            case KeyEvent.KEYCODE_BUTTON_B: return 2;
            case KeyEvent.KEYCODE_BUTTON_X: return 4;
            case KeyEvent.KEYCODE_BUTTON_Y: return 8;
            case KeyEvent.KEYCODE_BUTTON_L1: return 16;
            case KeyEvent.KEYCODE_BUTTON_R1: return 32;
            case KeyEvent.KEYCODE_BUTTON_L2: return 64;
            case KeyEvent.KEYCODE_BUTTON_R2: return 128;
            case KeyEvent.KEYCODE_BUTTON_START: return 256;
            case KeyEvent.KEYCODE_BUTTON_SELECT: return 512;
            case KeyEvent.KEYCODE_BUTTON_THUMBL: return 16384;
            case KeyEvent.KEYCODE_BUTTON_THUMBR: return 32768;
            case KeyEvent.KEYCODE_DPAD_UP: return 1024;
            case KeyEvent.KEYCODE_DPAD_DOWN: return 2048;
            case KeyEvent.KEYCODE_DPAD_LEFT: return 4096;
            case KeyEvent.KEYCODE_DPAD_RIGHT: return 8192;
            default: return 0;
        }
    }

    // ---- In-game menu (Back button, or both stick clicks L3+R3 on a handheld) -------------------------------------------------
    private android.app.Dialog gameMenu;

    private void releaseGameInput() {
        buttons = 0; hat = 0; lx = ly = rx = ry = 0;
        tButtons = 0; tlx = tly = trx = try_ = 0;
        if (touchView != null) touchView.releaseAll();
        NativeBridge.setInput(0, 0, 0, 0, 0);
    }

    // Physical controller and touch controls are merged: buttons OR together, a stick follows whichever is moved.
    private void pushInput() {
        float ax = lx != 0 || ly != 0 ? lx : tlx, ay = lx != 0 || ly != 0 ? ly : tly;
        float bx = rx != 0 || ry != 0 ? rx : trx, by = rx != 0 || ry != 0 ? ry : try_;
        NativeBridge.setInput(buttons | hat | tButtons, ax, ay, bx, by);
    }

    private static final String KEY_TC_MODE = "tc_mode", KEY_TC_SIZE = "tc_size", KEY_TC_ALPHA = "tc_alpha",
            KEY_TC_HAPTIC = "tc_haptic", KEY_TC_LSTICK = "tc_lstick", KEY_TC_RSTICK = "tc_rstick";
    private static final int[] TC_SIZES = {80, 100, 120, 140};
    private static final int[] TC_ALPHAS = {30, 45, 60, 80};

    private int tcMode() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_TC_MODE, 0); }   // 0 auto, 1 always, 2 never
    private int tcSize() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_TC_SIZE, 100); }
    private int tcAlpha() { return getSharedPreferences(PREFS, MODE_PRIVATE).getInt(KEY_TC_ALPHA, 45); }
    private boolean tcHaptic() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_TC_HAPTIC, true); }
    private boolean tcLeftStick() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_TC_LSTICK, false); }
    private boolean tcRightStick() { return getSharedPreferences(PREFS, MODE_PRIVATE).getBoolean(KEY_TC_RSTICK, false); }

    private void applyTouchSettings() {
        if (touchView != null) touchView.configure(tcSize() / 100f, tcAlpha(), tcHaptic(), tcLeftStick(), tcRightStick());
    }

    /** A real gamepad (handheld controls count) is connected: the on-screen controls are not needed in Auto mode. */
    private boolean hasGamepad() {
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (d == null || d.isVirtual()) continue;
            int src = d.getSources();
            if ((src & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                    || (src & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK) return true;
        }
        return false;
    }

    private void updateTouchControls() {
        if (touchView == null) return;
        boolean want = coreStarted && panelView.getVisibility() != View.VISIBLE
                && !(gameMenu != null && gameMenu.isShowing())
                && (tcMode() == 1 || (tcMode() == 0 && !hasGamepad()));
        int target = want ? View.VISIBLE : View.GONE;
        if (touchView.getVisibility() != target) {
            if (!want) touchView.releaseAll();
            touchView.setVisibility(target);
        }
    }

    private Button menuButton(LinearLayout column, String text) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        column.addView(b, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        return b;
    }

    // ---- Game menu: dark "glass" panel with tabs (Video / Filters / System), like the Windows panel ----
    // Disgaea D2-style gothic beveled button: obsidian slab, brushed silver rim, warm gold focus highlight.
    private Button chunkyButton(String text, int top, int bottom, float textSp) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextColor(0xFFF4F6FA);
        b.setTextSize(textSp);
        b.setTypeface(null, android.graphics.Typeface.BOLD);
        b.setShadowLayer(dp(2), 0, dp(1), 0xFF0A0B0E);
        b.setPadding(dp(12), dp(4), dp(12), dp(8));
        b.setMinHeight(0);
        b.setMinimumHeight(0);
        b.setStateListAnimator(null);
        b.setBackground(new android.graphics.drawable.StateListDrawable() {{
            addState(new int[]{android.R.attr.state_pressed}, chunkyLayers(top, bottom, true, false));
            addState(new int[]{android.R.attr.state_focused}, chunkyLayers(top, bottom, false, true));
            addState(new int[]{android.R.attr.state_selected}, chunkyLayers(top, bottom, false, true));
            addState(new int[]{}, chunkyLayers(top, bottom, false, false));
        }});
        return b;
    }

    private android.graphics.drawable.Drawable chunkyLayers(int top, int bottom, boolean pressed, boolean focused) {
        android.graphics.drawable.GradientDrawable slab = new android.graphics.drawable.GradientDrawable();
        slab.setColor(0xFF090A0E);
        slab.setCornerRadius(dp(8));
        android.graphics.drawable.GradientDrawable face = new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM, new int[]{top, bottom});
        face.setCornerRadius(dp(8));
        face.setStroke(dp(focused ? 2 : 1), focused ? 0xFFF2C864 : 0xFF8F97A6);
        android.graphics.drawable.GradientDrawable gloss = new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0x26FFFFFF, 0x00FFFFFF});
        gloss.setCornerRadius(dp(6));
        android.graphics.drawable.LayerDrawable layers = new android.graphics.drawable.LayerDrawable(
                new android.graphics.drawable.Drawable[]{slab, face, gloss});
        int lift = pressed ? dp(1) : dp(3);
        layers.setLayerInset(0, 0, dp(3), 0, 0);
        layers.setLayerInset(1, 0, pressed ? dp(2) : 0, 0, lift);
        layers.setLayerInset(2, dp(3), (pressed ? dp(2) : 0) + dp(2), dp(3), lift + dp(22));
        return layers;
    }

    // Home screen panel: the player's own PIC1.PNG when the game is installed, else the app's original art, on a purple-to-crimson field with a curved left edge, soft bokeh and sparkles.
    private static final class ArtView extends View {
        private final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        private final android.graphics.Path edge = new android.graphics.Path();
        private android.graphics.Bitmap picture, logo;
        ArtView(android.content.Context c) {
            super(c);
            setFocusable(false);
            // The player's own title picture (game/PS3_GAME/PIC1.PNG) when the game is installed; otherwise the app's original art.
            try {
                java.io.File base = c.getExternalFilesDir(null);
                java.io.File pic = base == null ? null : new java.io.File(gameRoot(base), "PS3_GAME/PIC1.PNG");
                if (pic != null && pic.isFile()) {
                    android.graphics.BitmapFactory.Options o = new android.graphics.BitmapFactory.Options();
                    o.inSampleSize = 2;   // 1920x1080 -> 960x540 is plenty for this panel
                    picture = android.graphics.BitmapFactory.decodeFile(pic.getAbsolutePath(), o);
                }
            } catch (Throwable ignored) { }
            if (picture == null)
                try { picture = android.graphics.BitmapFactory.decodeResource(c.getResources(), R.drawable.home_art); } catch (Throwable ignored) { }
            try { logo = android.graphics.BitmapFactory.decodeResource(c.getResources(), R.drawable.home_logo); } catch (Throwable ignored) { }
        }
        @Override protected void onDraw(android.graphics.Canvas canvas) {
            int w = getWidth(), h = getHeight();
            edge.reset();
            edge.moveTo(w * 0.16f, 0);
            edge.lineTo(w, 0);
            edge.lineTo(w, h);
            edge.lineTo(w * 0.04f, h);
            edge.cubicTo(w * 0.30f, h * 0.72f, -w * 0.06f, h * 0.30f, w * 0.16f, 0);
            canvas.save();
            canvas.clipPath(edge);
            paint.setShader(new android.graphics.LinearGradient(0, 0, w, h, 0xFF2A1250, 0xFF9B2350, android.graphics.Shader.TileMode.CLAMP));
            canvas.drawRect(0, 0, w, h, paint);
            paint.setShader(null);
            if (picture != null) {   // title picture, cropped to fill the panel (centred, no stretching)
                float scale = Math.max((float) w / picture.getWidth(), (float) h / picture.getHeight());
                float sw = w / scale, sh = h / scale;
                android.graphics.Rect src = new android.graphics.Rect((int) ((picture.getWidth() - sw) / 2), (int) ((picture.getHeight() - sh) / 2),
                        (int) ((picture.getWidth() + sw) / 2), (int) ((picture.getHeight() + sh) / 2));
                canvas.drawBitmap(picture, src, new android.graphics.Rect(0, 0, w, h), paint);   // a blurred gameplay frame
                paint.setColor(0x33140A28);
                canvas.drawRect(0, 0, w, h, paint);   // slight veil so the logo stands out
                if (logo != null) {   // the logo, centred on the visible part of the panel (the left edge is curved)
                    float lw = w * 0.74f, lh = lw * logo.getHeight() / logo.getWidth();
                    if (lh > h * 0.86f) { lh = h * 0.86f; lw = lh * logo.getWidth() / logo.getHeight(); }
                    float cx = w * 0.58f, cy = h * 0.5f;
                    paint.setFilterBitmap(true);   // smooth, not blocky, when the logo is scaled
                    paint.setColor(Color.WHITE);
                    canvas.drawBitmap(logo, null, new android.graphics.RectF(cx - lw / 2, cy - lh / 2, cx + lw / 2, cy + lh / 2), paint);
                }
                canvas.restore();
                return;
            }
            int[] fills = {0x33FFC9E6, 0x2AB8A0FF, 0x26FFD98A, 0x30FF7AA8};
            float[][] orbs = {{0.30f, 0.22f, 0.30f}, {0.78f, 0.30f, 0.38f}, {0.55f, 0.78f, 0.44f}, {0.92f, 0.86f, 0.26f}, {0.42f, 0.50f, 0.16f}};
            for (int i = 0; i < orbs.length; i++) {
                paint.setColor(fills[i % fills.length]);
                canvas.drawCircle(w * orbs[i][0], h * orbs[i][1], Math.min(w, h) * orbs[i][2], paint);
            }
            paint.setColor(0xCCFFFFFF);
            float[][] stars = {{0.34f, 0.12f, 14}, {0.70f, 0.10f, 20}, {0.88f, 0.55f, 16}, {0.52f, 0.34f, 10}, {0.30f, 0.88f, 16}, {0.74f, 0.70f, 12}};
            for (float[] st : stars) {
                float cx = w * st[0], cy = h * st[1], r = st[2] * getResources().getDisplayMetrics().density;
                android.graphics.Path star = new android.graphics.Path();
                star.moveTo(cx, cy - r); star.quadTo(cx, cy, cx + r, cy); star.quadTo(cx, cy, cx, cy + r);
                star.quadTo(cx, cy, cx - r, cy); star.quadTo(cx, cy, cx, cy - r);
                canvas.drawPath(star, paint);
            }
            canvas.restore();
        }
    }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private android.graphics.drawable.Drawable glass(int fill, int stroke, float radiusDp) {
        android.graphics.drawable.GradientDrawable d = new android.graphics.drawable.GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(dp(radiusDp));
        d.setStroke(dp(1), stroke);
        return d;
    }

    // Menu / pop-up button: Disgaea D2 obsidian/silver style. Selected = warm gold, danger = muted crimson,
    // otherwise gunmetal charcoal; focused state (D-pad / controller) gets a bright gold rim.
    private Button glassButton(String text, boolean selected, int accent) {
        final boolean danger = accent == 0xFFB3261E;
        Button b = chunkyButton(text, selected ? 0xFFD9A648 : danger ? 0xFFB83B48 : 0xFF2E3442,
                selected ? 0xFF9A6D1B : danger ? 0xFF7D222C : 0xFF1B1F29, 15.5f);
        b.setMinimumHeight(dp(48));
        return b;
    }

    private void setCandy(Button b, int top, int bottom) {
        android.graphics.drawable.StateListDrawable states = new android.graphics.drawable.StateListDrawable();
        states.addState(new int[]{android.R.attr.state_pressed}, chunkyLayers(top, bottom, true, false));
        states.addState(new int[]{android.R.attr.state_focused}, chunkyLayers(top, bottom, false, true));
        states.addState(new int[]{android.R.attr.state_selected}, chunkyLayers(top, bottom, false, true));
        states.addState(new int[]{}, chunkyLayers(top, bottom, false, false));
        b.setBackground(states);
    }

    // Disgaea D2 gothic obsidian card with brushed silver double border & corner diamonds.
    private android.graphics.drawable.Drawable gothicCard(int topColor, int bottomColor, float radiusDp) {
        final float r = dp(radiusDp);
        android.graphics.drawable.GradientDrawable outer = new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{topColor, bottomColor});
        outer.setCornerRadius(r);
        outer.setStroke(dp(1.5f), 0xFFB4BCC9);
        android.graphics.drawable.GradientDrawable inner = new android.graphics.drawable.GradientDrawable();
        inner.setColor(Color.TRANSPARENT);
        inner.setCornerRadius(Math.max(0, r - dp(3)));
        inner.setStroke(dp(1), 0x993E4554);
        android.graphics.drawable.Drawable corners = new android.graphics.drawable.Drawable() {
            private final android.graphics.Paint cp = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
            @Override public void draw(android.graphics.Canvas c) {
                android.graphics.Rect b = getBounds();
                float s = dp(4.5f), ins = dp(4);
                cp.setColor(0xFFD9A648);
                cp.setStyle(android.graphics.Paint.Style.FILL);
                float[][] pts = {
                    {b.left + ins, b.top + ins}, {b.right - ins, b.top + ins},
                    {b.left + ins, b.bottom - ins}, {b.right - ins, b.bottom - ins}
                };
                for (float[] p : pts) {
                    android.graphics.Path d = new android.graphics.Path();
                    d.moveTo(p[0], p[1] - s * 0.65f);
                    d.lineTo(p[0] + s * 0.65f, p[1]);
                    d.lineTo(p[0], p[1] + s * 0.65f);
                    d.lineTo(p[0] - s * 0.65f, p[1]);
                    d.close();
                    c.drawPath(d, cp);
                }
            }
            @Override public void setAlpha(int a) {}
            @Override public void setColorFilter(android.graphics.ColorFilter cf) {}
            @Override public int getOpacity() { return android.graphics.PixelFormat.TRANSLUCENT; }
        };
        android.graphics.drawable.LayerDrawable layers = new android.graphics.drawable.LayerDrawable(
                new android.graphics.drawable.Drawable[]{outer, inner, corners});
        layers.setLayerInset(1, dp(3), dp(3), dp(3), dp(3));
        return layers;
    }

    private android.graphics.drawable.Drawable launcherPanel() {
        return gothicCard(0xF21A1D26, 0xF20E1016, 12);
    }

    private void addRow(LinearLayout column, Button b) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(8);
        column.addView(b, lp);
    }

    // ---- Save slots (same idea as the Windows launcher's save selector) ----
    private SaveSlots.Slot exportSlot;
    private android.app.Dialog savesDialog;

    /** Runs a save-folder change. With the game running it holds the game's own save gate for the moment; -1 = old core. */
    private interface SaveJob { void run() throws java.io.IOException; }

    private boolean withSaveGate(SaveJob job) throws java.io.IOException {
        if (!coreRunning) { job.run(); return true; }
        int state = NativeBridge.saveLock();
        for (int i = 0; state == 0 && i < 40; i++) {   // a save is being written: wait up to ~4 s
            try { Thread.sleep(100); } catch (InterruptedException ignored) { }
            state = NativeBridge.saveLock();
        }
        if (state < 0) throw new java.io.IOException(getString(R.string.saves_need_new_core));
        if (state == 0) throw new java.io.IOException(getString(R.string.saves_busy));
        try { job.run(); } finally { NativeBridge.saveUnlock(); }
        return true;
    }

    /** Pop-up in the same glass style as the menu (translucent panel, rounded buttons, controller focus). */
    private void glassPrompt(String title, String message, android.view.View input, String okLabel, Runnable onOk) {
        final int accent = 0xFFD9A648;
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(22), dp(18), dp(22), dp(18));
        root.setBackground(launcherPanel());
        TextView t = new TextView(this);
        t.setText(title);
        t.setTextColor(0xFFF2F4F8);
        t.setTextSize(20);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        root.addView(t);
        if (message != null) {
            TextView m = new TextView(this);
            m.setText(message);
            m.setTextColor(0xFFB5BDCB);
            m.setTextSize(14);
            m.setPadding(0, dp(10), 0, 0);
            root.addView(m);
        }
        if (input != null) {
            if (input instanceof android.widget.EditText) {
                android.widget.EditText e = (android.widget.EditText) input;
                e.setBackground(glass(0xFF0E1016, 0xFF7D8696, 8));
                e.setTextColor(0xFFF2F4F8);
                e.setPadding(dp(12), dp(10), dp(12), dp(10));
                e.setHintTextColor(0xFF7A8294);
            }
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            lp.topMargin = dp(10);
            root.addView(input, lp);
        }
        final android.app.Dialog dialog = glassDialog(root);
        final Button cancel = glassButton(getString(android.R.string.cancel), false, accent);
        final Button ok = glassButton(okLabel, true, accent);
        cancel.setOnClickListener(v -> dialog.dismiss());
        ok.setOnClickListener(v -> { dialog.dismiss(); onOk.run(); });
        addRow(root, ok);
        addRow(root, cancel);
        dialog.show();
        android.view.Window w = dialog.getWindow();
        if (w != null) w.setLayout(Math.min(dp(440), getResources().getDisplayMetrics().widthPixels - dp(40)),
                android.view.WindowManager.LayoutParams.WRAP_CONTENT);
        if (input != null) input.requestFocus(); else ok.requestFocus();
    }

    private void toast(String text) { android.widget.Toast.makeText(this, text, android.widget.Toast.LENGTH_LONG).show(); }

    private android.app.Dialog glassDialog(LinearLayout root) {
        final android.app.Dialog dialog = new android.app.Dialog(this, android.R.style.Theme_Material_Dialog_NoActionBar);
        dialog.setContentView(root);
        android.view.Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
            window.setDimAmount(0.45f);
            if (android.os.Build.VERSION.SDK_INT >= 31) {
                window.addFlags(android.view.WindowManager.LayoutParams.FLAG_BLUR_BEHIND);
                window.getAttributes().setBlurBehindRadius(24);
            }
        }
        return dialog;
    }

    private void sizeDialog(android.app.Dialog dialog, int heightPercent) {
        android.view.Window window = dialog.getWindow();
        if (window == null) return;
        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
        window.setLayout(Math.min(dp(520), dm.widthPixels * 9 / 10), dm.heightPixels * heightPercent / 100);
    }

    private void showSaves() {
        if (savesDialog != null && savesDialog.isShowing()) savesDialog.dismiss();
        final int accent = 0xFFD9A648;
        final File files = getExternalFilesDir(null);
        final LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(16), dp(20), dp(16));
        root.setBackground(launcherPanel());
        TextView title = new TextView(this);
        title.setText(R.string.saves_title);
        title.setTextColor(0xFFF2F4F8);
        title.setTextSize(22);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(title);
        final android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        final LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(content);
        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        scrollLp.topMargin = dp(8);
        root.addView(scroll, scrollLp);
        final Button back = glassButton(getString(R.string.saves_back), true, accent);
        addRow(root, back);
        final android.app.Dialog dialog = glassDialog(root);
        savesDialog = dialog;
        final Runnable[] fill = new Runnable[1];
        fill[0] = () -> {
            content.removeAllViews();
            TextView help = new TextView(this);
            help.setText(R.string.saves_help);
            help.setTextColor(0xFFB5BDCB);
            help.setTextSize(13);
            content.addView(help);
            Button saveNow = glassButton(getString(R.string.saves_save_current), false, accent);
            Button importFolder = glassButton(getString(R.string.saves_import_folder), false, accent);
            Button importZip = glassButton(getString(R.string.saves_import_zip), false, accent);
            saveNow.setOnClickListener(v -> askSlotName(files, fill[0]));
            importFolder.setOnClickListener(v -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), PICK_SAVE_TREE));
            importZip.setOnClickListener(v -> {
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                startActivityForResult(intent, PICK_SAVE_ZIP);
            });
            addRow(content, saveNow); addRow(content, importFolder); addRow(content, importZip);
            java.util.List<SaveSlots.Slot> slots = SaveSlots.list(files);
            if (slots.isEmpty()) {
                TextView empty = new TextView(this);
                empty.setText(R.string.saves_empty);
                empty.setTextColor(0xFF8C94A6);
                empty.setPadding(0, dp(14), 0, 0);
                content.addView(empty);
            }
            for (SaveSlots.Slot slot : slots) {
                Button b = glassButton(getString(R.string.saves_slot_fmt, slot.title(), slot.saves), false, accent);
                b.setTextSize(14);
                b.setOnClickListener(v -> showSlotActions(files, slot, fill[0]));
                addRow(content, b);
            }
        };
        savesRefresh = fill[0];
        fill[0].run();
        back.setOnClickListener(v -> dialog.dismiss());
        dialog.setOnDismissListener(d -> { if (savesDialog == dialog) { savesDialog = null; savesRefresh = null; } });
        dialog.show();
        sizeDialog(dialog, 85);
        back.requestFocus();
    }

    private Runnable savesRefresh;

    private void askSlotName(File files, Runnable refresh) {
        final android.widget.EditText input = new android.widget.EditText(this);
        input.setSingleLine(true);
        input.setTextColor(0xFFF2F4F8);
        glassPrompt(getString(R.string.saves_name_title), null, input, getString(android.R.string.ok), () -> {
            try {
                final java.io.File[] made = {null};
                withSaveGate(() -> made[0] = SaveSlots.create(files, input.getText().toString()));
                toast(getString(made[0] == null ? R.string.saves_nothing : R.string.saves_saved));
            } catch (java.io.IOException | RuntimeException e) {
                toast(getString(R.string.saves_error, e.getMessage()));
            }
            refresh.run();
        });
    }

    private void showSlotActions(File files, SaveSlots.Slot slot, Runnable refresh) {
        final int accent = 0xFFD9A648;
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(16), dp(20), dp(16));
        root.setBackground(launcherPanel());
        TextView title = new TextView(this);
        title.setText(getString(R.string.saves_slot_fmt, slot.title(), slot.saves));
        title.setTextColor(0xFFF2F4F8);
        title.setTextSize(18);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(title);
        final android.app.Dialog dialog = glassDialog(root);
        Button load = glassButton(getString(R.string.saves_load), true, accent);
        Button export = glassButton(getString(R.string.saves_export), false, accent);
        final Button delete = glassButton(getString(R.string.saves_delete), false, 0xFFB3261E);
        Button back = glassButton(getString(R.string.saves_back), false, accent);
        addRow(root, load); addRow(root, export); addRow(root, delete); addRow(root, back);
        load.setOnClickListener(v -> {
            try { withSaveGate(() -> SaveSlots.load(files, slot)); toast(getString(coreRunning ? R.string.saves_loaded_ingame : R.string.saves_loaded)); }
            catch (java.io.IOException | RuntimeException e) { toast(getString(R.string.saves_error, e.getMessage())); }
            dialog.dismiss();
            refresh.run();
        });
        export.setOnClickListener(v -> {
            exportSlot = slot;
            Intent intent = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("application/zip").putExtra(Intent.EXTRA_TITLE, "disgaea-d2-save-" + slot.name + ".zip");
            startActivityForResult(intent, EXPORT_SAVE);
            dialog.dismiss();
        });
        final boolean[] armed = {false};
        delete.setOnClickListener(v -> {
            if (!armed[0]) { armed[0] = true; delete.setText(R.string.saves_delete_confirm); return; }
            try { SaveSlots.delete(files, slot); } catch (java.io.IOException | RuntimeException e) { toast(getString(R.string.saves_error, e.getMessage())); }
            dialog.dismiss();
            refresh.run();
        });
        back.setOnClickListener(v -> dialog.dismiss());
        dialog.show();
        sizeDialog(dialog, 60);
        load.requestFocus();
    }

    private void importSave(Uri uri, boolean tree) {
        final File files = getExternalFilesDir(null);
        String name = null;
        if (!tree) {
            try (Cursor c = getContentResolver().query(uri, null, null, null, null)) {
                if (c != null && c.moveToFirst()) { int i = c.getColumnIndex(OpenableColumns.DISPLAY_NAME); if (i >= 0) name = c.getString(i); }
            } catch (RuntimeException ignored) { }
        } else {
            try (Cursor c = getContentResolver().query(android.provider.DocumentsContract.buildDocumentUriUsingTree(uri,
                    android.provider.DocumentsContract.getTreeDocumentId(uri)), new String[]{android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME}, null, null, null)) {
                if (c != null && c.moveToFirst()) name = c.getString(0);
            } catch (RuntimeException ignored) { }
        }
        final String shownName = name;
        new Thread(() -> {
            String message;
            try {
                int n = tree ? SaveSlots.importTree(getContentResolver(), uri, shownName, files)
                             : SaveSlots.importZip(getContentResolver(), uri, shownName, files);
                message = n == 0 ? getString(R.string.saves_import_none) : getString(R.string.saves_imported, n);
            } catch (java.io.IOException | RuntimeException e) {
                message = getString(R.string.saves_error, e.getMessage());
            }
            final String shown = message;
            handler.post(() -> { toast(shown); if (savesRefresh != null) savesRefresh.run(); });
        }).start();
    }

    private void exportSave(Uri uri) {
        final SaveSlots.Slot slot = exportSlot;
        exportSlot = null;
        new Thread(() -> {
            String message;
            try (OutputStream out = getContentResolver().openOutputStream(uri)) {
                SaveSlots.exportZip(slot, out);
                message = getString(R.string.saves_exported);
            } catch (java.io.IOException | RuntimeException e) {
                message = getString(R.string.saves_error, e.getMessage());
            }
            final String shown = message;
            handler.post(() -> toast(shown));
        }).start();
    }

    // ---- Cheats tab: the engine runs inside the core; this screen only shows its snapshot and queues changes ----
    private Runnable cheatsTick = () -> { };

    private static java.util.Map<String, String> parseState(String text) {
        java.util.Map<String, String> map = new java.util.HashMap<>();
        if (text == null) return map;
        for (String line : text.split("\n")) {
            int eq = line.indexOf('=');
            if (eq > 0) map.put(line.substring(0, eq), line.substring(eq + 1));
        }
        return map;
    }

    private void buildCheatsTab(LinearLayout content, int accent, java.util.function.BooleanSupplier visible) {
        final TextView status = new TextView(this);
        status.setTextColor(0xFFB5BDCB);
        status.setTextSize(13);
        content.addView(status);
        TextView warn = new TextView(this);
        warn.setText(R.string.cheats_warning);
        warn.setTextColor(0xFFF0C35E);
        warn.setTextSize(12);
        warn.setPadding(0, dp(6), 0, 0);
        content.addView(warn);
        final Button trophy = glassButton(trophyLockLabel(), false, accent);
        trophy.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_TROPHY_LOCK, !trophyLock()).apply();
            trophy.setText(trophyLockLabel());
            writeSettings();   // the core notices the new file within a couple of seconds
        });
        addRow(content, trophy);
        final Button trophyTest = glassButton(getString(R.string.trophy_test_button), false, accent);
        trophyTest.setOnClickListener(v -> {
            if (menuDialog != null) menuDialog.dismiss();   // the menu would cover the banner
            handler.postDelayed(() -> {
                boolean have = trophyInfo.load(gameRoot(), trpExtra());
                toast(have ? getString(R.string.trophy_icons_found2, trophyInfo.count(), trophyInfo.namedCount()) + "\n" + trophyInfo.fileList() : getString(R.string.trophy_icons_missing));
                trophyToast.show(getString(R.string.trophy_gold), getString(R.string.trophy_sample), false,
                        have && trophyInfo.get(1) != null ? trophyInfo.get(1).icon : null, "G");
                trophyToast.show(getString(R.string.trophy_platinum), getString(R.string.trophy_sample), false,
                        have && trophyInfo.get(0) != null ? trophyInfo.get(0).icon : null, "P");
                trophyToast.show(getString(R.string.trophy_blocked_title), getString(R.string.trophy_sample), true, null, "B");
            }, 300);
        });
        addRow(content, trophyTest);
        final Button trophyReset = glassButton(getString(R.string.trophy_reset_button, trophyCount()), false, accent);
        trophyReset.setOnClickListener(v -> confirmTrophyReset(trophyReset));
        addRow(content, trophyReset);
        final Button trophyIcons = glassButton(getString(R.string.trophy_pick_button), false, accent);
        trophyIcons.setOnClickListener(v -> {
            Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
            startActivityForResult(intent, PICK_TRP);
        });
        addRow(content, trophyIcons);
        TextView trophyNote = new TextView(this);
        trophyNote.setText(R.string.trophy_lock_note);
        trophyNote.setTextColor(0xFFB5BDCB);
        trophyNote.setTextSize(12);
        trophyNote.setPadding(0, 0, 0, dp(6));
        content.addView(trophyNote);

        final String[][] toggles = {
            {"hp_lock", getString(R.string.cheat_hp)}, {"sp_lock", getString(R.string.cheat_sp)},
            {"one_hit", getString(R.string.cheat_onehit)}, {"free_shop", getString(R.string.cheat_shop)}};
        final Button[] toggleButtons = new Button[toggles.length];
        for (int i = 0; i < toggles.length; i++) {
            final String name = toggles[i][0];
            toggleButtons[i] = glassButton(toggles[i][1], false, accent);
            toggleButtons[i].setOnClickListener(v -> {
                java.util.Map<String, String> now = parseState(NativeBridge.cheatsState());
                boolean on = "1".equals(now.get(name));
                cheatsResult(NativeBridge.cheatsSetToggle(name, !on));
            });
            addRow(content, toggleButtons[i]);
        }
        final Button exp = glassButton(getString(R.string.cheat_exp, 1), false, accent);
        exp.setOnClickListener(v -> {
            java.util.Map<String, String> now = parseState(NativeBridge.cheatsState());
            int cur = 1;
            try { cur = Integer.parseInt(now.get("exp")); } catch (RuntimeException ignored) { }
            cheatsResult(NativeBridge.cheatsSetExp(cur >= 1024 ? 1 : cur * 2));
        });
        addRow(content, exp);
        Button characters = glassButton(getString(R.string.cheat_characters), true, accent);
        characters.setOnClickListener(v -> showCharacters());
        addRow(content, characters);

        // General values (HL, Bonus Gauge, Cheat Shop ...) straight from the engine's field list.
        final java.util.List<String[]> fields = new java.util.ArrayList<>();
        final java.util.List<Button> fieldButtons = new java.util.ArrayList<>();
        for (String line : NativeBridge.cheatsFields(0).split("\n")) {
            String[] part = line.split("\\|");
            if (part.length < 4) continue;
            fields.add(part);
            final String[] f = part;
            Button b = glassButton(Labels.tr(f[1], appLang()), false, accent);
            b.setTextSize(14);
            b.setOnClickListener(v -> askCheatValue(f));
            fieldButtons.add(b);
            addRow(content, b);
        }
        Button off = glassButton(getString(R.string.cheat_off), false, 0xFFB3261E);
        off.setOnClickListener(v -> cheatsResult(NativeBridge.cheatsDisableAll()));
        addRow(content, off);

        final java.text.NumberFormat number = java.text.NumberFormat.getInstance();
        cheatsTick = new Runnable() {
            @Override public void run() {
                if (!visible.getAsBoolean()) return;
                java.util.Map<String, String> st = parseState(NativeBridge.cheatsState());
                boolean ok = "1".equals(st.get("ok")), ready = "1".equals(st.get("ready"));
                String line = ok ? getString(R.string.cheats_status, st.get("version") == null ? "?" : st.get("version"),
                        getString("1".equals(st.get("verified")) ? R.string.cheats_verified : R.string.cheats_unverified),
                        getString(ready ? R.string.cheats_ready : R.string.cheats_wait))
                        : getString(R.string.cheats_nocore);
                String detail = st.get("status");
                status.setText(detail == null || detail.isEmpty() ? line : line + "\n" + detail);
                for (int i = 0; i < toggles.length; i++) {
                    boolean on = "1".equals(st.get(toggles[i][0]));
                    toggleButtons[i].setText(toggles[i][1] + ":  " + getString(on ? R.string.cheat_on : R.string.cheat_off_label));
                    toggleButtons[i].setEnabled(ok);
                }
                String e = st.get("exp");
                exp.setText(getString(R.string.cheat_exp, e == null ? 1 : parseInt(e)));
                exp.setEnabled(ok);
                for (int i = 0; i < fields.size(); i++) {
                    String raw = st.get("g." + fields.get(i)[0]);
                    String shown = raw == null ? "-" : raw;
                    try { if (raw != null) shown = number.format(Long.parseLong(raw)); } catch (NumberFormatException ignored) { }
                    fieldButtons.get(i).setText(fields.get(i)[1] + ":  " + shown);
                    fieldButtons.get(i).setEnabled(ok && ready);
                }
                handler.postDelayed(this, 600);
            }
        };
        handler.post(cheatsTick);
    }

    private static int parseInt(String s) { try { return Integer.parseInt(s); } catch (RuntimeException e) { return 1; } }

    private void cheatsResult(int rc) {
        if (rc == -2) toast(getString(R.string.cheats_nocore));
        else if (rc < 0) toast(getString(R.string.cheats_refused));
    }

    private void askCheatValue(String[] field) {
        final android.widget.EditText input = new android.widget.EditText(this);
        input.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        input.setSingleLine(true);
        input.setTextColor(0xFFF2F4F8);
        input.setHint(field[2] + " - " + field[3]);
        glassPrompt(Labels.tr(field[1], appLang()), null, input, getString(android.R.string.ok), () -> {
            try { cheatsResult(NativeBridge.cheatsSetGeneral(field[0], Long.parseLong(input.getText().toString().trim()))); }
            catch (NumberFormatException e) { toast(getString(R.string.cheats_refused)); }
        });
    }

    // ---- Character editor (party list -> one unit's values; edits go through the engine's generation check) ----
    private android.app.Dialog charsDialog;
    private Runnable charsTick = () -> { };

    private android.app.Dialog darkDialog(LinearLayout root, int heightPercent) {
        final android.app.Dialog dialog = glassDialog(root);
        dialog.show();
        sizeDialog(dialog, heightPercent);
        return dialog;
    }

    private LinearLayout dialogColumn(String title) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(16), dp(20), dp(16));
        root.setBackground(launcherPanel());
        TextView t = new TextView(this);
        t.setText(title);
        t.setTextColor(0xFFF2F4F8);
        t.setTextSize(20);
        t.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(t);
        return root;
    }

    private void showCharacters() {
        final int accent = 0xFFD9A648;
        java.util.Map<String, String> st = parseState(NativeBridge.cheatsState());
        if (!"1".equals(st.get("ok")) || !"1".equals(st.get("ready"))) { toast(getString(R.string.cheats_wait)); return; }
        LinearLayout root = dialogColumn(getString(R.string.cheat_characters));
        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(list);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        lp.topMargin = dp(8);
        root.addView(scroll, lp);
        Button back = glassButton(getString(R.string.saves_back), true, accent);
        addRow(root, back);
        int count = parseInt(st.get("party"));
        for (int i = 0; i < count; i++) {
            String[] p = (st.get("p." + i) == null ? "?|0|0" : st.get("p." + i)).split("\\|");
            final int unit = i;
            Button b = glassButton(p[0] + "   Lv " + (p.length > 1 ? p[1] : "?"), false, accent);
            b.setOnClickListener(v -> showCharacter(unit, p[0]));
            addRow(list, b);
        }
        final android.app.Dialog dialog = darkDialog(root, 85);
        charsDialog = dialog;
        back.setOnClickListener(v -> dialog.dismiss());
        back.requestFocus();
    }

    private void showCharacter(int unit, String name) {
        final int accent = 0xFFD9A648;
        LinearLayout root = dialogColumn(name);
        final TextView note = new TextView(this);
        note.setTextColor(0xFFB5BDCB);
        note.setTextSize(12);
        root.addView(note);
        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(list);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        lp.topMargin = dp(8);
        root.addView(scroll, lp);
        Button back = glassButton(getString(R.string.saves_back), true, accent);
        addRow(root, back);

        final java.util.List<String[]> fields = new java.util.ArrayList<>();
        final java.util.List<Button> buttons = new java.util.ArrayList<>();
        for (String line : NativeBridge.cheatsFields(1).split("\n")) {
            String[] part = line.split("\\|");
            if (part.length < 4) continue;
            fields.add(part);
            final String[] f = part;
            Button b = glassButton(Labels.tr(f[1], appLang()), false, accent);
            b.setTextSize(14);
            b.setOnClickListener(v -> {
                java.util.Map<String, String> now = parseState(NativeBridge.cheatsState());
                long gen = 0;
                try { gen = Long.parseUnsignedLong(now.get("gen")); } catch (RuntimeException ignored) { }
                askCharValue(unit, f, gen);
            });
            buttons.add(b);
            addRow(list, b);
        }
        NativeBridge.cheatsSelectUnit(unit);
        final android.app.Dialog dialog = darkDialog(root, 90);
        back.setOnClickListener(v -> dialog.dismiss());
        final java.text.NumberFormat number = java.text.NumberFormat.getInstance();
        handler.removeCallbacks(charsTick);
        charsTick = new Runnable() {
            @Override public void run() {
                if (!dialog.isShowing()) return;
                java.util.Map<String, String> st = parseState(NativeBridge.cheatsState());
                boolean ready = "1".equals(st.get("ready")) && String.valueOf(unit).equals(st.get("unit"));
                note.setText(ready ? getString(R.string.cheat_char_hint) : getString(R.string.cheats_wait));
                for (int i = 0; i < fields.size(); i++) {
                    String raw = st.get("c." + fields.get(i)[0]);
                    String shown = raw == null ? "-" : raw;
                    try { if (raw != null) shown = number.format(Long.parseUnsignedLong(raw)); } catch (NumberFormatException ignored) { }
                    buttons.get(i).setText(fields.get(i)[1] + ":  " + shown);
                    buttons.get(i).setEnabled(ready);
                }
                handler.postDelayed(this, 700);
            }
        };
        handler.post(charsTick);
        back.requestFocus();
    }

    private void askCharValue(int unit, String[] field, long generation) {
        final android.widget.EditText input = new android.widget.EditText(this);
        input.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        input.setSingleLine(true);
        input.setTextColor(0xFFF2F4F8);
        input.setHint(field[2] + " - " + field[3]);
        glassPrompt(Labels.tr(field[1], appLang()), null, input, getString(android.R.string.ok), () -> {
            try { cheatsResult(NativeBridge.cheatsSetCharacter(unit, field[0], Long.parseLong(input.getText().toString().trim()), generation)); }
            catch (NumberFormatException e) { toast(getString(R.string.cheats_refused)); }
        });
    }

    private String tcModeLabel() {
        return getString(R.string.tc_mode, getString(tcMode() == 0 ? R.string.tc_auto : tcMode() == 1 ? R.string.tc_always : R.string.tc_never));
    }

    private void buildControlsTab(LinearLayout content, int accent) {
        TextView note = new TextView(this);
        note.setText(R.string.tc_note);
        note.setTextColor(0xFFB5BDCB);
        note.setTextSize(13);
        content.addView(note);
        final Button mode = glassButton(tcModeLabel(), false, accent);
        final Button size = glassButton(getString(R.string.tc_size, tcSize()), false, accent);
        final Button alpha = glassButton(getString(R.string.tc_alpha, tcAlpha()), false, accent);
        final Button haptic = glassButton(getString(tcHaptic() ? R.string.tc_haptic_on : R.string.tc_haptic_off), false, accent);
        final Button left = glassButton(getString(tcLeftStick() ? R.string.tc_left_stick : R.string.tc_left_dpad), false, accent);
        final Button right = glassButton(getString(tcRightStick() ? R.string.tc_right_on : R.string.tc_right_off), false, accent);
        mode.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_TC_MODE, (tcMode() + 1) % 3).apply();
            mode.setText(tcModeLabel());
        });
        size.setOnClickListener(v -> {
            int next = 0;
            for (int i = 0; i < TC_SIZES.length; i++) if (TC_SIZES[i] == tcSize()) next = (i + 1) % TC_SIZES.length;
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_TC_SIZE, TC_SIZES[next]).apply();
            size.setText(getString(R.string.tc_size, tcSize()));
            applyTouchSettings();
        });
        alpha.setOnClickListener(v -> {
            int next = 0;
            for (int i = 0; i < TC_ALPHAS.length; i++) if (TC_ALPHAS[i] == tcAlpha()) next = (i + 1) % TC_ALPHAS.length;
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_TC_ALPHA, TC_ALPHAS[next]).apply();
            alpha.setText(getString(R.string.tc_alpha, tcAlpha()));
            applyTouchSettings();
        });
        haptic.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_TC_HAPTIC, !tcHaptic()).apply();
            haptic.setText(getString(tcHaptic() ? R.string.tc_haptic_on : R.string.tc_haptic_off));
            applyTouchSettings();
        });
        left.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_TC_LSTICK, !tcLeftStick()).apply();
            left.setText(getString(tcLeftStick() ? R.string.tc_left_stick : R.string.tc_left_dpad));
            applyTouchSettings();
        });
        right.setOnClickListener(v -> {
            getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_TC_RSTICK, !tcRightStick()).apply();
            right.setText(getString(tcRightStick() ? R.string.tc_right_on : R.string.tc_right_off));
            applyTouchSettings();
        });
        addRow(content, mode); addRow(content, size); addRow(content, alpha);
        addRow(content, haptic); addRow(content, left); addRow(content, right);
    }

    private void showGameMenu(boolean inGame) {
        if (gameMenu != null && gameMenu.isShowing()) return;
        releaseGameInput();   // key releases now go to the dialog, so nothing may stay held in the game
        final int accent = 0xFFD9A648;
        final LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20), dp(16), dp(20), dp(16));
        root.setBackground(launcherPanel());
        TextView title = new TextView(this);
        title.setText(inGame ? R.string.menu_title : R.string.home_settings);
        title.setTextColor(0xFFF2F4F8);
        title.setTextSize(22);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(title);

        final LinearLayout tabs = new LinearLayout(this);
        tabs.setOrientation(LinearLayout.HORIZONTAL);
        root.addView(tabs, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        final android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        final LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(content);
        LinearLayout.LayoutParams scrollLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f);
        scrollLp.topMargin = dp(8);
        root.addView(scroll, scrollLp);   // only the options scroll; the Resume button below always stays visible
        final Button resume = glassButton(getString(R.string.menu_resume), true, accent);
        resume.setMinimumHeight(dp(40));
        addRow(root, resume);

        final android.app.Dialog dialog = new android.app.Dialog(this, android.R.style.Theme_Material_Dialog_NoActionBar);
        menuDialog = dialog;
        gameMenu = dialog;
        final int[] tabNames = {R.string.tab_video, R.string.tab_filters, R.string.tab_controls, R.string.tab_saves, R.string.tab_cheats, R.string.nav_trophies, R.string.tab_system};
        final int tabCount = inGame ? 7 : 4;
        final Button[] tabButtons = new Button[tabCount];
        final int[] current = {0};
        final Runnable[] fill = new Runnable[1];

        fill[0] = () -> {
            content.removeAllViews();
            handler.removeCallbacks(cheatsTick);
            for (int i = 0; i < tabCount; i++) {
                Button t = tabButtons[i];
                if (i == current[0]) setCandy(t, 0xFFD9A648, 0xFF9A6D1B); else setCandy(t, 0xFF2E3442, 0xFF1B1F29);
            }
            if (current[0] == 0) {
                Button resolution = glassButton(resolutionLabel(), false, accent);
                Button outRes = glassButton(outResLabel(), false, accent);
                Button upscaler = glassButton(upscalerLabel(), false, accent);
                Button fitBtn = glassButton(fitLabel(), false, accent);
                Button fpsCapBtn = glassButton(fpsCapLabel(), false, accent);
                Button speedBtn = glassButton(speedLabel(), false, accent);
                Button vsyncBtn = glassButton(vsyncLabel(), false, accent);
                Button fps = glassButton(fpsLabel(), false, accent);
                Button fpsPos = glassButton(fpsPosLabel(), false, accent);
                Button early = glassButton(earlyLabel(), false, accent);
                Button mouse = glassButton(mouseLabel(), false, accent);
                Button movies = glassButton(moviesLabel(), false, accent);
                Button gtext = glassButton(gameTextLabel(), false, accent);
                resolution.setOnClickListener(v -> {
                    int next = 0;
                    for (int i = 0; i < SCALES.length; i++) if (SCALES[i] == scalePct()) next = (i + 1) % SCALES.length;
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_SCALE, SCALES[next]).apply();
                    resolution.setText(resolutionLabel());
                    applyBufferSize();
                    writeSettings();
                });
                outRes.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_OUTRES, (outResMode() + 1) % 4).apply();
                    outRes.setText(outResLabel());
                    applyBufferSize();
                    writeSettings();
                });
                upscaler.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_UPSCALER, (upscalerMode() + 1) % 3).apply();
                    upscaler.setText(upscalerLabel());
                    applyBufferSize();
                    writeSettings();
                });
                fitBtn.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FIT, (fitMode() + 1) % 3).apply();
                    fitBtn.setText(fitLabel());
                    writeSettings();
                });
                fpsCapBtn.setOnClickListener(v -> {
                    int next = 0;
                    for (int i = 0; i < FPS_CAPS.length; i++) if (FPS_CAPS[i] == fpsCap()) next = (i + 1) % FPS_CAPS.length;
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FPS_CAP, FPS_CAPS[next]).apply();
                    fpsCapBtn.setText(fpsCapLabel());
                    writeSettings();
                });
                speedBtn.setOnClickListener(v -> {
                    int next = 0;
                    for (int i = 0; i < SPEEDS.length; i++) if (SPEEDS[i] == speedPct()) next = (i + 1) % SPEEDS.length;
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_SPEED, SPEEDS[next]).apply();
                    speedBtn.setText(speedLabel());
                    writeSettings();
                });
                vsyncBtn.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_VSYNC, !vsyncEnabled()).apply();
                    vsyncBtn.setText(vsyncLabel());
                    writeSettings();
                });
                fps.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FPS_MODE, (fpsMode() + 1) % 3).apply();
                    fps.setText(fpsLabel());
                    writeSettings();   // the core notices the new file within a couple of seconds
                });
                fpsPos.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(KEY_FPS_POS, (fpsPos() + 1) % 4).apply();
                    fpsPos.setText(fpsPosLabel());
                    writeSettings();
                });
                early.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_EARLY, !earlyFlip()).apply();
                    early.setText(earlyLabel());
                    writeSettings();
                });
                mouse.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_MOUSE, !mouseEnabled()).apply();
                    mouse.setText(mouseLabel());
                    writeSettings();
                });
                movies.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_SKIP_MOVIES, !skipMovies()).apply();
                    movies.setText(moviesLabel());
                    writeSettings();
                });
                gtext.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_GAME_TEXT, !gameTextPt()).apply();
                    gtext.setText(gameTextLabel());
                    writeSettings();
                    if (coreStarted) toast(getString(R.string.game_text_restart));
                });
                addRow(content, resolution); addRow(content, outRes); addRow(content, upscaler); addRow(content, fitBtn); addRow(content, fpsCapBtn);
                addRow(content, speedBtn); addRow(content, vsyncBtn); addRow(content, fps); addRow(content, fpsPos);
                addRow(content, early); addRow(content, mouse); addRow(content, movies); addRow(content, gtext);
                final Button perf = glassButton(perfLabel(), false, accent);
                perf.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_PERF, !perfMode()).apply();
                    perf.setText(perfLabel());
                    writeSettings();   // applied by the running game within a couple of seconds
                });
                addRow(content, perf);
                final Button diag = glassButton(diagLabel(), false, accent);
                diag.setOnClickListener(v -> {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putBoolean(KEY_DIAG, !diagMode()).apply();
                    diag.setText(diagLabel());
                    writeSettings();
                });
                addRow(content, diag);
                final Button gpuDriver = glassButton(gpuDriverLabel(), false, accent);
                gpuDriver.setOnClickListener(v -> {
                    java.util.List<String> options = new java.util.ArrayList<>();
                    options.add("");
                    options.addAll(installedDrivers());
                    int next = (options.indexOf(gpuDriverId()) + 1) % options.size();
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_GPU_DRIVER, options.get(next)).apply();
                    gpuDriver.setText(gpuDriverLabel());
                    toast(getString(R.string.gpu_driver_restart));
                });
                addRow(content, gpuDriver);
                final Button gpuImport = glassButton(getString(R.string.gpu_driver_import), false, accent);
                gpuImport.setOnClickListener(v -> {
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                    startActivityForResult(intent, PICK_GPU_DRIVER);
                });
                addRow(content, gpuImport);
                // Remove the chosen driver: first tap arms, a second tap within 4 s deletes (no dialog needed).
                final Button gpuRemove = glassButton(getString(R.string.gpu_driver_remove), false, accent);
                final long[] armedAt = {0};
                gpuRemove.setOnClickListener(v -> {
                    String id = gpuDriverId();
                    if (id.isEmpty()) { toast(getString(R.string.gpu_driver_none_selected)); return; }
                    long now = android.os.SystemClock.elapsedRealtime();
                    if (now - armedAt[0] > 4000) {
                        armedAt[0] = now;
                        gpuRemove.setText(getString(R.string.gpu_driver_remove_confirm, id));
                        gpuRemove.postDelayed(() -> gpuRemove.setText(R.string.gpu_driver_remove), 4000);
                        return;
                    }
                    armedAt[0] = 0;
                    deleteTree(new File(driversDir(), id));
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putString(KEY_GPU_DRIVER, "").apply();
                    gpuRemove.setText(R.string.gpu_driver_remove);
                    gpuDriver.setText(gpuDriverLabel());
                    toast(getString(R.string.gpu_driver_removed, id));
                });
                addRow(content, gpuRemove);
                TextView gpuNote = new TextView(this);
                gpuNote.setText(R.string.gpu_driver_note);
                gpuNote.setTextColor(0xFFB5BDCB);
                gpuNote.setTextSize(12);
                content.addView(gpuNote);
            } else if (current[0] == 1) {
                final Button[] rows = new Button[FILTER_KEYS.length];
                for (int i = 0; i < FILTER_KEYS.length; i++) {
                    final String key = FILTER_KEYS[i];
                    final int index = i;
                    rows[i] = glassButton(filterLabel(key), false, accent);
                    rows[i].setOnClickListener(v -> {
                        int max = key.equals("aa") ? 1 : 3;
                        getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt("f_" + key, (filterLevel(key) + 1) % (max + 1)).apply();
                        rows[index].setText(filterLabel(key));
                        writeSettings();
                    });
                    addRow(content, rows[i]);
                }
                Button reset = glassButton(getString(R.string.filters_reset), false, accent);
                reset.setOnClickListener(v -> {
                    SharedPreferences.Editor e = getSharedPreferences(PREFS, MODE_PRIVATE).edit();
                    for (String key : FILTER_KEYS) e.putInt("f_" + key, 0);
                    e.apply();
                    for (int i = 0; i < FILTER_KEYS.length; i++) rows[i].setText(filterLabel(FILTER_KEYS[i]));
                    writeSettings();
                });
                addRow(content, reset);
            } else if (current[0] == 2) {
                buildControlsTab(content, accent);
            } else if (inGame && current[0] == 3) {
                TextView note = new TextView(this);
                note.setText(R.string.saves_ingame_note);
                note.setTextColor(0xFFB5BDCB);
                note.setTextSize(13);
                content.addView(note);
                Button open = glassButton(getString(R.string.saves_button), true, accent);
                open.setOnClickListener(v -> showSaves());
                addRow(content, open);
            } else if (inGame && current[0] == 4) {
                buildCheatsTab(content, accent, () -> dialog.isShowing() && current[0] == 4);
            } else if ((inGame && current[0] == 5) || (!inGame && current[0] == 3)) {
                populateTrophyGallery(content, fill[0], () -> dialog.isShowing() && ((inGame && current[0] == 5) || (!inGame && current[0] == 3)));
            } else {
                Button language = glassButton(langLabel(), false, accent);
                language.setOnClickListener(v -> { dialog.dismiss(); cycleLanguage(); });
                addRow(content, language);
                Button diagnostics = glassButton(getString(R.string.menu_diagnostics), false, accent);
                Button quit = glassButton(getString(R.string.menu_quit), false, 0xFFB3261E);
                diagnostics.setOnClickListener(v -> { dialog.dismiss(); panelView.setVisibility(View.VISIBLE); });
                final boolean[] armed = {false};
                quit.setOnClickListener(v -> {
                    if (!armed[0]) {
                        armed[0] = true;
                        quit.setText(R.string.menu_quit_confirm);
                        setCandy(quit, 0xFFFF6A5E, 0xFFB3261E);
                        return;
                    }
                    quitGame(dialog, root);
                });
                addRow(content, diagnostics); addRow(content, quit);
            }
        };
        for (int i = 0; i < tabCount; i++) {
            final int index = i;
            Button t = glassButton(getString(tabNames[inGame ? i : (i == 3 ? 5 : i)]), false, accent);
            t.setSingleLine(true);
            t.setTextSize(12f);
            t.setPadding(dp(2), dp(4), dp(2), dp(8));
            t.setOnClickListener(v -> { current[0] = index; fill[0].run(); });
            tabButtons[i] = t;
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(48), 1f);   // same height for every tab
            lp.topMargin = dp(10);
            lp.rightMargin = i < tabCount - 1 ? dp(5) : 0;
            tabs.addView(t, lp);
        }
        fill[0].run();
        resume.setOnClickListener(v -> dialog.dismiss());
        dialog.setContentView(root);
        dialog.setOnDismissListener(d -> { handler.removeCallbacks(cheatsTick); if (gameMenu == dialog) gameMenu = null; });
        android.view.Window window = dialog.getWindow();
        if (window != null) {
            window.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(Color.TRANSPARENT));
            window.setDimAmount(0.45f);
            if (android.os.Build.VERSION.SDK_INT >= 31) {   // real frosted glass where the system supports it
                window.addFlags(android.view.WindowManager.LayoutParams.FLAG_BLUR_BEHIND);
                window.getAttributes().setBlurBehindRadius(24);
            }
        }
        dialog.show();
        if (window != null) {
            android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
            window.setLayout(Math.min(dp(640), dm.widthPixels * 92 / 100), dm.heightPixels * 92 / 100);
        }
        tabButtons[0].requestFocus();
    }

    // Same order as the Windows build: stop new save/load operations, wait until none is being written, then end the process
    // (the game's own threads cannot be joined, so the process itself is what closes).
    private void quitGame(android.app.Dialog dialog, LinearLayout column) {
        column.removeAllViews();
        TextView saving = new TextView(this);
        saving.setText(R.string.menu_quitting);
        saving.setTextColor(0xFFF2F4F8);
        saving.setTextSize(18);
        column.addView(saving);
        dialog.setCancelable(false);
        final int[] tries = {0};
        handler.post(new Runnable() {
            @Override public void run() {
                int state = NativeBridge.requestStop();
                if (state != 0 || ++tries[0] > 120) {   // quiet, an older core without the gate, or ~30 s of waiting
                    finishAndRemoveTask();
                    android.os.Process.killProcess(android.os.Process.myPid());
                    return;
                }
                handler.postDelayed(this, 250);
            }
        });
    }

    @Override
    public void onBackPressed() {
        if (coreStarted) {
            toggleLauncherOverlay();
            return;
        }
        super.onBackPressed();
    }

    private View launcherSelected = null;
    private int launcherAxisDir = 0;
    private long launcherAxisAt = 0;

    private boolean isInsideView(View v, View root) {
        if (v == null || root == null) return false;
        android.view.ViewParent p = v.getParent();
        if (v == root) return true;
        while (p instanceof View) {
            if (p == root) return true;
            p = p.getParent();
        }
        return false;
    }

    private void setLauncherSelected(View v) {
        if (launcherSelected != null && launcherSelected != v) launcherSelected.setSelected(false);
        launcherSelected = v;
        if (v != null) {
            v.setSelected(true);
            v.requestFocus();
            if (contentScroll != null && isInsideView(v, contentPane)) {
                android.graphics.Rect r = new android.graphics.Rect(0, 0, v.getWidth(), v.getHeight());
                contentScroll.requestChildRectangleOnScreen(contentPane, r, false);
                v.requestRectangleOnScreen(r, false);
            }
        }
    }

    private View firstFocusableChild(android.view.ViewGroup group) {
        if (group == null) return null;
        for (int i = 0; i < group.getChildCount(); i++) {
            View c = group.getChildAt(i);
            if (c.getVisibility() != View.VISIBLE) continue;
            if (c.isFocusable() && c.isEnabled() && c.isClickable()) return c;
            if (c instanceof android.view.ViewGroup) {
                View sub = firstFocusableChild((android.view.ViewGroup) c);
                if (sub != null) return sub;
            }
        }
        return null;
    }

    private void launcherNav(int dir) {
        if (panelView == null || panelView.getVisibility() != View.VISIBLE) return;
        View cur = launcherSelected;
        if (cur == null || !cur.isAttachedToWindow() || cur.getVisibility() != View.VISIBLE || !isInsideView(cur, panelView)) {
            cur = getCurrentFocus();
        }
        if (cur == null || !cur.isAttachedToWindow() || cur.getVisibility() != View.VISIBLE || !isInsideView(cur, panelView)) {
            View fb = sideTabs.get(activeTab);
            setLauncherSelected(fb != null ? fb : sidePlayBtn);
            return;
        }
        View next = cur.focusSearch(dir);
        if (next != null && next != cur && isInsideView(next, panelView)) {
            setLauncherSelected(next);
            return;
        }
        // Clean cross-column jumps between sidebar and right panel.
        if (dir == View.FOCUS_RIGHT && !isInsideView(cur, contentPane) && contentScroll != null && contentScroll.getVisibility() == View.VISIBLE) {
            View first = firstFocusableChild(contentPane);
            if (first != null) setLauncherSelected(first);
        } else if (dir == View.FOCUS_LEFT && isInsideView(cur, contentPane)) {
            View tb = sideTabs.get(activeTab);
            if (tb != null) setLauncherSelected(tb);
        }
    }

    private void launcherClickSelected() {
        View cur = launcherSelected;
        if (cur == null || !cur.isAttachedToWindow() || !isInsideView(cur, panelView)) cur = getCurrentFocus();
        if (cur != null && cur.isAttachedToWindow() && cur.isEnabled() && cur.isClickable() && isInsideView(cur, panelView)) {
            cur.performClick();
        } else {
            View fb = sideTabs.get(activeTab);
            setLauncherSelected(fb != null ? fb : sidePlayBtn);
        }
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        final int code = event.getKeyCode();
        final boolean launcherOpen = panelView != null && panelView.getVisibility() == View.VISIBLE;
        if (launcherOpen) {
            if (!building && !importing && event.getAction() == KeyEvent.ACTION_DOWN) {
                if (code == KeyEvent.KEYCODE_DPAD_UP) { launcherNav(View.FOCUS_UP); return true; }
                if (code == KeyEvent.KEYCODE_DPAD_DOWN) { launcherNav(View.FOCUS_DOWN); return true; }
                if (code == KeyEvent.KEYCODE_DPAD_LEFT) { launcherNav(View.FOCUS_LEFT); return true; }
                if (code == KeyEvent.KEYCODE_DPAD_RIGHT) { launcherNav(View.FOCUS_RIGHT); return true; }
                if (event.getRepeatCount() == 0) {
                    if (code == KeyEvent.KEYCODE_BUTTON_A || code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER) {
                        launcherClickSelected();
                        return true;
                    }
                    if (code == KeyEvent.KEYCODE_BUTTON_START) {
                        onPrimaryAction();
                        return true;
                    }
                    if (code == KeyEvent.KEYCODE_BUTTON_L1 || code == KeyEvent.KEYCODE_BUTTON_R1) {
                        int cur = 0;
                        for (int i = 0; i < LAUNCHER_TABS.length; i++) if (LAUNCHER_TABS[i].equals(activeTab)) cur = i;
                        int next = (cur + (code == KeyEvent.KEYCODE_BUTTON_R1 ? 1 : LAUNCHER_TABS.length - 1)) % LAUNCHER_TABS.length;
                        activeTab = LAUNCHER_TABS[next];
                        refreshLauncher();
                        setLauncherSelected(sideTabs.get(activeTab));
                        return true;
                    }
                    if (code == KeyEvent.KEYCODE_BUTTON_B) {
                        if (!"home".equals(activeTab)) {
                            activeTab = "home";
                            refreshLauncher();
                            setLauncherSelected(sideTabs.get("home"));
                            return true;
                        } else if (coreStarted) {
                            panelView.setVisibility(View.GONE);
                            return true;
                        }
                    }
                }
            }
            if (code == KeyEvent.KEYCODE_DPAD_UP || code == KeyEvent.KEYCODE_DPAD_DOWN
                    || code == KeyEvent.KEYCODE_DPAD_LEFT || code == KeyEvent.KEYCODE_DPAD_RIGHT
                    || code == KeyEvent.KEYCODE_BUTTON_A || code == KeyEvent.KEYCODE_BUTTON_B
                    || code == KeyEvent.KEYCODE_BUTTON_L1 || code == KeyEvent.KEYCODE_BUTTON_R1
                    || code == KeyEvent.KEYCODE_BUTTON_START) {
                return true;
            }
            return super.dispatchKeyEvent(event);
        }
        int bit = mask(code);
        if (bit == 0) return super.dispatchKeyEvent(event);
        if (event.getAction() == KeyEvent.ACTION_DOWN) buttons |= bit;
        else if (event.getAction() == KeyEvent.ACTION_UP) buttons &= ~bit;
        if (coreStarted && (buttons & (16384 | 32768)) == (16384 | 32768)) {   // L3 + R3: toggle launcher overlay (no duplicate in-game menu)
            toggleLauncherOverlay();
            return true;
        }
        if (tpVisible && event.getAction() == KeyEvent.ACTION_DOWN) {
            int total = Math.max(1, tpLastCount + 1);
            if (code == KeyEvent.KEYCODE_DPAD_UP) {
                tpFallbackCursor = (tpFallbackCursor + total - 1) % total;
                handler.post(this::pollTrophyPreview);
            } else if (code == KeyEvent.KEYCODE_DPAD_DOWN) {
                tpFallbackCursor = (tpFallbackCursor + 1) % total;
                handler.post(this::pollTrophyPreview);
            }
        }
        pushInput();
        return true;
    }

    @Override
    public boolean dispatchGenericMotionEvent(MotionEvent event) {
        if ((event.getSource() & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK
                && event.getAction() == MotionEvent.ACTION_MOVE) {
            float sx = event.getAxisValue(MotionEvent.AXIS_X), sy = event.getAxisValue(MotionEvent.AXIS_Y);
            float hx = event.getAxisValue(MotionEvent.AXIS_HAT_X), hy = event.getAxisValue(MotionEvent.AXIS_HAT_Y);
            if (panelView != null && panelView.getVisibility() == View.VISIBLE) {
                float dx = Math.abs(hx) > 0.5f ? hx : (Math.abs(sx) > 0.5f ? sx : 0f);
                float dy = Math.abs(hy) > 0.5f ? hy : (Math.abs(sy) > 0.5f ? sy : 0f);
                int dir = 0;
                if (Math.abs(dy) >= Math.abs(dx) && Math.abs(dy) > 0.5f) dir = dy < 0 ? View.FOCUS_UP : View.FOCUS_DOWN;
                else if (Math.abs(dx) > 0.5f) dir = dx < 0 ? View.FOCUS_LEFT : View.FOCUS_RIGHT;
                long now = android.os.SystemClock.uptimeMillis();
                if (dir == 0) {
                    launcherAxisDir = 0;
                } else if (dir != launcherAxisDir || now - launcherAxisAt >= 220) {
                    launcherAxisDir = dir;
                    launcherAxisAt = now;
                    if (!building && !importing) launcherNav(dir);
                }
                return true;
            }
            lx = dead(sx);
            ly = dead(sy);
            rx = dead(event.getAxisValue(MotionEvent.AXIS_Z));
            ry = dead(event.getAxisValue(MotionEvent.AXIS_RZ));
            hat = (hx < -0.5f ? 4096 : 0) | (hx > 0.5f ? 8192 : 0) | (hy < -0.5f ? 1024 : 0) | (hy > 0.5f ? 2048 : 0);
            int hatDir = hy < -0.5f ? -1 : hy > 0.5f ? 1 : 0;
            if (tpVisible && hatDir != 0 && hatDir != tpLastHatDir) {
                int total = Math.max(1, tpLastCount + 1);
                tpFallbackCursor = (tpFallbackCursor + total + hatDir) % total;
                handler.post(this::pollTrophyPreview);
            }
            tpLastHatDir = hatDir;
            pushInput();
            return true;
        }
        return super.dispatchGenericMotionEvent(event);
    }

    private static float dead(float value) {
        return Math.abs(value) < 0.15f ? 0f : value;
    }

    private void updateSecondScreen() {
        Display[] list = displays.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION);
        if (second != null && (list.length == 0 || second.getDisplay().getDisplayId() != list[0].getDisplayId())) {
            second.dismiss();
            second = null;
        }
        if (second == null && list.length > 0) {
            second = new SecondScreen(this, list[0]);
            second.show();
        }
    }

    @Override public void onDisplayAdded(int id) { updateSecondScreen(); }
    @Override public void onDisplayRemoved(int id) { updateSecondScreen(); }
    @Override public void onDisplayChanged(int id) {}

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (!coreRunning && intent != null) setIntent(intent);
        if (coreRunning) { coreStarted = true; panelView.setVisibility(View.GONE); }   // launcher icon while the game runs
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(refresh);
        displays.unregisterDisplayListener(this);
        if (second != null) second.dismiss();
        super.onDestroy();
    }

    @Override
    public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                    | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                    | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }
}
