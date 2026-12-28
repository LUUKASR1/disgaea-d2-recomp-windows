package org.disgaead2.port;

import android.content.Context;
import android.util.Log;
import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** Extracts ferramentas.zip and runs montar.py on device to compile libd2game.so and PT-BR translation. */
final class Montagem {
    interface Listener {
        void onProgress(int permille, String phase, String detail);
    }

    static final class BuildException extends IOException {
        final String key;
        BuildException(String key, String message) {
            super(message);
            this.key = key;
        }
    }

    private final Context ctx;
    final File filesDir;
    final File extDir;
    final File ferrDir;
    final File workDir;
    final File gameSo;
    final File runtimeSo;
    final File legacyCoreSo;
    final File traducaoDir;
    final File updatesDir;
    volatile boolean cancelar;
    private volatile Process processo;

    Montagem(Context ctx) {
        this.ctx = ctx.getApplicationContext();
        this.filesDir = this.ctx.getFilesDir();
        File ext = this.ctx.getExternalFilesDir(null);
        this.extDir = ext != null ? ext : this.filesDir;
        this.ferrDir = new File(filesDir, "ferr");
        this.workDir = new File(filesDir, "mont");
        this.gameSo = new File(filesDir, "libd2game.so");
        this.runtimeSo = new File(this.ctx.getApplicationInfo().nativeLibraryDir, "libd2runtime.so");
        this.legacyCoreSo = new File(filesDir, "libd2core.so");
        this.traducaoDir = new File(extDir, "traducao");
        this.updatesDir = new File(extDir, "updates");
    }

    boolean hasToolkitAsset() {
        try {
            String[] list = ctx.getAssets().list("");
            if (list == null) return false;
            for (String s : list) if ("ferramentas.zip".equals(s)) return true;
        } catch (IOException ignored) { }
        return false;
    }

    boolean pronta() {
        if (!gameSo.isFile() || !runtimeSo.isFile()) return false;
        String wanted = readAsset("dados.txt");
        if (wanted.isEmpty()) return true;
        String built = readFile(new File(filesDir, "libd2game.chave"));
        // jogo.txt: earlier toolkits whose game program is still the same, so an app update does not ask for a new build.
        return wanted.equals(built) || (!built.isEmpty() && java.util.Arrays.asList(readAsset("jogo.txt").split("\\s+")).contains(built));
    }

    boolean legacyPronta() {
        return legacyCoreSo.isFile();
    }

    boolean hasGameData(File gameRoot) {
        return gameRoot != null && new File(gameRoot, "PS3_GAME/USRDIR").isDirectory();
    }

    boolean hasExecutable(File gameRoot) {
        return (gameRoot != null && (new File(gameRoot, "PS3_GAME/USRDIR/EBOOT.elf").isFile()
            || new File(gameRoot, "PS3_GAME/USRDIR/EBOOT.BIN").isFile()))
            || new File(extDir, "dev_hdd0/game/BLUS31313/USRDIR/EBOOT.BIN").isFile()
            || new File(extDir, "dev_hdd0/game/BLJS10206/USRDIR/EBOOT.BIN").isFile()
            || hasUpdatePkgs();
    }

    boolean hasUpdatePkgs() {
        File[] pkgs = updatesDir.listFiles((d, n) -> n.toLowerCase().endsWith(".pkg"));
        return pkgs != null && pkgs.length > 0;
    }

    List<String> listUpdatePkgs() {
        List<String> out = new ArrayList<>();
        File[] pkgs = updatesDir.listFiles((d, n) -> n.toLowerCase().endsWith(".pkg"));
        if (pkgs != null) {
            for (File f : pkgs) out.add(f.getName());
            java.util.Collections.sort(out);
        }
        return out;
    }

    static final int DLC_NONE = 0, DLC_UNREADABLE = -1;

    /** How many DLC the game will find in dev_hdd0/game/NPUB31321, or DLC_UNREADABLE for a folder the app cannot use. */
    int dlcCount() {
        File dir = new File(extDir, "dev_hdd0/game/NPUB31321");
        if (!dir.exists()) return DLC_NONE;
        String[] flags = new File(dir, "USRDIR/Data/flag").list();
        if (flags == null) return dir.canRead() && dir.list() != null && dir.list().length == 0 ? DLC_NONE : DLC_UNREADABLE;
        int n = 0;
        for (String f : flags)
            if (f.matches("flag\\d{8}\\.edat") && new File(dir, "USRDIR/Data/flag/" + f).canRead()) n++;
        return n > 0 ? n : DLC_UNREADABLE;
    }

    /** One line of montar.py about a package: state (installed, added, same, waiting, error), title, file and detail. */
    static final class Pacote {
        final String estado, titulo, arquivo, detalhe;
        Pacote(String line) {
            String[] f = line.split("\t", -1);
            estado = f[0];
            titulo = f.length > 1 ? f[1] : "";
            arquivo = f.length > 2 ? f[2] : "";
            detalhe = f.length > 3 ? f[3] : "";
        }
    }

    /** Installs the .pkg waiting in updates/ right away, without building the game. */
    List<Pacote> instalaPacotes(Listener cb) throws IOException {
        List<Pacote> out = new ArrayList<>();
        try {
            roda(null, cb, out, "--only-packages");
        } catch (BuildException e) {
            if (out.isEmpty()) throw e;   // refused packages are already in the list, with their reason
        }
        return out;
    }

    void cancel() {
        cancelar = true;
        Process p = processo;
        if (p != null) {
            try { p.destroy(); } catch (Exception ignored) { }
            try { p.destroyForcibly(); } catch (Exception ignored) { }
        }
    }

    void prepareTools(Listener cb) throws IOException {
        String wanted = readAsset("dados.txt");
        File chave = new File(ferrDir, ".chave");
        if (!wanted.isEmpty() && wanted.equals(readFile(chave)) && new File(ferrDir, "montar.py").isFile()) {
            return;
        }
        if (cb != null) cb.onProgress(10, "ferramentas", "");
        File staging = new File(filesDir, "ferr.tmp");
        deleteTree(staging);
        staging.mkdirs();
        byte[] buf = new byte[1 << 16];
        try (InputStream is = ctx.getAssets().open("ferramentas.zip");
             ZipInputStream zis = new ZipInputStream(is)) {
            for (ZipEntry e; (e = zis.getNextEntry()) != null; ) {
                if (cancelar) throw new BuildException("e_cancelado", "");
                String name = e.getName();
                if (name.contains("..") || name.startsWith("/")) continue;
                File dst = new File(staging, name);
                if (e.isDirectory()) {
                    dst.mkdirs();
                    continue;
                }
                File parent = dst.getParentFile();
                if (parent != null) parent.mkdirs();
                try (FileOutputStream fos = new FileOutputStream(dst)) {
                    for (int n; (n = zis.read(buf)) > 0; ) fos.write(buf, 0, n);
                }
                if (name.startsWith("lib/") || name.endsWith(".so") || name.equals("montar.py")) {
                    dst.setExecutable(true, false);
                }
            }
        }
        deleteTree(ferrDir);
        if (!staging.renameTo(ferrDir)) throw new IOException("rename ferr");
        if (!wanted.isEmpty()) {
            try (FileOutputStream fos = new FileOutputStream(new File(ferrDir, ".chave"))) {
                fos.write((wanted + "\n").getBytes(StandardCharsets.UTF_8));
            }
        }
    }

    void monta(File gameRoot, Listener cb) throws IOException {
        roda(gameRoot, cb, new ArrayList<>());
        if (!gameSo.isFile()) throw new BuildException("e_geral", "libd2game.so");
        String wanted = readAsset("dados.txt");
        if (!wanted.isEmpty()) {
            try (FileOutputStream fos = new FileOutputStream(new File(filesDir, "libd2game.chave"))) {
                fos.write((wanted + "\n").getBytes(StandardCharsets.UTF_8));
            }
        }
        if (cb != null) cb.onProgress(1000, "pronto", "");
    }

    private void roda(File gameRoot, Listener cb, List<Pacote> pacotes, String... extra) throws IOException {
        cancelar = false;
        if (!hasToolkitAsset()) throw new BuildException("e_sem_kit", "ferramentas.zip ausente no APK");
        prepareTools(cb);
        if (cancelar) throw new BuildException("e_cancelado", "");

        String nativeDir = ctx.getApplicationInfo().nativeLibraryDir;
        File pyBin = new File(nativeDir, "libd2python.so");
        File clangBin = new File(nativeDir, "libd2clang.so");
        File lldBin = new File(nativeDir, "libd2lld.so");
        if (!pyBin.isFile() || !clangBin.isFile() || !lldBin.isFile() || !runtimeSo.isFile()) {
            throw new BuildException("e_sem_kit", "Binarios nativos ausentes em " + nativeDir);
        }

        File tmpDir = new File(filesDir, "tmp");
        tmpDir.mkdirs();
        workDir.mkdirs();
        traducaoDir.mkdirs();
        File dadosPath = gameRoot != null ? gameRoot : extDir;

        List<String> cmd = new ArrayList<>();
        cmd.add(pyBin.getAbsolutePath());
        cmd.add("-u");
        cmd.add(new File(ferrDir, "montar.py").getAbsolutePath());
        cmd.add("--ferr"); cmd.add(ferrDir.getAbsolutePath());
        cmd.add("--dados"); cmd.add(dadosPath.getAbsolutePath());
        cmd.add("--hdd"); cmd.add(new File(extDir, "dev_hdd0").getAbsolutePath());
        cmd.add("--updates"); cmd.add(updatesDir.getAbsolutePath());
        cmd.add("--work"); cmd.add(workDir.getAbsolutePath());
        cmd.add("--runtime"); cmd.add(runtimeSo.getAbsolutePath());
        cmd.add("--out"); cmd.add(gameSo.getAbsolutePath());
        cmd.add("--traducao"); cmd.add(traducaoDir.getAbsolutePath());
        cmd.addAll(java.util.Arrays.asList(extra));

        ProcessBuilder pb = new ProcessBuilder(cmd);
        pb.directory(workDir);
        pb.redirectErrorStream(true);
        Map<String, String> env = pb.environment();
        String ferrPath = ferrDir.getAbsolutePath();
        env.put("LD_LIBRARY_PATH", ferrPath + "/lib:" + nativeDir);
        env.put("PYTHONHOME", ferrPath + "/python");
        env.put("PYTHONPATH", ferrPath + "/python/lib/python3.14:"
            + ferrPath + "/python/lib/python3.14/lib-dynload:"
            + ferrPath + "/python/lib/python3.14/site-packages:"
            + ferrPath + "/sdk/tools:"
            + ferrPath + "/tools:"
            + ferrPath + "/traducao");
        env.put("PYTHONDONTWRITEBYTECODE", "1");
        env.put("TMPDIR", tmpDir.getAbsolutePath());
        env.put("TEMP", tmpDir.getAbsolutePath());
        env.put("HOME", workDir.getAbsolutePath());
        env.put("D2_CLANG_BIN", clangBin.getAbsolutePath());
        env.put("D2_LLD_BIN", lldBin.getAbsolutePath());

        final Process p = pb.start();
        this.processo = p;
        Thread vigil = new Thread(() -> {
            while (!cancelar) {
                try {
                    p.exitValue();
                    return;
                } catch (IllegalThreadStateException alive) {
                    try { Thread.sleep(250); } catch (InterruptedException ignored) { return; }
                }
            }
            try { p.destroy(); } catch (Exception ignored) { }
            try { Thread.sleep(300); } catch (InterruptedException ignored) { }
            try { p.destroyForcibly(); } catch (Exception ignored) { }
        }, "d2-monta-vigil");
        vigil.start();

        String errKey = null;
        String errDetail = "";
        int lastPct = 0;
        String lastPhase = "firmware";
        StringBuilder tail = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream(), StandardCharsets.UTF_8))) {
            for (String line; (line = br.readLine()) != null; ) {
                if (line.startsWith("P ")) {
                    int sp = line.indexOf(' ', 2);
                    if (sp > 2) {
                        try {
                            lastPct = Integer.parseInt(line.substring(2, sp).trim());
                            lastPhase = line.substring(sp + 1).trim();
                            if (cb != null) cb.onProgress(lastPct, lastPhase, "");
                        } catch (NumberFormatException ignored) { }
                    }
                } else if (line.startsWith("D ")) {
                    if (cb != null) cb.onProgress(lastPct, lastPhase, line.substring(2).trim());
                } else if (line.startsWith("K ")) {
                    Log.i("DisgaeaD2-monta", line);
                    pacotes.add(new Pacote(line.substring(2)));
                } else if (line.startsWith("E ")) {
                    int sp = line.indexOf(' ', 2);
                    if (sp > 2) {
                        errKey = line.substring(2, sp).trim();
                        errDetail = line.substring(sp + 1).trim();
                    } else {
                        errKey = line.substring(2).trim();
                    }
                } else {
                    Log.i("DisgaeaD2-monta", line);
                    if (tail.length() > 1800) tail.delete(0, tail.length() - 1200);
                    tail.append(line).append('\n');
                }
            }
        }
        int rc;
        try {
            rc = p.waitFor();
        } catch (InterruptedException e) {
            throw new BuildException("e_cancelado", "");
        } finally {
            this.processo = null;
        }
        if (cancelar) throw new BuildException("e_cancelado", "");
        if (rc != 0 || errKey != null) {
            String msg = !errDetail.isEmpty() ? errDetail : tail.toString().trim();
            throw new BuildException(errKey != null ? errKey : "e_geral", msg);
        }
    }

    private String readAsset(String name) {
        try (InputStream is = ctx.getAssets().open(name)) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] b = new byte[1024];
            for (int n; (n = is.read(b)) > 0; ) o.write(b, 0, n);
            return new String(o.toByteArray(), StandardCharsets.UTF_8).trim();
        } catch (IOException e) {
            return "";
        }
    }

    private static String readFile(File f) {
        if (!f.isFile()) return "";
        try (InputStream is = new FileInputStream(f)) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] b = new byte[1024];
            for (int n; (n = is.read(b)) > 0; ) o.write(b, 0, n);
            return new String(o.toByteArray(), StandardCharsets.UTF_8).trim();
        } catch (IOException e) {
            return "";
        }
    }

    static void deleteTree(File f) {
        File[] list = f.listFiles();
        if (list != null) for (File c : list) deleteTree(c);
        f.delete();
    }
}
