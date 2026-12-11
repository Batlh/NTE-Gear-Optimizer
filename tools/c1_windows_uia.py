"""CI-only native UI Automation client; no managed proxy bootstrap.

ABI: Microsoft win32metadata UIAutomationClient.h: IUIAutomation slots6,
IUIAutomationElement slots10/14, IUIAutomationInvokePattern slot3.
https://github.com/microsoft/win32metadata/blob/main/generation/WinSDK/RecompiledIdlHeaders/um/UIAutomationClient.h
"""

import ctypes as C
import os
import sys
import uuid

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'


def invoke_button(hwnd, observation):
    assert hwnd
    ptr = C.c_void_p
    hresult = C.c_long
    ole = C.WinDLL('ole32')
    auto = C.WinDLL('oleaut32')

    class Data(C.Union):
        _fields_ = [
            ('integer', C.c_int32),
            ('boolean', C.c_int16),
            ('bstr', ptr),
            ('record', ptr * 2),
        ]

    class Variant(C.Structure):
        _fields_ = [('vt', C.c_uint16), ('reserved', C.c_uint16 * 3), ('data', Data)]

    assert C.sizeof(Variant) == 24 and C.sizeof(ptr) == 8
    ole.CoInitializeEx.argtypes = [ptr, C.c_uint32]
    ole.CoInitializeEx.restype = hresult
    ole.CoCreateInstance.argtypes = [ptr, ptr, C.c_uint32, ptr, C.POINTER(ptr)]
    ole.CoCreateInstance.restype = hresult
    ole.CoUninitialize.argtypes = []
    ole.CoUninitialize.restype = None
    auto.VariantClear.argtypes = [C.POINTER(Variant)]
    auto.VariantClear.restype = hresult

    def checked(result):
        if result < 0:
            raise OSError('Native UIA HRESULT 0x' + format(result & 0xFFFFFFFF, '08X'))

    def guid(value):
        return C.create_string_buffer(uuid.UUID(value).bytes_le, 16)

    def method(obj, slot, *args):
        table = C.cast(obj, C.POINTER(C.POINTER(ptr))).contents
        return C.WINFUNCTYPE(hresult, ptr, *args)(table[slot])

    automation, element, pattern = ptr(), ptr(), ptr()
    checked(ole.CoInitializeEx(None, 0))  # MTA, a non-UI worker thread.
    try:
        clsid = guid('ff48dba4-60ef-4201-aa87-54103eef594e')
        iid = guid('30cbe57d-d9d0-452a-ab13-7ac5ac4825ee')
        checked(
            ole.CoCreateInstance(
                C.byref(clsid), None, 1, C.byref(iid), C.byref(automation)
            )
        )
        checked(
            method(automation, 6, ptr, C.POINTER(ptr))(
                automation, hwnd, C.byref(element)
            )
        )

        def property_value(identifier):
            value = Variant()
            checked(
                method(element, 10, C.c_int32, C.POINTER(Variant))(
                    element, identifier, C.byref(value)
                )
            )
            try:
                if value.vt == 8:
                    return C.wstring_at(value.data.bstr) if value.data.bstr else ''
                if value.vt == 3:
                    return value.data.integer
                if value.vt == 11:
                    return bool(value.data.boolean)
                raise ValueError('Unexpected UIA VARIANT ' + str(value.vt))
            finally:
                checked(auto.VariantClear(C.byref(value)))

        observation.update(
            api='native IUIAutomation MTA',
            hwnd=hwnd,
            name=property_value(30005),
            control_type_id=property_value(30003),
            pid=property_value(30002),
            offscreen=property_value(30022),
            enabled=property_value(30010),
            provider=property_value(30107),
        )
        assert observation['name'] == 'Einstellungen', observation
        assert observation['control_type_id'] == 50000, observation
        assert observation['pid'] == os.getpid(), observation
        assert observation['offscreen'] is False and observation['enabled'] is True, (
            observation
        )
        invoke_iid = guid('fb377fbe-8ea6-46d5-9c73-6499642d3059')
        checked(
            method(element, 14, C.c_int32, ptr, C.POINTER(ptr))(
                element, 10000, C.byref(invoke_iid), C.byref(pattern)
            )
        )
        checked(method(pattern, 3)(pattern))
        return dict(observation, control_type='ControlType.Button', invoke='PASS')
    finally:
        for obj in (pattern, element, automation):
            if obj:
                table = C.cast(obj, C.POINTER(C.POINTER(ptr))).contents
                C.WINFUNCTYPE(C.c_ulong, ptr)(table[2])(obj)
        ole.CoUninitialize()
