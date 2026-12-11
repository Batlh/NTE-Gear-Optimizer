package io.github.batlh.nte_gear_optimizer;

import android.app.Activity;
import android.graphics.Rect;
import android.os.Bundle;
import android.view.MotionEvent;
import android.view.SurfaceView;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.FrameLayout;

/** Semantic target for the canvas gear. Ordinary touches always reach SDL. */
public final class NteAccessibilityTarget extends View {
    private final Runnable action;
    private final ViewGroup decor;
    private final View surface;
    public NteAccessibilityTarget(Activity activity, Runnable action) {
        super(activity);
        this.action = action;
        this.decor = (ViewGroup) activity.getWindow().getDecorView();
        this.surface = findSurface(decor);
        if (surface == null) throw new IllegalStateException("SDL surface unavailable");
        setContentDescription("Einstellungen");
        setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        setFocusable(true);
        setBackgroundColor(android.graphics.Color.TRANSPARENT);
        decor.addView(this, new FrameLayout.LayoutParams(1, 1));
    }
    private static View findSurface(View view) {
        if (view instanceof SurfaceView) return view;
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i=0; i<group.getChildCount(); i++) {
                View found = findSurface(group.getChildAt(i));
                if (found != null) return found;
            }
        }
        return null;
    }
    public void bounds(float x, float y, float width, float height, float windowWidth, float windowHeight) {
        if (windowWidth <= 0 || windowHeight <= 0) return;
        int[] s = new int[2]; int[] d = new int[2];
        surface.getLocationInWindow(s); decor.getLocationInWindow(d);
        float sx = surface.getWidth()/windowWidth, sy = surface.getHeight()/windowHeight;
        FrameLayout.LayoutParams params = new FrameLayout.LayoutParams(
            Math.max(1, Math.round(width*sx)), Math.max(1, Math.round(height*sy)));
        params.leftMargin = s[0]-d[0] + Math.round(x*sx);
        params.topMargin = s[1]-d[1] + Math.round((windowHeight-y-height)*sy);
        setLayoutParams(params);
    }
    @Override public boolean dispatchTouchEvent(MotionEvent event) {
        // A semantic bridge must never be another invisible touch interceptor.
        return false;
    }
    @Override public CharSequence getAccessibilityClassName() {
        return "android.widget.Button";
    }
    @Override public void onInitializeAccessibilityNodeInfo(AccessibilityNodeInfo info) {
        super.onInitializeAccessibilityNodeInfo(info);
        info.setClassName("android.widget.Button");
        info.setContentDescription("Einstellungen");
        info.setClickable(true);
        info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_CLICK);
    }
    @Override public boolean performAccessibilityAction(int operation, Bundle arguments) {
        if (operation == AccessibilityNodeInfo.ACTION_CLICK) {
            action.run(); return true;
        }
        return super.performAccessibilityAction(operation, arguments);
    }
}
