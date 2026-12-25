package io.github.batlh.nte_gear_optimizer;

import android.view.InputDevice;
import android.view.MotionEvent;
import java.lang.reflect.Field;
import java.util.LinkedHashMap;
import java.util.Map;
import org.kivy.android.PythonActivity;
import org.libsdl.app.SDLSurface;

/** Preserve CANCEL before pinned SDL 2.30.11 translates it into finger UP.
 * MOVE never crosses JNI to Python. SDL still receives every event, so its
 * own finger state is cleared normally. No timers or delayed normal UP.
 */
public final class NteTouchCancellation implements SDLSurface.OnInterceptTouchListener {
    public interface Sink { void onContact(int kind, int pointer, long generation); }
    private final Sink sink;
    private final LinkedHashMap<Integer, Long> active = new LinkedHashMap<>();
    private long generation;

    private NteTouchCancellation(Sink value) { sink = value; }

    /** UI thread only; do not silently take over another interception owner. */
    public static String install(Sink sink) throws ReflectiveOperationException {
        SDLSurface surface = (SDLSurface) PythonActivity.getSurface();
        if (surface == null) return "SURFACE_UNAVAILABLE";
        Field field = SDLSurface.class.getDeclaredField("mOnInterceptTouchListener");
        field.setAccessible(true);
        if (field.get(surface) != null) return "EXISTING_LISTENER_NOT_REPLACED";
        surface.setInterceptTouchListener(new NteTouchCancellation(sink));
        return "INSTALLED";
    }

    @Override public boolean onTouch(MotionEvent event) {
        if (event.isFromSource(InputDevice.SOURCE_MOUSE)) return false;
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            int pointer = event.getPointerId(event.getActionIndex());
            Long previous = active.get(pointer);
            if (previous != null) sink.onContact(MotionEvent.ACTION_CANCEL, pointer, previous);
            long token = ++generation;
            active.put(pointer, token);
            sink.onContact(MotionEvent.ACTION_DOWN, pointer, token);
        } else if (action == MotionEvent.ACTION_CANCEL) {
            for (Map.Entry<Integer, Long> entry : active.entrySet()) {
                sink.onContact(MotionEvent.ACTION_CANCEL, entry.getKey(), entry.getValue());
            }
            active.clear();
        } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_POINTER_UP) {
            active.remove(event.getPointerId(event.getActionIndex()));
        }
        return false;
    }
}
