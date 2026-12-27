package org.disgaead2.port;

import android.content.ContentResolver;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;

import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;

/** A folder the player picked with Android's own file picker. */
final class TreeSource implements GameImport.Source {
    private final ContentResolver resolver;
    private final Uri tree;

    TreeSource(ContentResolver resolver, Uri tree) { this.resolver = resolver; this.tree = tree; }

    @Override public String top() { return DocumentsContract.getTreeDocumentId(tree); }

    @Override public List<GameImport.Node> list(String id) throws IOException {
        List<GameImport.Node> out = new ArrayList<>();
        String[] columns = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME, Document.COLUMN_MIME_TYPE, Document.COLUMN_SIZE};
        try (Cursor c = resolver.query(DocumentsContract.buildChildDocumentsUriUsingTree(tree, id), columns, null, null, null)) {
            if (c == null) throw new IOException("list");
            while (c.moveToNext())
                out.add(new GameImport.Node(c.getString(0), c.getString(1), Document.MIME_TYPE_DIR.equals(c.getString(2)), c.isNull(3) ? 0 : c.getLong(3)));
        }
        return out;
    }

    @Override public InputStream open(GameImport.Node node) throws IOException {
        return resolver.openInputStream(DocumentsContract.buildDocumentUriUsingTree(tree, node.id));
    }
}
