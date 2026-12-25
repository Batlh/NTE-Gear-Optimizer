package io.github.batlh.nte_gear_optimizer;

import android.content.Context;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.MotionEvent;
import android.view.inputmethod.BaseInputConnection;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import org.json.JSONObject;
import java.util.LinkedHashMap;

/** Android owns IME text/selection/composition; Kivy remains the visible view.
 * No numeric filtering, timing heuristics, synthetic scancodes or networking.
 */
public class NteNativeEditor extends EditText {
    private static boolean nextPrivateInput = false;
    public static synchronized void setPrivateInput(boolean value) {
        nextPrivateInput = value;
        if (value) NteImeConnection.setPrivateInput(true);
    }
    public interface Sink { void onState(String json); }
    private static volatile Sink sink;
    private static NteNativeEditor editor;
    private static long nextToken, expectedRevision;
    private static String nextText = "";
    private static int nextStart, nextEnd;
    private static final LinkedHashMap<Long, String> snapshots = new LinkedHashMap<>();
    private long token, revision;
    private boolean ready, seeding, posted;

    public NteNativeEditor(Context context) {
        super(context);
        setSingleLine(true);
        setAlpha(0f); // Existing SDL focus proxy; Kivy draws the field/caret.
        setBackground(null);
        setCursorVisible(false);
        setPadding(0, 0, 0, 0);
        setSelectAllOnFocus(false);
        setImeOptions(EditorInfo.IME_ACTION_DONE | EditorInfo.IME_FLAG_NO_EXTRACT_UI |
                      EditorInfo.IME_FLAG_NO_FULLSCREEN);
        addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int c, int f) {}
            public void onTextChanged(CharSequence s, int a, int b, int c) {}
            public void afterTextChanged(Editable value) { changed(); }
        });
        setOnEditorActionListener((view, action, event) -> {
            if (action == EditorInfo.IME_ACTION_DONE ||
                (event != null && event.getKeyCode() == android.view.KeyEvent.KEYCODE_ENTER)) {
                if (event == null || event.getAction() == android.view.KeyEvent.ACTION_DOWN)
                    remember("done");
                return true;
            }
            return false;
        });
        ready = true;
        synchronized (NteNativeEditor.class) { editor = this; }
        applyContext();
    }

    // The transparent focus proxy must never steal surface touches/scrolls.
    @Override public boolean onTouchEvent(MotionEvent event) { return false; }

    public static void setSink(Sink value) { sink = value; }

    /** Called from Kivy's UI thread; only post Android View mutations. */
    public static synchronized void setContext(long fieldToken, long acknowledged,
                                                String text, int start, int end) {
        nextToken = fieldToken;
        expectedRevision = acknowledged;
        nextText = text;
        nextStart = start;
        nextEnd = end;
        if (editor != null) editor.post(() -> editor.applyContext());
    }

    public static synchronized String snapshotFor(long fieldToken) {
        String value = snapshots.get(fieldToken);
        return value == null ? "{}" : value;
    }

    private void applyContext() {
        long requestedToken, acknowledged;
        boolean requestedPrivate;
        String text;
        int start, end;
        synchronized (NteNativeEditor.class) {
            requestedPrivate = nextPrivateInput;
            requestedToken = nextToken;
            acknowledged = expectedRevision;
            text = nextText; start = nextStart; end = nextEnd;
        }
        boolean newField = token != requestedToken;
        // Never replace newer native input with a delayed Kivy echo.
        if (!newField && acknowledged != revision && !getText().toString().equals(text)) {
            remember("state"); return;
        }
        boolean moved = start != getSelectionStart() || end != getSelectionEnd();
        seeding = true;
        try {
            if (newField) { token = requestedToken; revision = 0; }
            if (!getText().toString().equals(text)) setText(text);
            if (newField || moved) BaseInputConnection.removeComposingSpans(getText());
            setSelection(Math.max(0, Math.min(start, length())),
                         Math.max(0, Math.min(end, length())));
        } finally { seeding = false; }
        NteImeConnection.setPrivateInput(requestedPrivate);
        remember("state");
        InputMethodManager manager = (InputMethodManager) getContext().getSystemService(Context.INPUT_METHOD_SERVICE);
        if (manager != null && hasFocus()) {
            if (newField) manager.restartInput(this);
            else manager.updateSelection(this, getSelectionStart(), getSelectionEnd(),
                BaseInputConnection.getComposingSpanStart(getText()),
                BaseInputConnection.getComposingSpanEnd(getText()));
        }
    }

    @Override public InputConnection onCreateInputConnection(EditorInfo attrs) {
        // Raw flags select the keyboard, NOT a DigitsKeyListener that silently
        // strips invalid pasted characters before our field validation sees them.
        int flags = org.libsdl.app.SDLActivity.keyboardInputType;
        setRawInputType(flags);
        // Hint the real EditText before EditorInfo is built. Keep raw text:
        // a restrictive DigitsKeyListener would silently turn 80ü8 into 808.
        // Only decimal fields request German decimal punctuation; level stays
        // integer. A hint is not proof that a particular IME exposes comma.
        if (android.os.Build.VERSION.SDK_INT >= 24) {
            boolean decimal = (flags & android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL) != 0;
            android.text.method.KeyListener rawListener = getKeyListener();
            setImeHintLocales(decimal ? android.os.LocaleList.forLanguageTags("de-DE") : null);
            // TextView may replace a locale-aware listener on Android O+.
            // Preserve the original raw-text contract and advertised flags.
            if (getKeyListener() != rawListener) setKeyListener(rawListener);
            setRawInputType(flags);
        }
        InputConnection result = super.onCreateInputConnection(attrs);
        attrs.imeOptions |= EditorInfo.IME_ACTION_DONE;
        attrs.initialSelStart = getSelectionStart();
        attrs.initialSelEnd = getSelectionEnd();
        if (android.os.Build.VERSION.SDK_INT >= 30) attrs.setInitialSurroundingText(getText());
        return result;
    }

    @Override protected void onSelectionChanged(int start, int end) {
        super.onSelectionChanged(start, end);
        changed();
    }

    private void changed() {
        if (!ready || seeding) return;
        revision++;
        remember("state");
    }

    private void remember(String kind) {
        if (!ready || seeding || token == 0) return;
        try {
            JSONObject row = new JSONObject();
            row.put("kind", kind); row.put("token", token); row.put("revision", revision);
            row.put("text", getText().toString());
            row.put("selectionStart", getSelectionStart()); row.put("selectionEnd", getSelectionEnd());
            row.put("composingStart", BaseInputConnection.getComposingSpanStart(getText()));
            row.put("composingEnd", BaseInputConnection.getComposingSpanEnd(getText()));
            String payload = row.toString();
            if (kind.equals("done")) {
                Sink callback = sink;
                if (callback != null) callback.onState(payload);
                return;
            }
            synchronized (NteNativeEditor.class) {
                snapshots.put(token, payload);
                while (snapshots.size() > 128) snapshots.remove(snapshots.keySet().iterator().next());
            }
            if (!posted) {
                posted = true;
                post(() -> {
                    posted = false;
                    Sink callback = sink;
                    String latest = snapshotFor(token);
                    if (callback != null) callback.onState(latest);
                });
            }
        } catch (org.json.JSONException error) { throw new IllegalStateException(error); }
    }
}
