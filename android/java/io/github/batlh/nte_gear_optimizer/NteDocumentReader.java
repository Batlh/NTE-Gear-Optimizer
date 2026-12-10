package io.github.batlh.nte_gear_optimizer;

import android.app.Activity;
import android.net.Uri;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** Bounded SAF read. No storage permission, path guessing, or network. */
public final class NteDocumentReader {
    public static byte[] read(Activity activity, String uriText, int maximum) throws Exception {
        Uri uri = Uri.parse(uriText);
        if (!"content".equals(uri.getScheme())) {
            throw new IllegalArgumentException("Only system document content URIs");
        }
        try (InputStream input = activity.getContentResolver().openInputStream(uri);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            if (input == null) throw new IllegalArgumentException("Document unavailable");
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) != -1) {
                if (output.size() + count > maximum) throw new IllegalArgumentException("File exceeds 5 MB");
                output.write(buffer, 0, count);
            }
            return output.toByteArray();
        }
    }
    private NteDocumentReader() {}
}
