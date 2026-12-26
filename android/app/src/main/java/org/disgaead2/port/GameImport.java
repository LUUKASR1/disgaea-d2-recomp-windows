package org.disgaead2.port;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;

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
    enum Result { OK, NO_GAME, NO_ELF, NO_SPACE, FAILED }

    private static final class Node {
        final String id, name; final boolean dir; final long size;
        Node(String id, String name, boolean dir, long size) { this.id = id; this.name = name; this.dir = dir; this.size = size; }
    }
    private static final class Job {
        final Node node; final File to;
        Job(Node node, File to) { this.node = node; this.to = to; }
    }

    private final ContentResolver resolver;
    private final Uri tree;
    String error = "";

    GameImport(ContentResolver resolver, Uri tree) { this.resolver = resolver; this.tree = tree; }

    private List<Node> list(String id) throws IOException {
        List<Node> out = new ArrayList<>();
        String[] columns = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE, Document.COLUMN_SIZE};
        try (Cursor c = resolver.query(DocumentsContract.buildChildDocumentsUriUsingTree(tree, id), columns, null, null, null)) {
            if (c == null) throw new IOException("list");
            while (c.moveToNext()) {
                String name = c.getString(1);
                if (name == null || name.isEmpty() || name.equals(".") || name.equals("..") || name.indexOf('/') >= 0) continue;
                out.add(new Node(c.getString(0), name, Document.MIME_TYPE_DIR.equals(c.getString(2)), c.isNull(3) ? 0 : c.getLong(3)));
            }
        }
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
            String top = DocumentsContract.getTreeDocumentId(tree);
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
            // The app starts USRDIR/EBOOT.elf; players often keep the decrypted file next to PS3_GAME or inside it.
            Node elf = null;
            boolean inPlace = named(list(usr.id), "EBOOT.elf", false) != null;
            if (!inPlace) {
                elf = named(inGame, "EBOOT.elf", false);
                if (elf == null) elf = named(root, "EBOOT.elf", false);
                if (elf == null) return Result.NO_ELF;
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
                try (InputStream in = resolver.openInputStream(DocumentsContract.buildDocumentUriUsingTree(tree, job.node.id));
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
            delete(target);
            if (target.exists() || !part.renameTo(target)) throw new IOException("rename");
            return Result.OK;
        } catch (IOException | RuntimeException e) {
            error = String.valueOf(e.getMessage());
            return Result.FAILED;
        } finally {
            delete(part);
        }
    }

    private static void delete(File f) {
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) delete(k);
        f.delete();
    }
}
