package io.github.batlh.nte_gear_optimizer;

import android.os.SystemClock;
import android.text.Editable;
import android.text.Selection;
import android.view.KeyEvent;
import android.view.View;
import android.view.inputmethod.BaseInputConnection;
import android.view.inputmethod.InputConnection;
import android.view.inputmethod.InputConnectionWrapper;
import android.view.inputmethod.TextAttribute;
import org.json.JSONArray;
import org.json.JSONObject;
import java.lang.reflect.Field;
import java.util.ArrayDeque;

/** Test-build observer only. Every editor operation delegates unchanged. */
public final class NteImeConnection extends InputConnectionWrapper {
    private final InputConnection target;
    private static final ArrayDeque<String> events = new ArrayDeque<>();
    private static boolean enabled = false;
    private static boolean privateInput = false;
    public static synchronized void setPrivateInput(boolean value) { privateInput = value; }
    private static long sequence = 0, dropped = 0;
    public NteImeConnection(InputConnection connection) {
        super(connection, false);
        target = connection;
        record("connectionCreated", new Object[]{}, state(), JSONObject.NULL);
    }
    public static synchronized void setEnabled(boolean value) { enabled = value; }
    private JSONObject state() {
        JSONObject row = new JSONObject();
        try {
            if (target instanceof BaseInputConnection) {
                Editable e = ((BaseInputConnection) target).getEditable();
                row.put("text", e.toString());
                row.put("selectionStart", Selection.getSelectionStart(e));
                row.put("selectionEnd", Selection.getSelectionEnd(e));
                row.put("composingStart", BaseInputConnection.getComposingSpanStart(e));
                row.put("composingEnd", BaseInputConnection.getComposingSpanEnd(e));
            }
        } catch (Exception error) { /* Observation must never alter input. */ }
        return row;
    }
    private synchronized void record(String operation, Object[] args, JSONObject before, Object result) {
        synchronized (NteImeConnection.class) {
            if (!enabled) return;
            try {
                JSONObject row = new JSONObject();
                row.put("sequence", ++sequence);
                row.put("connection", System.identityHashCode(this));
                row.put("elapsedRealtimeNanos", SystemClock.elapsedRealtimeNanos());
                row.put("uptimeMillis", SystemClock.uptimeMillis());
                row.put("operation", operation);
                row.put("args", new JSONArray(args));
                row.put("before", before);
                row.put("after", state());
                row.put("returned", result);
                row.put("private", privateInput);
                if (privateInput) {
                    JSONObject lengths = new JSONObject();
                    lengths.put("before", before.optString("text", "").length());
                    lengths.put("after", row.getJSONObject("after").optString("text", "").length());
                    row.remove("args"); row.remove("before"); row.remove("after"); row.remove("returned");
                    row.put("private", true); row.put("text_lengths", lengths);
                }
                if (events.size() == 4096) { events.removeFirst(); dropped++; }
                events.addLast(row.toString());
            } catch (Exception error) { dropped++; }
        }
    }
    public static synchronized String drain() {
        JSONArray rows = new JSONArray();
        try {
            while (!events.isEmpty()) rows.put(new JSONObject(events.removeFirst()));
            JSONObject result = new JSONObject();
            result.put("events", rows); result.put("dropped", dropped);
            return result.toString();
        } catch (Exception error) { throw new IllegalStateException(error); }
    }
    @Override public boolean commitText(CharSequence text, int cursor) {
        JSONObject before = state(); boolean result = super.commitText(text, cursor);
        record("commitText", new Object[]{text.toString(), cursor}, before, result); return result;
    }
    @Override public boolean commitText(CharSequence text, int cursor, TextAttribute attr) {
        JSONObject before = state(); boolean result = super.commitText(text, cursor, attr);
        record("commitTextWithAttribute", new Object[]{text.toString(), cursor}, before, result); return result;
    }
    @Override public boolean setComposingText(CharSequence text, int cursor) {
        JSONObject before = state(); boolean result = super.setComposingText(text, cursor);
        record("setComposingText", new Object[]{text.toString(), cursor}, before, result); return result;
    }
    @Override public boolean setComposingText(CharSequence text, int cursor, TextAttribute attr) {
        JSONObject before = state(); boolean result = super.setComposingText(text, cursor, attr);
        record("setComposingTextWithAttribute", new Object[]{text.toString(), cursor}, before, result); return result;
    }
    @Override public boolean finishComposingText() {
        JSONObject before = state(); boolean result = super.finishComposingText();
        record("finishComposingText", new Object[]{}, before, result); return result;
    }
    @Override public boolean deleteSurroundingText(int beforeLength, int afterLength) {
        JSONObject before = state(); boolean result = super.deleteSurroundingText(beforeLength, afterLength);
        record("deleteSurroundingText", new Object[]{beforeLength, afterLength}, before, result); return result;
    }
    @Override public boolean deleteSurroundingTextInCodePoints(int beforeLength, int afterLength) {
        JSONObject before = state(); boolean result = super.deleteSurroundingTextInCodePoints(beforeLength, afterLength);
        record("deleteSurroundingTextInCodePoints", new Object[]{beforeLength, afterLength}, before, result); return result;
    }
    @Override public boolean setComposingRegion(int start, int end) {
        JSONObject before = state(); boolean result = super.setComposingRegion(start, end);
        record("setComposingRegion", new Object[]{start, end}, before, result); return result;
    }
    @Override public boolean setSelection(int start, int end) {
        JSONObject before = state(); boolean result = super.setSelection(start, end);
        record("setSelection", new Object[]{start, end}, before, result); return result;
    }
    @Override public boolean sendKeyEvent(KeyEvent event) {
        JSONObject before = state(); boolean result = super.sendKeyEvent(event);
        record("sendKeyEvent", new Object[]{event.getAction(), event.getKeyCode(), event.getEventTime()}, before, result); return result;
    }
    @Override public boolean beginBatchEdit() {
        JSONObject before = state(); boolean result = super.beginBatchEdit();
        record("beginBatchEdit", new Object[]{}, before, result); return result;
    }
    @Override public boolean endBatchEdit() {
        JSONObject before = state(); boolean result = super.endBatchEdit();
        record("endBatchEdit", new Object[]{}, before, result); return result;
    }

    @Override public boolean setComposingRegion(int start, int end, TextAttribute attr) {
        JSONObject before = state(); boolean result = super.setComposingRegion(start, end, attr);
        record("setComposingRegionWithAttribute", new Object[]{start, end}, before, result); return result;
    }
    @Override public boolean performEditorAction(int action) {
        JSONObject before = state(); boolean result = super.performEditorAction(action);
        record("performEditorAction", new Object[]{action}, before, result); return result;
    }
    @Override public void closeConnection() {
        JSONObject before = state(); super.closeConnection();
        record("closeConnection", new Object[]{}, before, JSONObject.NULL);
    }
    @Override public CharSequence getTextBeforeCursor(int length, int flags) {
        JSONObject before = state(); CharSequence result = super.getTextBeforeCursor(length, flags);
        record("getTextBeforeCursor", new Object[]{length, flags}, before, result == null ? JSONObject.NULL : result.toString()); return result;
    }
    @Override public CharSequence getTextAfterCursor(int length, int flags) {
        JSONObject before = state(); CharSequence result = super.getTextAfterCursor(length, flags);
        record("getTextAfterCursor", new Object[]{length, flags}, before, result == null ? JSONObject.NULL : result.toString()); return result;
    }
    @Override public CharSequence getSelectedText(int flags) {
        JSONObject before = state(); CharSequence result = super.getSelectedText(flags);
        record("getSelectedText", new Object[]{flags}, before, result == null ? JSONObject.NULL : result.toString()); return result;
    }

    /** CI only: uses the existing live connection, never creates a new editor. */
    public static String runProgram(View editor, String json) throws Exception {
        Field field = editor.getClass().getDeclaredField("ic");
        field.setAccessible(true);
        InputConnection connection = (InputConnection) field.get(editor);
        if (!(connection instanceof NteImeConnection)) throw new IllegalStateException("Untraced live connection");
        JSONArray ops = new JSONArray(json);
        for (int i = 0; i < ops.length(); i++) {
            JSONArray op = ops.getJSONArray(i); String name = op.getString(0);
            if (name.equals("commitText")) connection.commitText(op.getString(1), 1);
            else if (name.equals("setComposingText")) connection.setComposingText(op.getString(1), 1);
            else if (name.equals("setSelection")) connection.setSelection(op.getInt(1), op.getInt(2));
            else if (name.equals("setComposingRegion")) connection.setComposingRegion(op.getInt(1), op.getInt(2));
            else if (name.equals("finishComposingText")) connection.finishComposingText();
            else if (name.equals("deleteSurroundingText")) connection.deleteSurroundingText(op.getInt(1), op.getInt(2));
            else throw new IllegalArgumentException("Unknown CI operation");
        }
        return ((NteImeConnection) connection).state().toString();
    }
}
