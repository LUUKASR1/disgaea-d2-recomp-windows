package org.disgaead2.port;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;
import java.io.ByteArrayOutputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Release notes bundled in assets/novidades.json with optional daily check against the GitHub repository. */
final class Novidades {
    static final String REPO = "LUUKASR1/disgaea-d2-recomp-windows";
    static final String PAGINA = "https://github.com/" + REPO + "/releases";
    private static final String URL_JSON = "https://raw.githubusercontent.com/" + REPO + "/main/android/novidades.json";
    private static final long DIA_MS = 24L * 3600 * 1000;

    static final class Versao {
        String nome, data;
        int codigo;
        final List<String> notas = new ArrayList<>();
    }

    private final Context ctx;
    private final SharedPreferences prefs;
    final int instalada;
    static volatile boolean procurando;

    Novidades(Context ctx) {
        this.ctx = ctx.getApplicationContext();
        this.prefs = this.ctx.getSharedPreferences("d2_novidades", Context.MODE_PRIVATE);
        int v = 0;
        try {
            v = this.ctx.getPackageManager().getPackageInfo(this.ctx.getPackageName(), 0).versionCode;
        } catch (Exception ignored) { }
        this.instalada = v;
    }

    boolean aoAbrir() { return prefs.getBoolean("ao_abrir", true); }
    void aoAbrir(boolean v) { prefs.edit().putBoolean("ao_abrir", v).apply(); }
    long ultima() { return prefs.getLong("ultima", 0); }

    boolean naHora() {
        long d = System.currentTimeMillis() - prefs.getLong("tentativa", 0);
        return aoAbrir() && (d < 0 || d > DIA_MS);
    }

    List<Versao> lista(String langKey) {
        List<Versao> app = new ArrayList<>();
        List<Versao> rede = new ArrayList<>();
        try (InputStream is = ctx.getAssets().open("novidades.json")) {
            app = parse(readAll(is), langKey);
        } catch (IOException | JSONException e) {
            Log.w("DisgaeaD2", "novidades asset: " + e.getMessage());
        }
        String cached = prefs.getString("json", null);
        if (cached != null) {
            try {
                rede = parse(cached, langKey);
            } catch (JSONException ignored) { }
        }
        return !rede.isEmpty() && (app.isEmpty() || rede.get(0).codigo > app.get(0).codigo) ? rede : app;
    }

    Versao nova(String langKey) {
        List<Versao> l = lista(langKey);
        return !l.isEmpty() && l.get(0).codigo > instalada ? l.get(0) : null;
    }

    void procura(String langKey) throws IOException {
        prefs.edit().putLong("tentativa", System.currentTimeMillis()).apply();
        HttpURLConnection conn = (HttpURLConnection) new URL(URL_JSON).openConnection();
        try {
            conn.setConnectTimeout(8000);
            conn.setReadTimeout(8000);
            conn.setUseCaches(false);
            int rc = conn.getResponseCode();
            if (rc == 404) throw new FileNotFoundException();
            if (rc != 200) throw new IOException("HTTP " + rc);
            String body;
            try (InputStream is = conn.getInputStream()) {
                body = readAll(is);
            }
            if (parse(body, langKey).isEmpty()) throw new IOException("novidades.json");
            prefs.edit().putString("json", body).putLong("ultima", System.currentTimeMillis()).apply();
        } catch (JSONException e) {
            throw new IOException("novidades.json");
        } finally {
            conn.disconnect();
        }
    }

    static String deviceLangKey() {
        String l = Locale.getDefault().getLanguage();
        if ("pt".equals(l)) return "pt-BR";
        if ("es".equals(l)) return "es";
        if ("ja".equals(l)) return "ja";
        return "en";
    }

    private static List<Versao> parse(String json, String langKey) throws JSONException {
        List<Versao> out = new ArrayList<>();
        JSONArray arr = new JSONObject(json).getJSONArray("versoes");
        for (int i = 0; i < arr.length() && i < 50; i++) {
            JSONObject o = arr.getJSONObject(i);
            JSONObject notasObj = o.getJSONObject("notas");
            Versao v = new Versao();
            v.nome = o.getString("versao");
            v.codigo = o.getInt("codigo");
            v.data = o.optString("data");
            JSONArray notes = notasObj.optJSONArray(langKey);
            if (notes == null) notes = notasObj.optJSONArray("en");
            if (notes == null) notes = notasObj.optJSONArray("pt-BR");
            if (notes != null) {
                for (int j = 0; j < notes.length(); j++) v.notas.add(notes.getString(j));
            }
            out.add(v);
        }
        out.sort((a, b) -> Integer.compare(b.codigo, a.codigo));
        return out;
    }

    private static String readAll(InputStream is) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        for (int n; (n = is.read(buf)) > 0; ) {
            out.write(buf, 0, n);
            if (out.size() > 256 << 10) throw new IOException("novidades.json");
        }
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }
}
