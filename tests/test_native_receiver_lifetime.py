"""Receiver ownership model, not an emulation of the Android VM.

Models the pinned PyJNIus shared method descriptor's LocalRef retargeting
after a raw jobject is copied. Real JNI correction is checked separately
against the source-bound emulator APK and original numeric fixtures.
"""

import weakref

import pytest

from nte_gear_optimizer_app.android_ci import native_class_name


class LocalReference:
    pass


class SharedMethod:
    def __init__(self):
        self.owner = None

    def __get__(self, instance, owner):
        self.owner = instance.reference
        return self

    def __call__(self):
        # call_method copies a raw jobject, not a retained LocalRef. A
        # concurrent descriptor lookup can replace its shared owner.
        borrowed = weakref.ref(self.owner)
        self.owner = None
        if borrowed() is None:
            raise RuntimeError('JNI receiver reference released during call')
        return 'org.libsdl.app.SDLSurface'


class NativeClass:
    getName = SharedMethod()

    def __init__(self):
        self.reference = LocalReference()


class Surface:
    def getClass(self):
        return NativeClass()


def test_original_chained_temporary_loses_receiver_under_retarget():
    with pytest.raises(RuntimeError, match='receiver reference released'):
        str(Surface().getClass().getName())


def test_explicit_receiver_owner_survives_descriptor_retarget():
    assert native_class_name(Surface()) == 'org.libsdl.app.SDLSurface'


def test_observation_keeps_original_call_order_and_value():
    calls = []

    class ObservedClass:
        def getName(self):
            calls.append('getName')
            return 'actual.native.Class'

    class ObservedSurface:
        def getClass(self):
            calls.append('getClass')
            return ObservedClass()

    assert native_class_name(ObservedSurface()) == 'actual.native.Class'
    assert calls == ['getClass', 'getName']


def test_native_exception_remains_visible_to_existing_snapshot_handler():
    class BrokenSurface:
        def getClass(self):
            raise ValueError('native observation unavailable')

    with pytest.raises(ValueError, match='native observation unavailable'):
        native_class_name(BrokenSurface())
