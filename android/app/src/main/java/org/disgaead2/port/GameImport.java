package org.disgaead2.port;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;

/**
 * Copies the player's game folder into the app's own storage. A folder made over USB inside Android/data belongs to another
 * user on recent Android versions and the app cannot read it; files the app writes itself are always readable.
 */
final class GameImport {
    interface Progress { void at(long done, long total); }
    enum Result { OK, NO_GAME, NO_SPACE, UNREADABLE, FAILED }

    /** Where the game comes from: a folder or a disc image. */
    interface Source {
        String top();
        List<Node> list(String id) throws IOException;
        InputStream open(Node node) throws IOException;
    }
    static final class Node {
        final String id, name; final boolean dir; final long size;
        Node(String id, String name, boolean dir, long size) { this.id = id; this.name = name == null ? "" : name; this.dir = dir; this.size = size; }
    }
    private static final class Job {
        final Node node; final File to;
        Job(Node node, File to) { this.node = node; this.to = to; }
    }

    private final Source source;
    String error = "";
    /** The previous copy, when it could not be erased (files made over USB belong to another user). The new copy is in place anyway. */
    File leftover;

    GameImport(Source source) { this.source = source; }

    private List<Node> list(String id) throws IOException {
        List<Node> out = new ArrayList<>();
        for (Node n : source.list(id))
            if (!n.name.isEmpty() && !n.name.equals(".") && !n.name.equals("..") && n.name.indexOf('/') < 0) out.add(n);
        return out;
    }

    private static Node named(List<Node> nodes, String name, boolean dir) {
        for (Node n : nodes) if (n.dir == dir && n.name.equalsIgnoreCase(name)) return n;
        return null;
    }

    /** The folder that contains PS3_GAME: its children, or null. */
    private List<Node> findRoot(String id, int depth) throws IOException {
        List<Node> nodes = list(id);
        if (named(nodes, "PS3_GAME", true) != null) return nodes;
        if (depth > 0) for (Node n : nodes) if (n.dir) {
            List<Node> found = findRoot(n.id, depth - 1);
            if (found != null) return found;
        }
        return null;
    }

    private long plan(Node node, File to, List<Job> jobs) throws IOException {
        jobs.add(new Job(node, to));
        if (!node.dir) return node.size;
        long total = 0;
        for (Node child : list(node.id)) total += plan(child, new File(to, child.name), jobs);
        return total;
    }

    /** `part` is filled and then takes the place of `target`; `target` stays as it was when anything fails. */
    Result run(File part, File target, Progress progress) {
        try {
            delete(part);
            String top = source.top();
            List<Node> first = list(top), root;
            Node game;
            if (named(first, "USRDIR", true) != null) {   // PS3_GAME itself was chosen
                root = new ArrayList<>();
                game = new Node(top, "PS3_GAME", true, 0);
            } else {
                root = findRoot(top, 3);
                game = root == null ? null : named(root, "PS3_GAME", true);
            }
            if (game == null) return Result.NO_GAME;
            List<Node> inGame = list(game.id);
            Node usr = named(inGame, "USRDIR", true);
            if (usr == null) return Result.NO_GAME;
            // Players often keep the decrypted EBOOT.elf next to PS3_GAME or inside it. It is optional: the package made by the
            // launcher brings the right one.
            Node elf = null;
            boolean inPlace = named(list(usr.id), "EBOOT.elf", false) != null;
            if (!inPlace) {
                elf = named(inGame, "EBOOT.elf", false);
                if (elf == null) elf = named(root, "EBOOT.elf", false);
            }
            List<Job> jobs = new ArrayList<>();
            File gameDir = new File(part, "PS3_GAME");
            long total = plan(game, gameDir, jobs);
            for (Node n : root)   // updates next to the disc (dev_hdd0); not the firmware or packages
                if (n.dir && n != game && !n.name.equalsIgnoreCase("PS3_UPDATE")) total += plan(n, new File(part, n.name), jobs);
            if (elf != null) { jobs.add(new Job(elf, new File(new File(gameDir, usr.name), "EBOOT.elf"))); total += elf.size; }
            File parent = part.getParentFile();
            if (parent != null && parent.getUsableSpace() < total + (64L << 20)) return Result.NO_SPACE;

            byte[] buffer = new byte[1 << 20];
            long done = 0, shown = 0;
            progress.at(0, total);
            for (Job job : jobs) {
                if (job.node.dir) {
                    if (!job.to.isDirectory() && !job.to.mkdirs()) throw new IOException("mkdir " + job.to.getName());
                    continue;
                }
                long copied = 0;
                try (InputStream in = source.open(job.node);
                     OutputStream out = new FileOutputStream(job.to)) {
                    if (in == null) throw new IOException("open " + job.node.name);
                    int n;
                    while ((n = in.read(buffer)) > 0) {
                        out.write(buffer, 0, n);
                        copied += n;
                        done += n;
                        if (done - shown >= (8L << 20)) { shown = done; progress.at(done, total); }
                    }
                }
                if (copied != job.node.size && job.node.size > 0) throw new IOException("size " + job.node.name);
            }
            if (!readable(new File(new File(gameDir, usr.name), "Data"), new File(gameDir, "PARAM.SFO"))) return Result.UNREADABLE;
            replace(part, target);
            return Result.OK;
        } catch (IOException | RuntimeException e) {
            error = String.valueOf(e.getMessage());
            return Result.FAILED;
        } finally {
            delete(part);
        }
    }

    /**
     * Puts `part` in the place of `target`. The old copy is first moved aside, never erased first: a folder made over USB
     * refuses to be erased but can be renamed, because renaming only needs the parent folder, which is the app's.
     */
    private void replace(File part, File target) throws IOException {
        File old = null;
        if (target.exists()) {
            for (int i = 0; i < 20 && old == null; i++) {
                File candidate = new File(target.getPath() + ".old" + (i == 0 ? "" : String.valueOf(i)));
                delete(candidate);
                if (!candidate.exists()) old = candidate;
            }
            if (old == null || !target.renameTo(old)) throw new IOException("rename " + target.getName());
        }
        if (!part.renameTo(target)) {
            if (old != null) old.renameTo(target);
            throw new IOException("rename " + part.getName());
        }
        if (old != null) {
            delete(old);
            if (old.exists()) leftover = old;
        }
    }

    /** An encrypted disc image lists its files but their contents are noise; one without real file names cannot be used either. */
    private static boolean readable(File data, File sfo) throws IOException {
        String[] names = data.list();
        if (names == null || !java.util.Arrays.asList(names).contains("START.dat")) return false;
        byte[] head = new byte[4];
        try (InputStream in = new java.io.FileInputStream(sfo)) {
            return in.read(head) == 4 && head[0] == 0 && head[1] == 'P' && head[2] == 'S' && head[3] == 'F';
        }
    }

    /**
     * The file chosen as core: libd2core.so itself or the .zip made by the launcher (libd2core.so, EBOOT.elf and the
     * game's update under dev_hdd0/game). Nothing outside those names is written.
     */
    static void core(InputStream raw, File core, File elf, File files) throws IOException {
        java.io.PushbackInputStream in = new java.io.PushbackInputStream(new java.io.BufferedInputStream(raw, 1 << 20), 2);
        int a = in.read(), b = in.read();
        if (b >= 0) in.unread(b);
        if (a >= 0) in.unread(a);
        File corePart = new File(core.getPath() + ".part"), elfPart = new File(elf.getPath() + ".part");
        try {
            if (a != 'P' || b != 'K') {
                if (a != 0x7F || b != 'E') throw new IOException("libd2core.so / .zip");
                write(in, corePart);
                elf.delete();   // it belonged to the previous package
            } else {
                String base = files.getCanonicalPath() + File.separator + "dev_hdd0" + File.separator + "game" + File.separator;
                java.util.zip.ZipInputStream zip = new java.util.zip.ZipInputStream(in);
                java.util.zip.ZipEntry e;
                while ((e = zip.getNextEntry()) != null) {
                    if (e.isDirectory()) continue;
                    String name = e.getName();
                    if (name.equals("libd2core.so")) write(zip, corePart);
                    else if (name.equals("EBOOT.elf")) write(zip, elfPart);
                    else if (name.startsWith("dev_hdd0/game/")) {
                        File out = new File(files, name);
                        if (!out.getCanonicalPath().startsWith(base)) throw new IOException(name);
                        File parent = out.getParentFile();
                        if (!parent.isDirectory() && !parent.mkdirs()) throw new IOException("mkdir " + parent.getName());
                        write(zip, out);
                    }
                }
                if (!corePart.isFile() || !elfPart.isFile()) throw new IOException("libd2core.so + EBOOT.elf");
                elf.delete();
                if (!elfPart.renameTo(elf)) throw new IOException("rename");
            }
            core.delete();
            if (!corePart.renameTo(core)) throw new IOException("rename");
        } finally {
            corePart.delete();
            elfPart.delete();
        }
    }

    private static void write(InputStream in, File to) throws IOException {
        try (OutputStream out = new FileOutputStream(to)) {
            byte[] buffer = new byte[1 << 18];
            int n;
            while ((n = in.read(buffer)) > 0) out.write(buffer, 0, n);
        }
    }

    private static void delete(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) delete(k);
        f.delete();
    }
}
