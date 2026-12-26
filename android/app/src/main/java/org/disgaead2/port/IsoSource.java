package org.disgaead2.port;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.List;

/** Read-only ISO 9660 disc image. The Joliet tree is preferred because it keeps upper and lower case, which the game needs. */
final class IsoSource implements GameImport.Source {
    private static final int SECTOR = 2048;
    private final FileChannel ch;
    private final boolean joliet;
    private final String root;

    IsoSource(FileChannel ch) throws IOException {
        this.ch = ch;
        String plain = null, wide = null;
        for (int i = 16; i < 32; i++) {
            byte[] d = read((long) i * SECTOR, SECTOR);
            if (d[1] != 'C' || d[2] != 'D' || d[3] != '0' || d[4] != '0' || d[5] != '1' || (d[0] & 0xFF) == 255) break;
            String at = le32(d, 156 + 2) + ":" + le32(d, 156 + 10);
            if (d[0] == 1 && plain == null) plain = at;
            if (d[0] == 2 && d[88] == '%' && d[89] == '/' && (d[90] == '@' || d[90] == 'C' || d[90] == 'E')) wide = at;
        }
        if (plain == null && wide == null) throw new IOException("ISO 9660");
        joliet = wide != null;
        root = joliet ? wide : plain;
    }

    @Override public String top() { return root; }

    @Override public List<GameImport.Node> list(String id) throws IOException {
        List<GameImport.Node> out = new ArrayList<>();
        String pending = "";   // extents of a file recorded in more than one piece
        long pendingSize = 0;
        for (String piece : id.split(";")) {
            String[] at = piece.split(":");
            long size = Long.parseLong(at[1]);
            if (size < 0 || size > (16L << 20)) throw new IOException("directory");
            byte[] d = read(Long.parseLong(at[0]) * SECTOR, (int) size);
            int o = 0;
            while (o < d.length) {
                int len = d[o] & 0xFF;
                if (len == 0) { o = (o / SECTOR + 1) * SECTOR; continue; }   // records never straddle sectors
                if (len < 34 || o + len > d.length) throw new IOException("directory record");
                int flags = d[o + 25] & 0xFF, n = d[o + 32] & 0xFF;
                if (33 + n > len) throw new IOException("directory record");
                if (!(n == 1 && (d[o + 33] == 0 || d[o + 33] == 1))) {
                    String name = new String(d, o + 33, n, Charset.forName(joliet ? "UTF-16BE" : "ISO-8859-1"));
                    int version = name.lastIndexOf(';');
                    if (version >= 0) name = name.substring(0, version);
                    if (name.endsWith(".")) name = name.substring(0, name.length() - 1);
                    long bytes = le32(d, o + 10);
                    pending += (pending.isEmpty() ? "" : ";") + le32(d, o + 2) + ":" + bytes;
                    pendingSize += bytes;
                    if ((flags & 0x80) == 0) {
                        out.add(new GameImport.Node(pending, name, (flags & 2) != 0, pendingSize));
                        pending = "";
                        pendingSize = 0;
                    }
                }
                o += len;
            }
        }
        return out;
    }

    @Override public InputStream open(GameImport.Node node) {
        final String[] pieces = node.id.split(";");
        return new InputStream() {
            private int piece = -1;
            private long pos, left;
            @Override public int read() throws IOException { byte[] one = new byte[1]; return read(one, 0, 1) < 0 ? -1 : one[0] & 0xFF; }
            @Override public int read(byte[] b, int off, int len) throws IOException {
                if (len == 0) return 0;
                while (left == 0) {
                    if (++piece >= pieces.length) { piece = pieces.length; return -1; }
                    String[] at = pieces[piece].split(":");
                    pos = Long.parseLong(at[0]) * SECTOR;
                    left = Long.parseLong(at[1]);
                }
                int n = ch.read(ByteBuffer.wrap(b, off, (int) Math.min(len, left)), pos);
                if (n <= 0) throw new IOException("the ISO ends too early");
                pos += n;
                left -= n;
                return n;
            }
        };
    }

    private byte[] read(long pos, int len) throws IOException {
        ByteBuffer b = ByteBuffer.allocate(len);
        while (b.hasRemaining()) if (ch.read(b, pos + b.position()) <= 0) throw new IOException("the ISO ends too early");
        return b.array();
    }

    private static long le32(byte[] b, int o) {
        return (b[o] & 0xFFL) | ((b[o + 1] & 0xFFL) << 8) | ((b[o + 2] & 0xFFL) << 16) | ((b[o + 3] & 0xFFL) << 24);
    }
}
